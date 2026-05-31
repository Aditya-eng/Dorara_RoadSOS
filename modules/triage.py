"""
Triage Engine — ROADSoS
========================
Implements an adapted START (Simple Triage and Rapid Treatment) protocol
for bystander use at a road accident scene.

Assessment flow
---------------
Seven questions, each scored independently. An early-exit path exists for
unambiguous critical conditions (not breathing, mass casualty) so the user
is not delayed by remaining questions.

Severity mapping
----------------
Score   Level        Action
------  -----------  --------------------------------------------------------
≥ 60    IMMEDIATE    Trauma centre + ALS ambulance — life-threatening injuries
35–59   DELAYED      Hospital ED + ambulance — serious but currently stable
< 35    MINOR        Police + urgent care — walking wounded / property damage

Output per session
------------------
- Severity level + colour code
- Ordered list of services to contact (priority 1 first)
- Which service to call FIRST
- List of first-aid scenario IDs to surface to the user
- Time taken to complete assessment
"""

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class Severity(Enum):
    IMMEDIATE = "immediate"   # Life-threatening
    DELAYED   = "delayed"     # Serious but stable
    MINOR     = "minor"       # Walk-wounded / property only
    UNKNOWN   = "unknown"     # Assessment not yet complete


# ── Question bank ─────────────────────────────────────────────────────────────

@dataclass
class Question:
    id:          int
    text:        str
    hint:        str             # Shown below the question for context
    category:    str
    options:     List[dict]      # [{label, value, score, icon}]


QUESTIONS: List[Question] = [
    Question(
        id=1,
        text="Is anyone unconscious or unresponsive?",
        hint="Cannot be woken; no response to voice or touch",
        category="consciousness",
        options=[
            {"label": "Yes",    "value": "yes",     "score": 30, "icon": "🚨"},
            {"label": "No",     "value": "no",      "score":  0, "icon": "✅"},
            {"label": "Unsure", "value": "unknown", "score": 15, "icon": "❓"},
        ],
    ),
    Question(
        id=2,
        text="Is there visible severe bleeding?",
        hint="Blood soaking through clothing or pooling on ground",
        category="bleeding",
        options=[
            {"label": "Yes — severe", "value": "severe", "score": 25, "icon": "🩸"},
            {"label": "Minor cuts",   "value": "minor",  "score":  5, "icon": "🩹"},
            {"label": "No bleeding",  "value": "no",     "score":  0, "icon": "✅"},
        ],
    ),
    Question(
        id=3,
        text="Is anyone having difficulty breathing?",
        hint="Laboured breathing, gasping, or no breathing at all",
        category="breathing",
        options=[
            {"label": "Not breathing at all", "value": "not_breathing", "score": 35, "icon": "🚨"},
            {"label": "Difficulty breathing", "value": "difficulty",    "score": 20, "icon": "⚠️"},
            {"label": "Breathing normally",   "value": "normal",        "score":  0, "icon": "✅"},
        ],
    ),
    Question(
        id=4,
        text="Can the injured person(s) move on their own?",
        hint="Are they able to walk or move their limbs?",
        category="mobility",
        options=[
            {"label": "Cannot move",     "value": "immobile", "score": 20, "icon": "🚨"},
            {"label": "Partial movement","value": "partial",  "score": 10, "icon": "⚠️"},
            {"label": "Can walk / move", "value": "mobile",   "score":  0, "icon": "✅"},
        ],
    ),
    Question(
        id=5,
        text="How many people are injured?",
        hint="Count everyone who needs medical help",
        category="victims",
        options=[
            {"label": "1 person",    "value": "1",   "score":  0, "icon": "👤"},
            {"label": "2–4 people",  "value": "2_4", "score": 10, "icon": "👥"},
            {"label": "5 or more",   "value": "5+",  "score": 20, "icon": "👪"},
        ],
    ),
    Question(
        id=6,
        text="Is there any neck or spine pain?",
        hint="Pain in neck/back, or numbness / tingling in limbs",
        category="spinal",
        options=[
            {"label": "Yes — severe neck/back pain", "value": "severe", "score": 20, "icon": "🚨"},
            {"label": "Mild discomfort",             "value": "mild",   "score":  8, "icon": "⚠️"},
            {"label": "No spinal pain",              "value": "no",     "score":  0, "icon": "✅"},
        ],
    ),
    Question(
        id=7,
        text="Is there fire, smoke, or a fuel leak?",
        hint="Vehicle on fire, smoking engine, or strong fuel smell",
        category="hazard",
        options=[
            {"label": "Fire or fuel leak", "value": "fire",  "score": 25, "icon": "🔥"},
            {"label": "Smoke only",        "value": "smoke", "score": 15, "icon": "💨"},
            {"label": "No fire or smoke",  "value": "no",    "score":  0, "icon": "✅"},
        ],
    ),
]

_Q_BY_ID: Dict[int, Question] = {q.id: q for q in QUESTIONS}


# ── Service priority tables ────────────────────────────────────────────────────

_PRIORITIES = {
    Severity.IMMEDIATE: {
        "level":       "IMMEDIATE",
        "color":       "red",
        "call_first":  "ambulance",
        "message":     "Life-threatening injuries detected. Trauma centre + ALS ambulance required immediately.",
        "services": [
            {"type": "trauma_centre", "priority": 1, "reason": "Level 1 trauma facility needed"},
            {"type": "ambulance",     "priority": 1, "reason": "Advanced Life Support ambulance"},
            {"type": "police",        "priority": 2, "reason": "Scene security and traffic control"},
            {"type": "fire_service",  "priority": 2, "reason": "Extrication if persons are trapped"},
        ],
    },
    Severity.DELAYED: {
        "level":       "DELAYED",
        "color":       "orange",
        "call_first":  "ambulance",
        "message":     "Serious injuries. Ambulance and hospital ED required. Monitor for deterioration.",
        "services": [
            {"type": "ambulance", "priority": 1, "reason": "Medical transport required"},
            {"type": "hospital",  "priority": 1, "reason": "Emergency department with surgical capacity"},
            {"type": "police",    "priority": 2, "reason": "Accident report and traffic management"},
        ],
    },
    Severity.MINOR: {
        "level":       "MINOR",
        "color":       "yellow",
        "call_first":  "police",
        "message":     "Minor injuries / property damage. Police report required. Seek medical check.",
        "services": [
            {"type": "police",       "priority": 1, "reason": "Accident report is mandatory"},
            {"type": "urgent_care",  "priority": 2, "reason": "Medical check recommended"},
            {"type": "towing",       "priority": 2, "reason": "Vehicle recovery if needed"},
        ],
    },
}


# ── Session ───────────────────────────────────────────────────────────────────

@dataclass
class TriageSession:
    session_id:  str
    start_time:  float = field(default_factory=time.time)
    answers:     Dict[int, str] = field(default_factory=dict)
    severity:    Severity = Severity.UNKNOWN
    complete:    bool = False

    def score(self) -> int:
        total = 0
        for q in QUESTIONS:
            if q.id in self.answers:
                chosen = self.answers[q.id]
                for opt in q.options:
                    if opt["value"] == chosen:
                        total += opt["score"]
                        break
        return total

    def resolve_severity(self) -> Severity:
        s = self.score()
        if s >= 60:
            self.severity = Severity.IMMEDIATE
        elif s >= 35:
            self.severity = Severity.DELAYED
        else:
            self.severity = Severity.MINOR
        return self.severity

    def first_aid_scenarios(self) -> List[str]:
        """Map answers to first-aid scenario IDs."""
        a = self.answers
        scenarios = []
        if a.get(3) == "not_breathing":
            scenarios.append("cpr")
        if a.get(2) == "severe":
            scenarios.append("severe_bleeding")
        if a.get(1) in ("yes", "unknown"):
            scenarios.append("unconscious_victim")
        if a.get(6) == "severe":
            scenarios.append("spinal_injury")
        if a.get(7) in ("fire", "smoke"):
            scenarios.append("vehicle_fire")
        return scenarios or ["general_accident"]


# ── Engine ────────────────────────────────────────────────────────────────────

class TriageEngine:
    """
    Manages triage sessions and produces emergency service recommendations.

    Typical flow
    ------------
    1.  start_session(session_id)   → returns first question
    2a. submit_answer(...)          → returns next question  (repeat)
    2b.                             → or returns final result if done / early exit
    3.  get_result(session_id)      → retrieve result at any time
    """

    def __init__(self) -> None:
        self._sessions: Dict[str, TriageSession] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def start_session(self, session_id: str) -> dict:
        self._sessions[session_id] = TriageSession(session_id=session_id)
        return {
            "session_id":      session_id,
            "total_questions": len(QUESTIONS),
            "current_question": _fmt_question(QUESTIONS[0]),
            "progress":        0.0,
        }

    def submit_answer(self, session_id: str, question_id: int, answer: str) -> dict:
        if session_id not in self._sessions:
            return {"error": "session_not_found"}

        session  = self._sessions[session_id]
        question = _Q_BY_ID.get(question_id)

        if question is None:
            return {"error": f"unknown question_id: {question_id}"}

        valid = [opt["value"] for opt in question.options]
        if answer not in valid:
            return {"error": f"invalid answer '{answer}'. valid: {valid}"}

        session.answers[question_id] = answer

        # Early exit check
        if self._is_critical_exit(session, question_id, answer):
            session.complete = True
            session.resolve_severity()
            return self._final_response(session, early=True)

        # Next question
        next_id = question_id + 1
        if next_id <= len(QUESTIONS):
            return {
                "status":             "ongoing",
                "answered_id":        question_id,
                "next_question":      _fmt_question(_Q_BY_ID[next_id]),
                "progress":           round(question_id / len(QUESTIONS), 2),
                "running_score":      session.score(),
            }

        # All questions answered
        session.complete = True
        session.resolve_severity()
        return self._final_response(session)

    def get_result(self, session_id: str) -> dict:
        if session_id not in self._sessions:
            return {"error": "session_not_found"}
        s = self._sessions[session_id]
        if not s.complete:
            return {
                "status":    "incomplete",
                "answered":  len(s.answers),
                "remaining": len(QUESTIONS) - len(s.answers),
            }
        return self._final_response(s)

    def first_question(self) -> dict:
        """Convenience method: return just the first question dict."""
        return _fmt_question(QUESTIONS[0])

    # ── Internal ──────────────────────────────────────────────────────────────

    @staticmethod
    def _is_critical_exit(session: TriageSession, qid: int, answer: str) -> bool:
        """Skip remaining questions for unambiguous critical situations."""
        # Not breathing → immediate regardless of rest
        if qid == 3 and answer == "not_breathing":
            return True
        # 5+ victims AND someone unconscious → mass-casualty, escalate immediately
        if qid == 5 and answer == "5+" and session.answers.get(1) == "yes":
            return True
        return False

    def _final_response(self, session: TriageSession, early: bool = False) -> dict:
        prio = _PRIORITIES.get(session.severity, _PRIORITIES[Severity.MINOR])
        return {
            "status":           "complete",
            "session_id":       session.session_id,
            "score":            session.score(),
            "severity":         session.severity.value,
            "severity_level":   prio["level"],
            "color_code":       prio["color"],
            "message":          prio["message"],
            "call_first":       prio["call_first"],
            "service_priorities": prio["services"],
            "first_aid_scenarios": session.first_aid_scenarios(),
            "early_exit":       early,
            "seconds_taken":    round(time.time() - session.start_time, 1),
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_question(q: Question) -> dict:
    return {
        "id":       q.id,
        "text":     q.text,
        "hint":     q.hint,
        "category": q.category,
        "options":  q.options,
    }
