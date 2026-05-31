"""
Voice Trigger — ROADSoS
========================
Detects SOS keywords in voice input for hands-free emergency activation.

Two modes
---------
1. Transcript mode (primary)
   Browser Web Speech API sends recognised text → we scan for keywords.
   Zero latency, works offline. Preferred approach.

2. Audio-bytes mode (fallback)
   Browser MediaRecorder sends raw WAV → SpeechRecognition library transcribes.
   Falls back to Google STT (online) then CMU Sphinx (offline if installed).

Supported keywords
------------------
Language codes follow BCP-47 prefix (e.g. "en" from "en-US").

    English : sos, help, accident, emergency, mayday, crash, hurt
    Hindi   : madad, bachao, accident, emergency
    Spanish : ayuda, socorro, emergencia, accidente, auxilio
    French  : aidez, urgence, secours
    German  : hilfe, notruf, unfall, notfall
    Arabic  : مساعدة  نجدة  طوارئ
    Portuguese: socorro, ajuda, emergência, acidente

Cooldown
--------
5-second window between consecutive triggers (prevents repeated firing
from sustained speech).
"""

import base64
import io
import logging
import re
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# ── Keyword registry ─────────────────────────────────────────────────────────

KEYWORDS: Dict[str, List[str]] = {
    "en": ["sos", "help me", "help", "accident", "emergency", "mayday", "crash", "hurt"],
    "hi": ["madad", "bachao", "accident", "emergency", "help", "sos"],
    "es": ["ayuda", "socorro", "emergencia", "accidente", "auxilio"],
    "fr": ["aidez", "urgence", "secours", "accident", "aide"],
    "de": ["hilfe", "notruf", "unfall", "notfall"],
    "ar": ["مساعدة", "نجدة", "طوارئ"],
    "pt": ["socorro", "ajuda", "emergência", "acidente"],
}

# Flat set for O(1) membership test after normalisation
_ALL_KEYWORDS = {
    kw.lower()
    for lang_kws in KEYWORDS.values()
    for kw in lang_kws
}


@dataclass
class VoiceDetectionResult:
    triggered:     bool
    keyword_found: Optional[str]
    transcript:    Optional[str]
    confidence:    float        # 0.0 – 1.0
    language:      str
    timestamp:     float

    def to_dict(self) -> dict:
        return {
            "triggered":     self.triggered,
            "keyword_found": self.keyword_found,
            "transcript":    self.transcript,
            "confidence":    self.confidence,
            "language":      self.language,
            "timestamp":     self.timestamp,
        }


class VoiceTrigger:
    """
    Keyword detector for hands-free SOS activation.

    Parameters
    ----------
    cooldown_seconds : float
        Minimum time between two triggered alerts (default 5s).
    """

    COOLDOWN_SECONDS: float = 5.0

    def __init__(self) -> None:
        self._last_trigger: float = 0.0
        self._recogniser   = None
        self._sr_ok        = self._init_sr()

    # ── Primary: transcript mode ─────────────────────────────────────────────

    def process_transcript(self, transcript: str, language: str = "en-US") -> VoiceDetectionResult:
        """
        Scan a browser-provided transcript for SOS keywords.

        Parameters
        ----------
        transcript : str   Text from Web Speech API recognitionResult.
        language   : str   BCP-47 tag, e.g. "en-US", "hi-IN", "fr-FR".
        """
        now     = time.time()
        lang_id = language.split("-")[0].lower()

        if not transcript:
            return self._no_trigger("", language, now)

        # Normalise: lowercase + strip punctuation
        norm = re.sub(r"[^\w\s]", "", transcript.lower()).strip()

        # Build candidate keyword list: language-specific + English fallback
        candidates = list(dict.fromkeys(
            KEYWORDS.get(lang_id, []) + KEYWORDS.get("en", [])
        ))

        keyword = next((kw for kw in candidates if kw in norm), None)

        if keyword and (now - self._last_trigger) >= self.COOLDOWN_SECONDS:
            self._last_trigger = now
            return VoiceDetectionResult(
                triggered=True, keyword_found=keyword,
                transcript=transcript, confidence=0.95,
                language=language, timestamp=now,
            )

        if keyword:
            # Found but in cooldown
            return VoiceDetectionResult(
                triggered=False, keyword_found=keyword,
                transcript=transcript, confidence=0.95,
                language=language, timestamp=now,
            )

        return self._no_trigger(transcript, language, now)

    # ── Fallback: audio-bytes mode ────────────────────────────────────────────

    def process_audio_bytes(
        self,
        audio_bytes: bytes,
        language: str = "en-US",
    ) -> VoiceDetectionResult:
        """
        Transcribe raw WAV bytes then scan for keywords.
        Requires the ``SpeechRecognition`` package.
        """
        now = time.time()

        if not self._sr_ok:
            logger.warning("SpeechRecognition unavailable — cannot process audio bytes")
            return self._no_trigger(None, language, now)

        import speech_recognition as sr  # noqa: F401 (guarded by _sr_ok)

        try:
            audio_file = io.BytesIO(audio_bytes)
            with sr.AudioFile(audio_file) as src:
                audio_data = self._recogniser.record(src)

            # Try online (Google STT) first
            try:
                text = self._recogniser.recognize_google(audio_data, language=language)
                return self.process_transcript(text, language)
            except sr.UnknownValueError:
                return self._no_trigger("[inaudible]", language, now)
            except sr.RequestError:
                # Offline fallback via CMU Sphinx (if installed)
                try:
                    text = self._recogniser.recognize_sphinx(audio_data)
                    return self.process_transcript(text, language)
                except Exception as exc:
                    logger.debug("Sphinx fallback failed: %s", exc)
                    return self._no_trigger(None, language, now)

        except Exception as exc:
            logger.error("Audio processing error: %s", exc)
            return self._no_trigger(None, language, now)

    # ── Static helper for API endpoint ────────────────────────────────────────

    @staticmethod
    def from_base64(audio_b64: str, language: str = "en-US") -> dict:
        """Decode base64 audio and run detection. Used by the HTTP endpoint."""
        if not audio_b64:
            return {"triggered": False, "error": "no_audio_data"}
        try:
            audio_bytes = base64.b64decode(audio_b64)
            return VoiceTrigger().process_audio_bytes(audio_bytes, language).to_dict()
        except Exception as exc:
            return {"triggered": False, "error": str(exc)}

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _init_sr(self) -> bool:
        try:
            import speech_recognition as sr
            self._recogniser = sr.Recognizer()
            self._recogniser.energy_threshold    = 300
            self._recogniser.dynamic_energy_threshold = True
            logger.info("SpeechRecognition library ready")
            return True
        except ImportError:
            logger.warning(
                "SpeechRecognition not installed. "
                "Install: pip install SpeechRecognition  "
                "Audio-bytes mode will be unavailable; transcript mode still works."
            )
            return False

    @staticmethod
    def _no_trigger(transcript, language, timestamp) -> VoiceDetectionResult:
        return VoiceDetectionResult(
            triggered=False, keyword_found=None,
            transcript=transcript, confidence=0.0,
            language=language, timestamp=timestamp,
        )
