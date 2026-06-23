"""Bilingual keyword normalization for voice intent matching.

Maps Kannada/Hindi (native script + common Latin transliterations from Saaras
codemix) to English command tokens consumed by ``backend/voice/intent.py``.

Coverage (curated, data-driven):
- Navigation: open/go/show/navigate/take, pages (incidents, forecast, field, …)
- Read: situation/status/brief/what's happening, now/right now
- Corridor ops: corridor, select/fly/zoom/focus, close/open corridor
- Mutations: close, draft advisory/order, approve, publish, bandobast, inject
  scenarios (rally/concert/vip/protest), triage, vision verify, override, ack
- Replay UI: play/pause/resume, shift, date, scrub, speed, restart replay
- Layers/drawers: risk/units/incidents/diversions/hoysala, toggle/show/hide
- Confirm/cancel: yes/no/confirm/cancel/proceed

Limitations:
- Dictionary-only; unknown words are left intact (proper nouns like corridor
  names should survive when STT transliterates them to Latin).
- No syntactic reordering — output is an English-ish token sequence for regex
  rules, not grammatical English.
- Hindi/Kannada homographs and dialect variants may miss unless listed.
- Extend ``_PHRASE_MAP`` / ``_TOKEN_MAP`` for new commands.
"""
from __future__ import annotations

import re
from typing import Iterable

# ---------------------------------------------------------------------------
# Phrase replacements (longest match first at runtime)
# ---------------------------------------------------------------------------
_PHRASE_MAP: dict[str, str] = {
    # --- English-ish codemix phrases (STT output) ---
    "close corridor": "close corridor",
    "open corridor": "open corridor",
    "select corridor": "select corridor",
    "draft advisory": "draft advisory",
    "draft order": "draft order",
    "publish plan": "publish plan",
    "generate bandobast": "generate bandobast",
    "action queue": "action queue",
    "vision verify": "vision verify",
    "replay from start": "replay from start",
    "right now": "right now",
    "what's happening": "what's happening",
    "whats happening": "whats happening",
    "what is happening": "what is happening",
    "go to": "go to",
    "take me": "take me",
    "show me": "show me",
    "turn on": "turn on",
    "turn off": "turn off",
    "switch to": "switch to",
    "change to": "change to",
    "set date": "set date",
    "scrub to": "scrub to",
    "fly to": "fly to",
    "zoom to": "zoom to",
    "approve briefing": "approve briefing",
    "simulate scenario": "simulate scenario",
    "override action": "override action",
    # --- Kannada phrases ---
    "ಕಾರಿಡಾರ್ ಮುಚ್ಚು": "close corridor",
    "ಕಾರಿಡಾರ್ ತೆರೆ": "open corridor",
    "ಕಾರಿಡಾರ್ ಆಯ್ಕೆ": "select corridor",
    "ಈಗ ಸ್ಥಿತಿ": "situation now",
    "ಈಗಿನ ಸ್ಥಿತಿ": "situation now",
    "ಸ್ಥಿತಿ ತೋರಿಸು": "show situation",
    "ಸ್ಥಿತಿ ತೋರಿಸಿ": "show situation",
    "ಅಡ್ವೈಸರಿ ಡ್ರಾಫ್ಟ್": "draft advisory",
    "ಯೋಜನೆ ಪ್ರಕಟಿಸು": "publish plan",
    "ಬ್ಯಾಂಡೋಬಾಸ್ಟ್": "bandobast",
    "ರಿಸ್ಕ್ ಲೇಯರ್": "risk layer",
    "ಯುನಿಟ್ಸ್ ಲೇಯರ್": "units layer",
    "ಶಿಫ್ಟ್ ಬದಲಾಯಿಸು": "switch shift",
    "ರೀಪ್ಲೇ ಪ್ರಾರಂಭ": "restart replay",
    # --- Hindi phrases ---
    "कॉरिडोर बंद": "close corridor",
    "गलियारा बंद": "close corridor",
    "कॉरिडोर खोल": "open corridor",
    "गलियारा खोल": "open corridor",
    "कॉरिडोर चुन": "select corridor",
    "अभी स्थिति": "situation now",
    "स्थिति दिखाओ": "show situation",
    "स्थिति बताओ": "show situation",
    "स्थिति क्या": "what situation",
    "सलाह ड्राफ्ट": "draft advisory",
    "योजना प्रकाशित": "publish plan",
    "रिस्क लेयर": "risk layer",
    "यूनिट्स लेयर": "units layer",
    "रीप्ले शुरू": "restart replay",
    "पहली घटना": "first incident",
    "दूसरी घटना": "second incident",
    "band karo": "close",
    "band kar do": "close",
    "band karo corridor": "close corridor",
    "khol do": "open",
    "dikha do": "show",
    "dikhao abhi": "show now",
    "abhi sthiti": "situation now",
    "abhi ki sthiti": "situation now",
    "corridor band": "close corridor",
    "corridor muchchu": "close corridor",
    "corridor close": "close corridor",
    "muchchu corridor": "close corridor",
    "karidar muchchu": "close corridor",
    "karidar band": "close corridor",
}

# ---------------------------------------------------------------------------
# Single-token replacements (native script + transliterations)
# ---------------------------------------------------------------------------
_TOKEN_MAP: dict[str, str] = {
    # --- Shared / English loanwords in codemix ---
    "corridor": "corridor",
    "karidar": "corridor",
    "koridor": "corridor",
    "ಕಾರಿಡಾರ್": "corridor",
    "कॉरिडोर": "corridor",
    "गलियारा": "corridor",
    "incident": "incident",
    "incidents": "incidents",
    "ಘಟನೆ": "incident",
    "घटना": "incident",
    "shift": "shift",
    "ಶಿಫ್ಟ್": "shift",
    "शिफ्ट": "shift",
    "layer": "layer",
    "ಲೇಯರ್": "layer",
    "लेयर": "layer",
    "advisory": "advisory",
    "ಅಡ್ವೈಸರಿ": "advisory",
    "bandobast": "bandobast",
    "ಬ್ಯಾಂಡೋಬಾಸ್ಟ್": "bandobast",
    "play": "play",
    "pause": "pause",
    "resume": "resume",
    # --- Nav / show / open / close ---
    "show": "show",
    "open": "open",
    "close": "close",
    "go": "go",
    "navigate": "navigate",
    "select": "select",
    "fly": "fly",
    "zoom": "zoom",
    "focus": "focus",
    "toggle": "toggle",
    "hide": "hide",
    "ತೋರಿಸು": "show",
    "ತೋರಿಸಿ": "show",
    "ತೋರಿಸ": "show",
    "ತೆರೆ": "open",
    "ತೆರೆಯಿರಿ": "open",
    "ತೆರೆಯ": "open",
    "ಮುಚ್ಚು": "close",
    "ಮುಚ್ಚಿ": "close",
    "ಮುಚ್ಚ": "close",
    "ಆಯ್ಕೆ": "select",
    "ಆಯ್ಕೆಮಾಡು": "select",
    "ಹೋಗು": "go",
    "ನ್ಯಾವಿಗೇಟ್": "navigate",
    "torisu": "show",
    "torisi": "show",
    "toris": "show",
    "tere": "open",
    "teri": "open",
    "muchchu": "close",
    "muchchi": "close",
    "mucchu": "close",
    "aayke": "select",
    "ayke": "select",
    "दिखाओ": "show",
    "दिखा": "show",
    "दिखाइए": "show",
    "खोलो": "open",
    "खोल": "open",
    "खोलिए": "open",
    "बंद": "close",
    "बन्द": "close",
    "चुनो": "select",
    "चुन": "select",
    "चयन": "select",
    "dikhao": "show",
    "dikha": "show",
    "dikhaiye": "show",
    "kholo": "open",
    "khol": "open",
    "band": "close",
    "chuno": "select",
    "chun": "select",
    # --- Read / time ---
    "situation": "situation",
    "status": "status",
    "now": "now",
    "today": "today",
    "tomorrow": "tomorrow",
    "yesterday": "yesterday",
    "ಸ್ಥಿತಿ": "situation",
    "ಸಾರಾಂಶ": "status",
    "ಈಗ": "now",
    "ಇಂದು": "today",
    "ನಾಳೆ": "tomorrow",
    "ನಿನ್ನೆ": "yesterday",
    "sthiti": "situation",
    "stithi": "situation",
    "sthithi": "situation",
    "halat": "situation",
    "haalat": "situation",
    "iga": "now",
    "eege": "now",
    "indu": "today",
    "naale": "tomorrow",
    "ninne": "yesterday",
    "अभी": "now",
    "स्थिति": "situation",
    "हालत": "situation",
    "हालात": "situation",
    "स्थिती": "situation",
    "abhi": "now",
    "aaj": "today",
    "kal": "tomorrow",
    # --- Replay / playback ---
    "play": "play",
    "pause": "pause",
    "stop": "stop",
    "resume": "resume",
    "restart": "restart",
    "replay": "replay",
    "faster": "faster",
    "slower": "slower",
    "ನಿಲುಗಿಸು": "pause",
    "ನಿಲ್ಲಿಸು": "stop",
    "ಆಡು": "play",
    "ಮತ್ತೆ": "restart",
    "nilugisu": "pause",
    "nillisu": "stop",
    "aadu": "play",
    "matte": "restart",
    "रोको": "pause",
    "रुको": "stop",
    "चलाओ": "play",
    "फिर": "restart",
    "roko": "pause",
    "ruko": "stop",
    "chalaao": "play",
    "chala": "play",
    # --- Mutations ---
    "approve": "approve",
    "confirm": "confirm",
    "cancel": "cancel",
    "yes": "yes",
    "no": "no",
    "draft": "draft",
    "publish": "publish",
    "generate": "generate",
    "inject": "inject",
    "triage": "triage",
    "override": "override",
    "acknowledge": "acknowledge",
    "ack": "ack",
    "assign": "assign",
    "proceed": "proceed",
    "draft": "draft",
    "plan": "plan",
    "order": "order",
    "briefing": "briefing",
    "vision": "vision",
    "verify": "verify",
    "rally": "rally",
    "concert": "concert",
    "vip": "vip",
    "protest": "protest",
    "simulate": "simulate",
    "scenario": "scenario",
    "ಒಪ್ಪಿಸು": "approve",
    "ರದ್ದು": "cancel",
    "ಹೌದು": "yes",
    "ಇಲ್ಲ": "no",
    "प्रकाशित": "publish",
    "मंजूर": "approve",
    "रद्द": "cancel",
    "हाँ": "yes",
    "हां": "yes",
    "नहीं": "no",
    "nahin": "no",
    "haan": "yes",
    "oppisu": "approve",
    "raddu": "cancel",
    "houdu": "yes",
    "illa": "no",
    "manjur": "approve",
    "radd": "cancel",
    # --- Layers / pages (often English in codemix; include Indic aliases) ---
    "risk": "risk",
    "units": "units",
    "diversions": "diversions",
    "hoysala": "hoysala",
    "alerts": "alerts",
    "copilot": "copilot",
    "forecast": "forecast",
    "incidents": "incidents",
    "field": "field",
    "simulate": "simulate",
    "analytics": "analytics",
    "settings": "settings",
    "briefing": "briefing",
    "deploy": "deploy",
    "deployment": "deployment",
    "surge": "surge",
    "home": "home",
    "command": "command",
    "drawer": "drawer",
    "action": "action",
    "actions": "actions",
    "queue": "queue",
    "morning": "morning",
    "evening": "evening",
    "night": "night",
    "afternoon": "afternoon",
    "overnight": "overnight",
    "day": "day",
    "first": "first",
    "second": "second",
    "third": "third",
    "top": "top",
    "latest": "latest",
    "next": "next",
    "ರಿಸ್ಕ್": "risk",
    "ಯುನಿಟ್ಸ್": "units",
    "ರात्रि": "night",
    "सुबह": "morning",
    "शाम": "evening",
    "रात": "night",
    "subah": "morning",
    "shaam": "evening",
    "raat": "night",
    "belige": "morning",
    "sanje": "evening",
    "ratri": "night",
    "pehla": "first",
    "pehli": "first",
    "dusra": "second",
    "dusri": "second",
    "teesra": "third",
    "teesri": "third",
    "modlu": "first",
    "eradu": "second",
    "mooru": "third",
}

# Sort phrases longest-first for greedy replacement.
_PHRASES_SORTED: list[tuple[str, str]] = sorted(
    _PHRASE_MAP.items(), key=lambda kv: len(kv[0]), reverse=True,
)

# Kannada + Devanagari digit → ASCII
_INDIC_DIGIT_TRANS = str.maketrans(
    "०१२३४५६७८९" + "೦೧೨೩೪೫೬೭೮೯",
    "0123456789" * 2,
)

_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _lang_prefix(src_lang: str | None) -> str:
    if not src_lang:
        return ""
    return src_lang.lower().split("-")[0]


def _should_normalize(text: str, src_lang: str | None) -> bool:
    prefix = _lang_prefix(src_lang)
    if prefix == "en":
        return False
    if prefix in ("kn", "hi"):
        return True
    # Auto-detect when language unknown but transcript is Indic script.
    if not prefix and (_KANNADA_RE.search(text) or _DEVANAGARI_RE.search(text)):
        return True
    return False


def _split_token(token: str) -> tuple[str, str, str]:
    m = re.match(r"^([^\w\u0C80-\u0CFF\u0900-\u097F]*)(.+?)([^\w\u0C80-\u0CFF\u0900-\u097F]*)$", token)
    if not m:
        return "", token, ""
    return m.group(1), m.group(2), m.group(3)


def _map_token(core: str) -> str:
    if not core:
        return core
    hit = _TOKEN_MAP.get(core)
    if hit:
        return hit
    lower = core.lower()
    if lower != core:
        hit = _TOKEN_MAP.get(lower)
        if hit:
            return hit
    return core


def _apply_phrases(text: str) -> str:
    out = text
    for src, dst in _PHRASES_SORTED:
        if src.isascii():
            out = re.sub(re.escape(src), dst, out, flags=re.IGNORECASE)
        else:
            out = out.replace(src, dst)
    return out


def _apply_tokens(text: str) -> str:
    parts = re.split(r"(\s+)", text)
    mapped: list[str] = []
    for part in parts:
        if not part or part.isspace():
            mapped.append(part)
            continue
        prefix, core, suffix = _split_token(part)
        mapped.append(prefix + _map_token(core) + suffix)
    return "".join(mapped)


def _normalize_numerals(text: str) -> str:
    return text.translate(_INDIC_DIGIT_TRANS)


def normalize_for_intent(text: str, src_lang: str | None = None) -> str:
    """Return English-token text for ``intent.py`` rule matching.

    English (``en*``) input is returned unchanged. Kannada/Hindi input is
    passed through phrase then token maps; unmapped tokens (e.g. corridor names)
    are preserved.
    """
    raw = (text or "").strip()
    if not raw:
        return ""
    if not _should_normalize(raw, src_lang):
        return raw

    normalized = _normalize_numerals(raw)
    normalized = _apply_phrases(normalized)
    normalized = _apply_tokens(normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def coverage_summary() -> dict[str, Iterable[str]]:
    """Return map categories for docs/tests (not used at runtime)."""
    return {
        "phrases": sorted(_PHRASE_MAP.keys()),
        "tokens": sorted(_TOKEN_MAP.keys()),
    }
