# Dorara_RoadSOS
# 🚨 ROADSoS — Road Accident Emergency Response Platform

> A location-based emergency coordination platform for road accident victims — crash detection, AI triage, first aid guidance, nearby services, and FIR generation. Built with Python + FastAPI.

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

---

## The Problem

After a road accident, victims and bystanders lose precious minutes because they don't know which services to call, can't locate the nearest hospital, or are too shaken to operate a phone normally. ROADSoS closes this gap by automating detection, triage, and service routing — all within the **golden 60-minute window**.

---

## Features

| Pillar | What it does |
|--------|-------------|
| **Detection & Trigger** | Accelerometer crash auto-detection · Golden hour countdown · Voice SOS in 7 languages |
| **Response & Broadcast** | One-touch SOS blast · Nearest hospitals, police, ambulance via OpenStreetMap · Emergency numbers for 54 countries |
| **Triage & Guidance** | 7-question START-protocol severity assessment · Contextual first-aid guides · FIR PDF generation |
| **Offline & Resilience** | Transcript-mode voice (no network) · Plain-text FIR fallback · In-memory emergency numbers |
| **Global Coverage** | Overpass API (no API key) · 54-country number database · Multi-language keywords |

---

## Project Structure

```
roados/
├── main.py                    # FastAPI app — 25 REST + 2 WebSocket endpoints
├── requirements.txt
├── modules/
│   ├── crash_detection.py     # Sliding-window G-force analyser
│   ├── golden_hour.py         # 60-min countdown with milestone alerts
│   ├── voice_trigger.py       # Keyword detection in 7 languages
│   ├── triage.py              # Adapted START triage protocol
│   ├── first_aid.py           # Step-by-step guides for 6 scenarios
│   ├── fir_report.py          # FIR PDF/TXT generator (ReportLab)
│   ├── nearby_services.py     # Overpass API integration
│   └── emergency_numbers.py   # 54-country number database
├── static/
│   └── index.html             # Interactive demo frontend
└── outputs/
    └── fir_reports/           # Generated FIR documents
```

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/your-org/roados.git
cd roados

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python main.py
# or
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Open **http://localhost:8000** for the interactive demo.  
API docs at **http://localhost:8000/docs**.

---

## API Overview

### WebSocket

| Endpoint | Description |
|----------|-------------|
| `WS /ws/crash/{session_id}` | Real-time accelerometer stream → crash alert + timer start |
| `WS /ws/timer/{session_id}` | Golden hour countdown push (1-second intervals) |

### REST

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/crash/reading` | Single accelerometer reading |
| `POST` | `/api/sos/trigger` | Activate SOS manually |
| `POST` | `/api/sos/cancel/{id}` | Cancel false alarm |
| `POST` | `/api/voice/transcript` | Scan transcript for SOS keywords |
| `GET`  | `/api/triage/start/{id}` | Begin 7-question triage |
| `POST` | `/api/triage/answer` | Submit one answer |
| `GET`  | `/api/firstaid/{scenario_id}` | Full first-aid guide |
| `POST` | `/api/nearby/search` | Find services via Overpass API |
| `GET`  | `/api/emergency-numbers/{country}` | Numbers by ISO country code |
| `GET`  | `/api/emergency-numbers/locale/{locale}` | Numbers from browser locale |
| `POST` | `/api/fir/generate` | Generate FIR PDF |

Full endpoint reference in the [project report](ROADSoS_Project_Report.docx) or at `/docs`.

---

## Modules

### Crash Detection
Analyses accelerometer data using a 50-sample sliding window. Requires both a G-force spike (≥ 2.5 G, z-score ≥ 4.0) **and** sustained high-G count (≥ 3 readings at 1.8× baseline) to confirm a crash — eliminating potholes and speed bumps as false positives.

```python
from modules import CrashDetector
det = CrashDetector()
result = det.add_reading(x=50.0, y=20.0, z=9.81)
# {'crash_detected': True, 'severity': 'critical', 'confidence': 95, ...}
```

### Golden Hour Timer
```python
from modules import GoldenHourTimer
timer = GoldenHourTimer()
timer.start("session-abc")
status = timer.get_status("session-abc")
# {'state': 'active', 'elapsed_formatted': '00:47', 'remaining_formatted': '59:13', ...}
```

### Triage Engine
```python
from modules import TriageEngine
engine = TriageEngine()
engine.start_session("s1")
result = engine.submit_answer("s1", question_id=3, answer="not_breathing")
# Early exit → {'status': 'complete', 'severity': 'immediate', 'call_first': 'ambulance', ...}
```

### Nearby Services
```python
from modules import NearbyServices
svc = NearbyServices()
results = await svc.find(lat=28.6139, lng=77.2090, radius_m=5000)
# {'by_category': {'hospital': [...], 'police': [...]}, 'total_found': 23, ...}
```

### Emergency Numbers
```python
from modules import EmergencyNumbers
en = EmergencyNumbers()
en.get("IN")    # {'ambulance': '108', 'police': '100', 'fire': '101', 'sos': '112'}
en.get("US")    # {'ambulance': '911', 'police': '911', 'fire': '911', 'sos': '911'}
en.from_locale("hi-IN")  # same as get("IN")
```

---

## Triage Protocol

Seven questions based on the START triage method:

| # | Category | Max Score |
|---|----------|-----------|
| 1 | Consciousness | 30 |
| 2 | Bleeding | 25 |
| 3 | Breathing | 35 |
| 4 | Mobility | 20 |
| 5 | Victim count | 20 |
| 6 | Spinal | 20 |
| 7 | Hazard (fire/fuel) | 25 |

**Severity:** IMMEDIATE (≥60) · DELAYED (35–59) · MINOR (<35)  
**Early exit** triggers on "not breathing" or mass-casualty (5+ victims + unconscious).

---

## First Aid Scenarios

| ID | Scenario | Urgency |
|----|----------|---------|
| `cpr` | Person Not Breathing (CPR) | 🔴 Critical |
| `severe_bleeding` | Severe Bleeding | 🔴 Critical |
| `unconscious_victim` | Unconscious (Breathing) | 🔴 Critical |
| `spinal_injury` | Suspected Spinal / Neck Injury | 🔴 Critical |
| `vehicle_fire` | Vehicle Fire | 🔴 Critical |
| `general_accident` | General Road Accident | 🟡 Medium |

Each guide contains: immediate action, ordered steps with durations, DO NOT list, and call-when guidance.

---

## Emergency Number Coverage

54 countries across 8 regions — South Asia, Southeast Asia, East Asia, Middle East, Africa, Europe, Americas, Oceania. Auto-detected from browser `navigator.language`.

| Country | Police | Ambulance | Fire | SOS |
|---------|--------|-----------|------|-----|
| India 🇮🇳 | 100 | 108 | 101 | 112 |
| USA 🇺🇸 | 911 | 911 | 911 | 911 |
| UK 🇬🇧 | 999 | 999 | 999 | 999 |
| Germany 🇩🇪 | 110 | 112 | 112 | 112 |
| UAE 🇦🇪 | 999 | 998 | 997 | 999 |

---

## Requirements

```
fastapi==0.111.1
uvicorn[standard]==0.30.1
pydantic==2.7.4
numpy==1.26.4
aiohttp          # Overpass API requests
reportlab==4.2.2 # PDF generation (optional — falls back to .txt)
SpeechRecognition==3.10.4  # Audio-bytes voice mode (optional)
aiofiles==23.2.1
```

> **No API keys required** for core features. Overpass API (OpenStreetMap) is free and open.

---

## Roadmap

- [ ] React + Next.js PWA with Workbox service workers
- [ ] Leaflet.js offline map tile caching
- [ ] Firebase Realtime — live location sharing with emergency contacts
- [ ] Twilio SMS fallback when data network is unavailable
- [ ] Community responder ping (500 m radius)
- [ ] Multi-language UI (i18n)
- [ ] Insurance bridge module

---

## License

MIT — see [LICENSE](LICENSE).
