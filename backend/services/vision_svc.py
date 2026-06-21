"""Stub VLM verification for incident images."""
from __future__ import annotations

import hashlib


def verify(
    image_b64: str,
    claim: str | None = None,
    incident_id: str | None = None,
) -> dict:
    """Deterministic stub VLM verdict — no external API (graceful offline fallback)."""
    seed_src = (incident_id or "") + (image_b64[:64] if image_b64 else "") + (claim or "")
    seed = int(hashlib.sha256(seed_src.encode()).hexdigest()[:8], 16)

    if seed % 5 == 0:
        verified, violations, conf = False, ["low_light", "occlusion"], 0.45
        description = "Image inconclusive — low light or occlusion near barricade taper zone."
    elif seed % 3 == 0:
        verified, violations, conf = True, ["queue_spillback", "lane_block"], 0.82
        description = "Congestion and lane block confirmed near forecast hotspot."
    else:
        verified, violations, conf = True, ["wrong_way", "no_helmet"], 0.76
        description = "Two-wheeler wrong-way movement detected near barricade taper zone."

    if claim:
        description = f"{description} Claim: {claim[:120]}."

    return {
        "verified": verified,
        "description": description,
        "violations": violations,
        "confidence": conf,
        "mode": "stub-vlm",
        "proposal": True,
    }