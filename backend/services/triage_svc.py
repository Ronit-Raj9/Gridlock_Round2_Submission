"""Rule-based incident triage from free text."""
from __future__ import annotations

import re


_RULES: list[tuple[str, str, str, str, float, list[str]]] = [
    (r"ambulance|medical|casualty|injur", "Medical emergency", "critical", "DCP Control Room", 0.92,
     ["Dispatch ambulance escort", "Open green corridor", "Notify nearest hospital"]),
    (r"fire|smoke|explosion", "Fire / hazmat", "critical", "DCP Control Room", 0.9,
     ["Dispatch fire liaison", "Close adjacent ramps", "Evacuate taper zone"]),
    (r"vip|convoy|minister", "VIP movement", "warning", "ACP VIP Cell", 0.88,
     ["Coordinate green corridor", "Hold conflicting movements", "Log in audit trail"]),
    (r"accident|collision|overturn", "Road accident", "warning", "ACP Traffic North", 0.86,
     ["Deploy PCR", "Set advance-warning zone", "Check diversion readiness"]),
    (r"protest|rally|crowd", "Crowd / protest", "warning", "ACP Law & Order", 0.84,
     ["Stage barricade team", "Monitor choke points", "Brief sector officer"]),
    (r"closure|block|jam|congestion|breakdown", "Traffic congestion / breakdown", "watch",
     "ACP Traffic North", 0.8, ["Acknowledge", "Pre-position PCR", "Monitor 30 min"]),
]


def _tier_map(priority: str) -> str:
    """Map internal priority labels to frontend AlertTier."""
    if priority == "high":
        return "warning"
    return priority


def classify(
    incident_id: str,
    description: str | None = None,
    *,
    corridor_name: str | None = None,
) -> dict:
    """Classify an inbound incident report and suggest routing."""
    text = (description or incident_id or "").lower()
    cname = corridor_name or "corridor"

    for pattern, category, priority, route_to, conf, actions in _RULES:
        if re.search(pattern, text):
            return {
                "incident_id": incident_id,
                "category": category,
                "priority": _tier_map(priority),
                "route_to": route_to,
                "summary": (
                    f"Classified inbound report for {cname} — "
                    f"{category.lower()} ({_tier_map(priority)})."
                ),
                "suggested_actions": actions,
                "confidence": conf,
                "mode": "rules",
                "proposal": True,
            }

    return {
        "incident_id": incident_id,
        "category": "Unplanned micro-event",
        "priority": "watch",
        "route_to": "Sector officer",
        "summary": (
            f"Default micro-event triage for {cname} — escalate if field confirms severity."
        ),
        "suggested_actions": ["Acknowledge", "Field verify", "Monitor 30 min"],
        "confidence": 0.65,
        "mode": "rules",
        "proposal": True,
    }