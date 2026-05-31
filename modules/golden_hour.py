"""
Golden Hour Timer — ROADSoS
============================
Manages per-session 60-minute countdown timers.

The 'golden hour' is the critical window after traumatic injury when
rapid medical intervention has the greatest impact on survival.

Features
--------
- Thread-safe, in-memory session store
- Milestone alerts at 5 / 10 / 15 / 30 / 45 / 60 minutes
- Each milestone fires only once per session
- Supports cancel (false alarm) and acknowledge (user confirmed crash)
- Human-readable MM:SS formatting

Usage
-----
    timer = GoldenHourTimer()
    timer.start("session-abc")

    # Poll status (e.g. every second via WebSocket)
    status = timer.get_status("session-abc")
    # {"elapsed": 47.3, "remaining": 3552.7, "elapsed_formatted": "00:47", ...}
"""

import time
import threading
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Dict, List, Optional


class TimerState(Enum):
    IDLE       = "idle"
    ACTIVE     = "active"
    CANCELLED  = "cancelled"
    EXPIRED    = "expired"


@dataclass
class _Milestone:
    at_seconds:  int
    label:       str
    urgency:     str   # info | warning | danger | critical
    message:     str


_MILESTONES: List[_Milestone] = [
    _Milestone(300,  "5 min",  "info",     "Assess injuries — ensure nobody is in traffic"),
    _Milestone(600,  "10 min", "info",     "Ambulance should have been dispatched by now"),
    _Milestone(900,  "15 min", "warning",  "15 minutes elapsed — confirm ambulance ETA"),
    _Milestone(1800, "30 min", "danger",   "30 min elapsed — share live location with hospital"),
    _Milestone(2700, "45 min", "critical", "45 min — critical window is closing"),
    _Milestone(3600, "60 min", "critical", "Golden hour reached — immediate care essential"),
]

_GOLDEN_HOUR = 3600  # seconds


@dataclass
class _TimerSession:
    session_id:     str
    start_time:     float
    state:          TimerState = TimerState.ACTIVE
    acknowledged:   bool = False
    _fired:         List[int] = field(default_factory=list)

    # ── Computed properties ───────────────────────────────────────────────────

    @property
    def elapsed(self) -> float:
        if self.state != TimerState.ACTIVE:
            return 0.0
        return time.time() - self.start_time

    @property
    def remaining(self) -> float:
        return max(0.0, _GOLDEN_HOUR - self.elapsed)

    @property
    def pct_elapsed(self) -> float:
        return min(100.0, (self.elapsed / _GOLDEN_HOUR) * 100)

    @staticmethod
    def _fmt(seconds: float) -> str:
        s = int(seconds)
        return f"{s // 60:02d}:{s % 60:02d}"

    def due_milestones(self) -> List[dict]:
        """Return list of newly-due milestones (each fires only once)."""
        due = []
        for m in _MILESTONES:
            if self.elapsed >= m.at_seconds and m.at_seconds not in self._fired:
                self._fired.append(m.at_seconds)
                due.append({
                    "at_label":       m.label,
                    "urgency":        m.urgency,
                    "message":        m.message,
                    "elapsed_seconds": m.at_seconds,
                })
        return due

    def to_dict(self) -> dict:
        if self.state == TimerState.EXPIRED and self.remaining == 0:
            self.state = TimerState.EXPIRED
        return {
            "session_id":        self.session_id,
            "state":             self.state.value,
            "elapsed":           round(self.elapsed, 1),
            "remaining":         round(self.remaining, 1),
            "elapsed_formatted": self._fmt(self.elapsed),
            "remaining_formatted": self._fmt(self.remaining),
            "pct_elapsed":       round(self.pct_elapsed, 1),
            "milestones_fired":  len(self._fired),
            "due_milestones":    self.due_milestones(),
            "acknowledged":      self.acknowledged,
        }


class GoldenHourTimer:
    """Thread-safe manager for golden hour timer sessions."""

    def __init__(self) -> None:
        self._sessions: Dict[str, _TimerSession] = {}
        self._lock = threading.RLock()
        self._callbacks: List[Callable] = []

    # ── Session lifecycle ─────────────────────────────────────────────────────

    def start(self, session_id: str, start_time: Optional[float] = None) -> dict:
        """Start (or restart) a golden hour timer."""
        with self._lock:
            session = _TimerSession(
                session_id=session_id,
                start_time=start_time or time.time(),
            )
            self._sessions[session_id] = session
            return session.to_dict()

    def cancel(self, session_id: str) -> bool:
        """Cancel — user confirmed false alarm."""
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id].state = TimerState.CANCELLED
                return True
            return False

    def acknowledge(self, session_id: str) -> bool:
        """Confirm the crash was real — not a false alarm."""
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id].acknowledged = True
                return True
            return False

    def is_active(self, session_id: str) -> bool:
        with self._lock:
            s = self._sessions.get(session_id)
            return s is not None and s.state == TimerState.ACTIVE

    def get_status(self, session_id: str) -> dict:
        with self._lock:
            if session_id not in self._sessions:
                return {"error": "session_not_found"}
            return self._sessions[session_id].to_dict()

    def cleanup(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    # ── Milestone callbacks ───────────────────────────────────────────────────

    def on_milestone(self, callback: Callable) -> None:
        """Register a function to be called when a milestone fires."""
        self._callbacks.append(callback)
