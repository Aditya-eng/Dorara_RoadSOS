"""
ROADSoS API — main.py
======================
FastAPI application exposing:

  WebSocket  /ws/crash/{session_id}         — stream accelerometer data
  WebSocket  /ws/timer/{session_id}         — golden hour countdown feed

  POST /api/crash/reading                   — single accel reading (REST alt)
  GET  /api/crash/stats/{session_id}        — window diagnostics

  POST /api/sos/trigger                     — manual / confirmed SOS
  POST /api/sos/cancel/{session_id}         — cancel (false alarm)
  POST /api/sos/acknowledge/{session_id}    — confirm crash is real

  GET  /api/timer/{session_id}              — timer snapshot
  POST /api/voice/transcript                — browser transcript → keyword check
  POST /api/voice/audio                     — raw audio bytes → keyword check

  GET  /api/triage/start/{session_id}       — begin triage
  POST /api/triage/answer                   — submit one answer
  GET  /api/triage/result/{session_id}      — get full result

  GET  /api/firstaid/scenarios              — list all scenarios
  GET  /api/firstaid/{scenario_id}          — full guide
  GET  /api/firstaid/quick/{scenario_id}    — quick card (3 steps)
  GET  /api/firstaid/recommend/{session_id} — guides for triage session

  POST /api/fir/generate                    — generate FIR PDF/TXT
  GET  /health                              — health check

Run
---
    pip install -r requirements.txt
    python main.py
    # or
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""

import asyncio
import logging
import os
import uuid
from typing import Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from modules import (
    CrashDetector,
    FirstAidGuide,
    FIRReportGenerator,
    GoldenHourTimer,
    TriageEngine,
    VoiceTrigger,
)

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s — %(message)s",
)
logger = logging.getLogger("roados")

# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="ROADSoS API",
    description="Emergency response coordination for road accident victims",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Singletons ────────────────────────────────────────────────────────────────
# One CrashDetector per session; keyed by session_id.
_detectors: Dict[str, CrashDetector] = {}
_timer      = GoldenHourTimer()
_triage     = TriageEngine()
_first_aid  = FirstAidGuide()
_fir_gen    = FIRReportGenerator()
_voice      = VoiceTrigger()


def _detector(session_id: str) -> CrashDetector:
    if session_id not in _detectors:
        _detectors[session_id] = CrashDetector()
    return _detectors[session_id]


# ── WebSocket connection manager ──────────────────────────────────────────────
class WsManager:
    def __init__(self):
        self._conns: Dict[str, WebSocket] = {}

    async def connect(self, ws: WebSocket, key: str):
        await ws.accept()
        self._conns[key] = ws
        logger.info("WS connected: %s", key)

    def disconnect(self, key: str):
        self._conns.pop(key, None)
        logger.info("WS disconnected: %s", key)

    async def send(self, key: str, data: dict):
        ws = self._conns.get(key)
        if ws:
            try:
                await ws.send_json(data)
            except Exception:
                self.disconnect(key)


_ws = WsManager()


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class AccelPayload(BaseModel):
    session_id: str
    x: float = Field(..., description="Acceleration in m/s² (X-axis)")
    y: float = Field(..., description="Acceleration in m/s² (Y-axis)")
    z: float = Field(..., description="Acceleration in m/s² (Z-axis)")
    timestamp: Optional[float] = None


class SOSTrigger(BaseModel):
    session_id: str
    location: dict = Field(..., example={"lat": 28.6139, "lng": 77.2090, "accuracy": 15})
    triggered_by: str = Field("manual", description="crash | manual | voice")
    severity: Optional[str] = None


class TriageAnswer(BaseModel):
    session_id: str
    question_id: int
    answer: str


class VoiceTranscript(BaseModel):
    session_id: str
    transcript: str
    language: str = "en-US"


class VoiceAudio(BaseModel):
    session_id: str
    audio_b64: str = Field(..., description="Base64-encoded WAV from MediaRecorder")
    language: str = "en-US"


class FIRPayload(BaseModel):
    session_id: str
    location: dict
    accident_time: str
    description: str
    injuries: List[str] = []
    vehicles: List[dict] = []
    witnesses: int = 0
    reporter_name: Optional[str] = None
    reporter_phone: Optional[str] = None


# ── WebSocket: crash detection stream ─────────────────────────────────────────

@app.websocket("/ws/crash/{session_id}")
async def ws_crash(websocket: WebSocket, session_id: str):
    """
    Real-time accelerometer stream from the browser.

    Send JSON frames:
        {"type": "accel",      "x": f, "y": f, "z": f, "ts": f}
        {"type": "heartbeat"}
        {"type": "recalibrate"}

    Receive JSON frames:
        {"type": "status",      "data": {...}}
        {"type": "crash_alert", "data": {...}}
        {"type": "calibrating", "progress": f}
        {"type": "heartbeat_ack"}
    """
    await _ws.connect(websocket, f"crash:{session_id}")
    det = _detector(session_id)

    try:
        while True:
            frame = await websocket.receive_json()
            ftype = frame.get("type", "accel")

            if ftype == "heartbeat":
                await websocket.send_json({"type": "heartbeat_ack"})
                continue

            if ftype == "recalibrate":
                det.recalibrate()
                await websocket.send_json({"type": "recalibrated"})
                continue

            # Accelerometer reading
            result = det.add_reading(
                x=float(frame.get("x", 0)),
                y=float(frame.get("y", 0)),
                z=float(frame.get("z", 0)),
                timestamp=frame.get("ts"),
            )

            if result.get("calibrating"):
                await websocket.send_json({
                    "type":     "calibrating",
                    "progress": result.get("calibration_progress", 0),
                })
                continue

            if result.get("crash_detected"):
                _timer.start(session_id)
                await websocket.send_json({
                    "type":  "crash_alert",
                    "data":  result,
                    "timer": _timer.get_status(session_id),
                })
            else:
                await websocket.send_json({"type": "status", "data": result})

    except WebSocketDisconnect:
        _ws.disconnect(f"crash:{session_id}")


# ── WebSocket: golden hour timer feed ─────────────────────────────────────────

@app.websocket("/ws/timer/{session_id}")
async def ws_timer(websocket: WebSocket, session_id: str):
    """Push timer status every second. Closes when timer expires or is cancelled."""
    await _ws.connect(websocket, f"timer:{session_id}")
    try:
        while True:
            status = _timer.get_status(session_id)
            await websocket.send_json({"type": "timer", "data": status})

            if status.get("state") in ("cancelled", "expired"):
                break

            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        _ws.disconnect(f"timer:{session_id}")


# ── REST: crash detection ─────────────────────────────────────────────────────

@app.post("/api/crash/reading", tags=["Crash Detection"])
async def post_accel_reading(payload: AccelPayload):
    """Single accelerometer reading (use WebSocket for real-time stream)."""
    det    = _detector(payload.session_id)
    result = det.add_reading(payload.x, payload.y, payload.z, payload.timestamp)

    if result.get("crash_detected"):
        _timer.start(payload.session_id)
        result["timer_started"] = True

    return result


@app.get("/api/crash/stats/{session_id}", tags=["Crash Detection"])
async def get_window_stats(session_id: str):
    """Diagnostic window statistics for a session."""
    return _detector(session_id).window_stats()


# ── REST: SOS ─────────────────────────────────────────────────────────────────

@app.post("/api/sos/trigger", tags=["SOS"])
async def trigger_sos(payload: SOSTrigger):
    """Activate SOS — starts golden hour timer and returns initial triage question."""
    _timer.start(payload.session_id)
    first_q = _triage.first_question()
    return {
        "status":         "sos_active",
        "session_id":     payload.session_id,
        "timer":          _timer.get_status(payload.session_id),
        "first_question": first_q,
        "message":        "SOS activated. Start triage assessment now.",
    }


@app.post("/api/sos/cancel/{session_id}", tags=["SOS"])
async def cancel_sos(session_id: str):
    """Cancel — user confirmed false alarm within the 10-second window."""
    ok = _timer.cancel(session_id)
    return {"cancelled": ok, "session_id": session_id}


@app.post("/api/sos/acknowledge/{session_id}", tags=["SOS"])
async def acknowledge_sos(session_id: str):
    """Confirm the crash is real (not a false alarm)."""
    ok = _timer.acknowledge(session_id)
    return {"acknowledged": ok, "session_id": session_id}


# ── REST: Timer ───────────────────────────────────────────────────────────────

@app.get("/api/timer/{session_id}", tags=["Golden Hour Timer"])
async def get_timer(session_id: str):
    """Snapshot of the golden hour timer."""
    return _timer.get_status(session_id)


# ── REST: Voice ───────────────────────────────────────────────────────────────

@app.post("/api/voice/transcript", tags=["Voice Trigger"])
async def voice_transcript(payload: VoiceTranscript):
    """Check a browser-provided speech transcript for SOS keywords."""
    result = _voice.process_transcript(payload.transcript, payload.language)
    resp   = result.to_dict()

    if result.triggered:
        _timer.start(payload.session_id)
        resp["timer_started"] = True
        resp["first_question"] = _triage.first_question()

    return resp


@app.post("/api/voice/audio", tags=["Voice Trigger"])
async def voice_audio(payload: VoiceAudio):
    """Process base64-encoded WAV audio for keyword detection."""
    result = VoiceTrigger.from_base64(payload.audio_b64, payload.language)
    return result


# ── REST: Triage ──────────────────────────────────────────────────────────────

@app.get("/api/triage/start/{session_id}", tags=["Triage"])
async def start_triage(session_id: str):
    """Initialise a triage session and return the first question."""
    return _triage.start_session(session_id)


@app.post("/api/triage/answer", tags=["Triage"])
async def submit_triage_answer(payload: TriageAnswer):
    """Submit one answer. Returns next question or final assessment."""
    return _triage.submit_answer(payload.session_id, payload.question_id, payload.answer)


@app.get("/api/triage/result/{session_id}", tags=["Triage"])
async def get_triage_result(session_id: str):
    """Retrieve the triage result (complete or partial)."""
    result = _triage.get_result(session_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


# ── REST: First Aid ───────────────────────────────────────────────────────────

@app.get("/api/firstaid/scenarios", tags=["First Aid"])
async def list_scenarios():
    """All available first-aid scenario summaries."""
    return _first_aid.list_scenarios()


@app.get("/api/firstaid/quick/{scenario_id}", tags=["First Aid"])
async def get_quick_card(scenario_id: str):
    """Quick 3-step card for a scenario."""
    card = _first_aid.get_quick_card(scenario_id)
    if not card:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return card


@app.get("/api/firstaid/{scenario_id}", tags=["First Aid"])
async def get_full_guide(scenario_id: str):
    """Full step-by-step first-aid guide for a scenario."""
    guide = _first_aid.get_guide(scenario_id)
    if not guide:
        raise HTTPException(status_code=404, detail="Scenario not found")
    return guide


@app.get("/api/firstaid/recommend/{session_id}", tags=["First Aid"])
async def recommend_first_aid(session_id: str, quick: bool = False):
    """Return first-aid guides matching a completed triage session."""
    result = _triage.get_result(session_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    if quick:
        return _first_aid.from_assessment_quick(result)
    return _first_aid.from_assessment(result)


# ── REST: FIR ─────────────────────────────────────────────────────────────────

@app.post("/api/fir/generate", tags=["FIR Report"])
async def generate_fir(payload: FIRPayload):
    """Generate and download an FIR report (PDF or plain text)."""
    path = _fir_gen.generate(payload.model_dump())
    ext  = os.path.splitext(path)[1].lstrip(".")
    media_types = {
        "pdf": "application/pdf",
        "txt": "text/plain",
    }
    return FileResponse(
        path=path,
        media_type=media_types.get(ext, "application/octet-stream"),
        filename=os.path.basename(path),
    )


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["Meta"])
async def health():
    return {
        "status":  "ok",
        "service": "ROADSoS API",
        "modules": ["crash_detection", "golden_hour", "voice_trigger",
                    "triage", "first_aid", "fir_report"],
    }


# ── Static / frontend ─────────────────────────────────────────────────────────

static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/", include_in_schema=False)
    async def root():
        return FileResponse(os.path.join(static_dir, "index.html"))


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
    )

# ═══════════════════════════════════════════════════════════════════════════════
# Nearby Services & Emergency Numbers — appended endpoints
# ═══════════════════════════════════════════════════════════════════════════════

from modules.nearby_services   import NearbyServices
from modules.emergency_numbers import EmergencyNumbers

_nearby   = NearbyServices()
_emerg    = EmergencyNumbers()


# ── Schemas ───────────────────────────────────────────────────────────────────

class NearbyQuery(BaseModel):
    lat:       float
    lng:       float
    radius_m:  int   = Field(5000, ge=500, le=20000)
    categories: Optional[List[str]] = None


# ── Nearby Services ───────────────────────────────────────────────────────────

@app.post("/api/nearby/search", tags=["Nearby Services"])
async def search_nearby(query: NearbyQuery):
    """
    Find hospitals, police, ambulance, fire stations, pharmacies, and towing
    within the specified radius using the OpenStreetMap Overpass API.

    Returns results sorted by distance with ETA estimates.
    """
    result = await _nearby.find(
        lat=query.lat,
        lng=query.lng,
        radius_m=query.radius_m,
        categories=query.categories,
    )
    return result


@app.get("/api/nearby/hospitals", tags=["Nearby Services"])
async def nearest_hospitals(lat: float, lng: float, radius_m: int = 5000):
    """Shortcut — nearest hospitals / trauma centres only."""
    return await _nearby.find_type(lat, lng, "hospital", radius_m)


@app.get("/api/nearby/police", tags=["Nearby Services"])
async def nearest_police(lat: float, lng: float, radius_m: int = 5000):
    """Shortcut — nearest police stations only."""
    return await _nearby.find_type(lat, lng, "police", radius_m)


@app.get("/api/nearby/towing", tags=["Nearby Services"])
async def nearest_towing(lat: float, lng: float, radius_m: int = 10000):
    """Shortcut — nearest towing / mechanic shops (wider default radius)."""
    return await _nearby.find_type(lat, lng, "towing", radius_m)


# ── Emergency Numbers ─────────────────────────────────────────────────────────

@app.get("/api/emergency-numbers/{country_code}", tags=["Emergency Numbers"])
async def get_emergency_numbers(country_code: str):
    """
    Return police, ambulance, fire, and SOS numbers for a country.

    country_code must be an ISO 3166-1 alpha-2 code (e.g. IN, US, GB, DE).
    """
    return _emerg.get(country_code)


@app.get("/api/emergency-numbers/locale/{locale}", tags=["Emergency Numbers"])
async def get_by_locale(locale: str):
    """
    Derive country from a BCP-47 locale string (e.g. 'en-IN', 'fr-FR').
    Useful when the browser sends navigator.language directly.
    """
    return _emerg.from_locale(locale)


@app.get("/api/emergency-numbers", tags=["Emergency Numbers"])
async def list_countries():
    """List all countries covered by the emergency numbers database."""
    return _emerg.all_countries()
