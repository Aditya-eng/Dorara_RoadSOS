"""
First Aid Guide — ROADSoS
==========================
Step-by-step first-aid instructions for road accident scenarios.

Each scenario contains
-----------------------
- id            : unique key used by triage engine
- title         : display name
- urgency       : critical | high | medium
- do_first      : one-sentence immediate action (shown large at top of UI)
- steps         : ordered list of {step, action, detail, duration}
- dont          : list of things NOT to do
- call_when     : when to call which services
- bystander_tip : optional — how to mobilise bystanders effectively
- warning_signs : optional — symptoms that indicate deterioration

Scenarios
---------
  cpr               Person not breathing
  severe_bleeding   Uncontrolled blood loss
  unconscious_victim  Person unconscious but breathing
  spinal_injury     Suspected neck / spine trauma
  vehicle_fire      Vehicle on fire or fuel leak
  general_accident  General scene management (default)
"""

from typing import Dict, List, Optional

# ── Scenario data ─────────────────────────────────────────────────────────────

_GUIDES: Dict[str, dict] = {

    "cpr": {
        "id":      "cpr",
        "title":   "CPR — Person Not Breathing",
        "urgency": "critical",
        "icon":    "🫀",
        "do_first": "Call emergency services NOW, then begin chest compressions immediately.",
        "steps": [
            {
                "step": 1, "action": "Check scene safety",
                "detail": "Ensure no oncoming traffic, fire, or fuel risk. Do NOT move the person unless in immediate danger.",
                "duration": "5 sec",
            },
            {
                "step": 2, "action": "Check responsiveness",
                "detail": "Tap both shoulders firmly. Shout 'Are you okay?'. Look, listen and feel for breathing for no more than 10 seconds.",
                "duration": "10 sec",
            },
            {
                "step": 3, "action": "Call for help",
                "detail": "Point to a specific bystander — 'You in the blue jacket — call 108 on speaker now.' If alone, call yourself on speaker before starting CPR.",
                "duration": "Immediate",
            },
            {
                "step": 4, "action": "Position the person",
                "detail": "Lay on their back on a firm surface. Kneel beside their chest.",
                "duration": "10 sec",
            },
            {
                "step": 5, "action": "Start chest compressions",
                "detail": "Heel of one hand on centre of chest (lower half of breastbone). Other hand on top, fingers interlaced. Arms straight. Press 5–6 cm deep at 100–120 compressions per minute. Allow full recoil between compressions.",
                "duration": "30 compressions",
            },
            {
                "step": 6, "action": "Give rescue breaths (if trained)",
                "detail": "Tilt head back, lift chin. Pinch nose shut. Seal over mouth and give 2 breaths — 1 second each. Watch for chest rise. If untrained or reluctant, compressions-only CPR saves lives — continue without breaths.",
                "duration": "2 breaths",
            },
            {
                "step": 7, "action": "Repeat — do not stop",
                "detail": "30 compressions : 2 breaths. Switch with a bystander every 2 minutes to avoid fatigue. Continue until: ambulance arrives, the person breathes normally, or you are physically unable.",
                "duration": "Continuous",
            },
        ],
        "dont": [
            "Do NOT stop unless the person recovers or professional help takes over",
            "Do NOT compress on the ribs — keep to the centre of the sternum",
            "Do NOT give rescue breaths if you are not trained — compressions alone are effective",
            "Do NOT move the person unless their life is at immediate risk from the environment",
        ],
        "call_when": "Call emergency services BEFORE starting CPR if someone else is present to start compressions",
        "bystander_tip": "Assign specific roles: 'You — call 108. You — find an AED. Everyone else — step back.'",
    },

    "severe_bleeding": {
        "id":      "severe_bleeding",
        "title":   "Severe Bleeding",
        "urgency": "critical",
        "icon":    "🩸",
        "do_first": "Apply firm, uninterrupted direct pressure to the wound right now.",
        "steps": [
            {
                "step": 1, "action": "Protect yourself",
                "detail": "Use gloves if available. Otherwise use a plastic bag, multiple layers of clothing, or the victim's own clothing as a barrier between your hands and the wound.",
                "duration": "Quick",
            },
            {
                "step": 2, "action": "Apply direct pressure",
                "detail": "Press a clean cloth, bandage, or folded clothing firmly against the wound with the flat of your palm. Maintain constant, firm pressure.",
                "duration": "Ongoing",
            },
            {
                "step": 3, "action": "Do NOT remove the dressing",
                "detail": "If it soaks through, add more material on top — removal disrupts the forming clot. Keep pressing down through all layers.",
                "duration": "Minimum 10 min",
            },
            {
                "step": 4, "action": "Elevate the limb",
                "detail": "If the wound is on an arm or leg and you do NOT suspect a broken bone, raise it above the level of the heart to reduce blood flow to the area.",
                "duration": "Maintain",
            },
            {
                "step": 5, "action": "Tourniquet — limb bleeds only, last resort",
                "detail": "Apply ONLY if bleeding is life-threatening and direct pressure has failed. Place 5–7 cm above the wound. Tighten until bleeding stops. Write the exact application time on the skin. Do NOT loosen once applied.",
                "duration": "Note exact time",
            },
            {
                "step": 6, "action": "Treat for shock",
                "detail": "Lay the person down. Raise legs 30 cm if no spinal injury suspected. Cover with a blanket or jacket to maintain body heat. Reassure calmly. Do NOT give food or water.",
                "duration": "Until ambulance",
            },
        ],
        "dont": [
            "Do NOT remove embedded objects — pad around them and apply pressure to the edges",
            "Do NOT apply a tourniquet to the neck, torso, or head — limbs only",
            "Do NOT give anything by mouth — surgery may be needed",
            "Do NOT probe or explore the wound",
        ],
        "call_when": "Call ambulance immediately for severe or uncontrollable bleeding",
        "warning_signs": [
            "Pale, cold, clammy skin",
            "Rapid, weak pulse",
            "Confusion, agitation, or loss of consciousness",
            "These indicate hypovolaemic shock — the ambulance must be told",
        ],
    },

    "unconscious_victim": {
        "id":      "unconscious_victim",
        "title":   "Unconscious Person (Breathing)",
        "urgency": "critical",
        "icon":    "😵",
        "do_first": "Call emergency services, then place in recovery position if no spinal injury is suspected.",
        "steps": [
            {
                "step": 1, "action": "Confirm unconscious + breathing",
                "detail": "Tap, shout. No response = unconscious. Look / listen / feel for breathing for 10 seconds. If NOT breathing, go to CPR guide.",
                "duration": "10 sec",
            },
            {
                "step": 2, "action": "Recovery position",
                "detail": "Only if breathing and no spinal injury suspected. Roll them carefully onto their left side. Bend the upper knee forward for stability. Tilt head back slightly to keep the airway open. This prevents choking if they vomit.",
                "duration": "Careful roll",
            },
            {
                "step": 3, "action": "Open and monitor airway",
                "detail": "Keep the airway open. Check breathing every 2 minutes. If they stop breathing, roll onto their back and start CPR.",
                "duration": "Every 2 min",
            },
            {
                "step": 4, "action": "Keep warm and do not leave",
                "detail": "Cover with a jacket or blanket. Stay with the person at all times until the ambulance arrives.",
                "duration": "Ongoing",
            },
        ],
        "dont": [
            "Do NOT leave an unconscious person on their back — they can choke on vomit",
            "Do NOT give anything to eat or drink",
            "Do NOT shake or slap them to try to wake them",
            "Do NOT move if spinal injury is possible — only roll to recovery if the airway is at risk",
        ],
        "call_when": "Call emergency services immediately — mention 'unconscious' to ensure priority dispatch",
        "spinal_warning": "If a high-speed crash or impact to neck/back occurred, treat as spinal injury first.",
    },

    "spinal_injury": {
        "id":      "spinal_injury",
        "title":   "Suspected Spinal / Neck Injury",
        "urgency": "critical",
        "icon":    "🦴",
        "do_first": "Keep the person completely still — do NOT move their head or neck under any circumstances.",
        "steps": [
            {
                "step": 1, "action": "Do not move the person",
                "detail": "Spinal movement can cause permanent paralysis. Keep them exactly as found unless their life is in immediate danger (fire, drowning). Instruct bystanders: 'Nobody touch them.'",
                "duration": "Critical",
            },
            {
                "step": 2, "action": "Manually stabilise the head",
                "detail": "Kneel behind the person's head. Place your hands gently on both sides of their head. Do NOT move it — simply prevent it from moving further. Maintain this until paramedics arrive.",
                "duration": "Until paramedics",
            },
            {
                "step": 3, "action": "Reassure and calm",
                "detail": "Tell them clearly: 'Help is coming. Please don't move your head. I'm keeping you still.' Encourage slow, steady breathing.",
                "duration": "Ongoing",
            },
            {
                "step": 4, "action": "Monitor breathing",
                "detail": "If they stop breathing you may need to open the airway by carefully lifting the chin WITHOUT tilting the head (jaw-thrust manoeuvre). This is a last resort — do only if airway is obstructed.",
                "duration": "Monitor",
            },
            {
                "step": 5, "action": "Wait for paramedics",
                "detail": "Only paramedics with a spinal board and cervical collar should move this person. Inform them immediately: 'Suspected spinal injury.'",
                "duration": "Absolute",
            },
        ],
        "dont": [
            "Do NOT move the head, neck, or spine for any reason other than a blocked airway",
            "Do NOT remove a motorcycle helmet — paramedics do this with two-person technique",
            "Do NOT ask them to sit up, stand, or walk to test their injury",
            "Do NOT place a pillow under their head — it forces neck flexion",
        ],
        "call_when": "Call ambulance immediately. Say 'suspected spinal injury' — they will bring a spinal board.",
        "suspect_if": [
            "High-speed crash or rollover",
            "Neck or back pain after impact",
            "Numbness, tingling, or weakness in arms or legs",
            "Inability to move limbs",
        ],
    },

    "vehicle_fire": {
        "id":      "vehicle_fire",
        "title":   "Vehicle Fire",
        "urgency": "critical",
        "icon":    "🔥",
        "do_first": "Get everyone at least 100 metres away from the vehicle immediately — do not re-enter.",
        "steps": [
            {
                "step": 1, "action": "Evacuate everyone",
                "detail": "Move all occupants and bystanders at least 100 m away. Fuel tank explosions can throw debris much further. Do not delay for belongings or documents.",
                "duration": "Immediate",
            },
            {
                "step": 2, "action": "Turn off the ignition if safely reachable",
                "detail": "Only attempt this if you can reach the key without entering a smoke-filled cabin. Do NOT risk your life.",
                "duration": "Only if safe",
            },
            {
                "step": 3, "action": "Call fire services",
                "detail": "Call emergency services. State clearly: 'Vehicle fire on [road/location].' Fire services take priority over ambulance for this scenario.",
                "duration": "Immediate",
            },
            {
                "step": 4, "action": "Warn approaching traffic",
                "detail": "If safe, activate hazard lights in a nearby vehicle, or ask a bystander to warn approaching drivers from a safe position well back from the fire.",
                "duration": "If safe",
            },
            {
                "step": 5, "action": "Do not attempt to fight the fire",
                "detail": "A small car fire extinguisher (if present) can only be used on a very small, contained fire. A burning car requires professional fire-fighting equipment. Withdraw.",
                "duration": "Absolute",
            },
        ],
        "dont": [
            "Do NOT re-enter a burning or smoke-filled vehicle for any reason",
            "Do NOT use water on a petrol/diesel fire — it spreads the flame",
            "Do NOT stand near the fuel tank area (typically the rear of the vehicle)",
            "Do NOT assume a small flame will stay small",
        ],
        "call_when": "Call fire services AND ambulance simultaneously for any vehicle fire with occupants",
        "explosion_risk": "Fuel tanks can explode. Maintain at least 100 m distance and stay upwind.",
    },

    "general_accident": {
        "id":      "general_accident",
        "title":   "General Road Accident",
        "urgency": "medium",
        "icon":    "🚗",
        "do_first": "Make the scene safe, call emergency services, and keep the injured calm and still.",
        "steps": [
            {
                "step": 1, "action": "Secure the scene",
                "detail": "Turn on hazard lights. If safe, place warning triangles 50–100 m behind the accident in each direction. Do not put yourself in the path of traffic.",
                "duration": "First 2 min",
            },
            {
                "step": 2, "action": "Assess all injured persons",
                "detail": "Walk around the scene quickly. Check each person — conscious? breathing? responding? Identify the most critical person first.",
                "duration": "2–3 min",
            },
            {
                "step": 3, "action": "Do not move injured people",
                "detail": "Unless in immediate danger (fire, fast-moving traffic, water). Moving can worsen undetected spinal injuries. Tell them clearly: 'Help is coming. Please stay still.'",
                "duration": "Until ambulance",
            },
            {
                "step": 4, "action": "Reassure and keep warm",
                "detail": "Stay with the injured. Keep them calm, still, and warm. Talking to them — even just 'you're going to be okay' — reduces shock. Cover with a jacket or blanket.",
                "duration": "Ongoing",
            },
            {
                "step": 5, "action": "Document the scene",
                "detail": "Take photos of vehicle positions, damage, road markings, and skid marks. Note the time, registration plates, number of vehicles, weather, and road conditions for the police report.",
                "duration": "When safe",
            },
        ],
        "dont": [
            "Do NOT move vehicles before police arrive if anyone is injured",
            "Do NOT leave the scene — this is a legal offence in most countries",
            "Do NOT remove helmets from motorcyclists unless the airway is obstructed",
            "Do NOT discuss fault with the other parties at the scene",
        ],
        "call_when": "Police for any injury accident. Ambulance if anyone is hurt or complaining of pain.",
        "useful_to_note": [
            "Exact location (road name, junction, landmark)",
            "Number of vehicles and registration plates",
            "Approximate number of casualties",
            "Any hazards (fuel leak, debris on road)",
        ],
    },
}


# ── Guide class ───────────────────────────────────────────────────────────────

class FirstAidGuide:
    """Retrieve and surface first-aid guidance for road accident scenarios."""

    def list_scenarios(self) -> List[dict]:
        """Summary list — for scenario picker UI."""
        return [
            {
                "id":       v["id"],
                "title":    v["title"],
                "urgency":  v["urgency"],
                "icon":     v["icon"],
                "do_first": v["do_first"],
            }
            for v in _GUIDES.values()
        ]

    def get_guide(self, scenario_id: str) -> Optional[dict]:
        """Full guide for a scenario id."""
        return _GUIDES.get(scenario_id)

    def get_quick_card(self, scenario_id: str) -> Optional[dict]:
        """Condensed card — first 3 steps + do_first only."""
        g = _GUIDES.get(scenario_id)
        if not g:
            return None
        return {
            "id":       g["id"],
            "title":    g["title"],
            "urgency":  g["urgency"],
            "icon":     g["icon"],
            "do_first": g["do_first"],
            "steps":    g["steps"][:3],
        }

    def from_assessment(self, assessment: dict) -> List[dict]:
        """Return full guides based on triage assessment output."""
        ids = assessment.get("first_aid_scenarios", ["general_accident"])
        return [g for sid in ids if (g := _GUIDES.get(sid))]

    def from_assessment_quick(self, assessment: dict) -> List[dict]:
        """Return quick cards based on triage assessment output."""
        ids = assessment.get("first_aid_scenarios", ["general_accident"])
        return [c for sid in ids if (c := self.get_quick_card(sid))]
