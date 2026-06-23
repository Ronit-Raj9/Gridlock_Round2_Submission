"""Voice slot extractors and shared whole-word matchers."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

_PAGE_ROUTES: dict[str, str] = {
    "incidents": "/incidents",
    "surge": "/surge",
    "forecast": "/forecast",
    "deploy": "/deploy",
    "deployment": "/deploy",
    "copilot": "/copilot",
    "settings": "/settings",
    "home": "/",
    "command": "/",
    "briefing": "/briefing",
    "diversions": "/diversions",
    "bandobast": "/bandobast",
    "field": "/field",
    "simulate": "/simulate",
    "simulation": "/simulate",
    "analytics": "/analytics",
}

_LAYER_ALIASES: dict[str, str] = {
    "risk": "risk",
    "units": "units",
    "incident": "incidents",
    "incidents": "incidents",
    "diversion": "diversions",
    "diversions": "diversions",
    "hoysala": "hoysala",
}

_SHIFT_ALIASES: dict[str, int] = {
    "morning": 1,
    "day": 1,
    "s1": 1,
    "evening": 2,
    "afternoon": 2,
    "s2": 2,
    "night": 3,
    "overnight": 3,
    "s3": 3,
}

_RELATIVE_OFFSETS: dict[str, int] = {
    "today": 0,
    "tomorrow": 1,
    "yesterday": -1,
}

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def word_in(text: str, word: str) -> bool:
    return bool(re.search(rf"\b{re.escape(word)}\b", (text or "").lower()))


def mentions(text: str, root: str) -> bool:
    return bool(re.search(rf"\b{re.escape(root)}s?\b", (text or "").lower()))


def phrase_in(text: str, phrase: str) -> bool:
    return phrase.lower() in (text or "").lower()


def resolve_page(text: str) -> str | None:
    t = (text or "").lower()
    for name, path in _PAGE_ROUTES.items():
        if word_in(t, name):
            return path
    return None


def page_name_in(text: str) -> bool:
    return resolve_page(text) is not None


def parse_layer(text: str) -> str | None:
    t = (text or "").lower()
    for alias, layer in _LAYER_ALIASES.items():
        if word_in(t, alias):
            return layer
    return None


def parse_speed(text: str) -> int | None:
    t = (text or "").lower()
    m = re.search(r"(?:speed\s*)?(1|4|16)\s*x", t)
    if m:
        return int(m.group(1))
    if phrase_in(t, "fastest") or phrase_in(t, "16x"):
        return 16
    if phrase_in(t, "4x"):
        return 4
    if phrase_in(t, "1x") or phrase_in(t, "normal speed"):
        return 1
    if word_in(t, "faster") or word_in(t, "slower"):
        return None
    return None


def normalize_hour(hour: int, ampm: str | None) -> int:
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    return hour % 24


def parse_time(text: str) -> tuple[int | None, int | None]:
    t = (text or "").lower()
    m = re.search(r"(\d{1,2})\s*:\s*(\d{1,2})\s*(am|pm)?", t)
    if m:
        hour = normalize_hour(int(m.group(1)), m.group(3))
        return hour, int(m.group(2)) % 60
    m = re.search(r"scrub(?:\s+to)?\s+(\d{1,2})\s*(am|pm)?", t)
    if m:
        return normalize_hour(int(m.group(1)), m.group(2)), 0
    m = re.search(r"(\d{1,2})\s*(pm|am)", t)
    if m:
        return normalize_hour(int(m.group(1)), m.group(2)), 0
    m = re.search(r"hour\s+(\d{1,2})", t)
    if m:
        return int(m.group(1)) % 24, 0
    return None, None


def parse_shift(text: str) -> int | None:
    t = (text or "").lower()
    m = re.search(r"shift\s+(\d)", t)
    if m:
        val = int(m.group(1))
        return val if 1 <= val <= 3 else None
    for alias, sid in _SHIFT_ALIASES.items():
        if word_in(t, alias) and word_in(t, "shift"):
            return sid
    if phrase_in(t, "switch to") or phrase_in(t, "change to"):
        for alias, sid in _SHIFT_ALIASES.items():
            if word_in(t, alias):
                return sid
    return None


def _parse_iso(s: str) -> date | None:
    s = (s or "").strip()
    if not _ISO_DATE_RE.fullmatch(s):
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _anchor_date(override: str | None = None) -> str:
    """Ops/replay 'today': explicit override, else dataset default via resolve_date."""
    if override:
        parsed = _parse_iso(override)
        return parsed.isoformat() if parsed else override
    try:
        from backend.main import app
        from backend.util import resolve_date

        ctx = getattr(app.state, "appctx", None)
        if ctx is not None:
            return resolve_date(ctx, None)
    except Exception:
        pass
    return date.today().isoformat()


def _resolve_relative_token(token: str, anchor: str) -> str | None:
    key = (token or "").lower().strip(" .,")
    offset = _RELATIVE_OFFSETS.get(key)
    if offset is None:
        return None
    base = _parse_iso(anchor)
    if base is None:
        return None
    return (base + timedelta(days=offset)).isoformat()


def _resolve_date_token(token: str, anchor: str) -> str | None:
    token = (token or "").strip(" .,")
    if not token:
        return None
    iso = _parse_iso(token)
    if iso is not None:
        return iso.isoformat()
    return _resolve_relative_token(token, anchor)


def parse_date(text: str, *, anchor_date: str | None = None) -> str | None:
    t = (text or "").lower()
    anchor = _anchor_date(anchor_date)

    m = re.search(r"(\d{4}-\d{2}-\d{2})", t)
    if m:
        return m.group(1)

    m = re.search(r"set\s+date\s+to\s+(\S+)", t)
    if m:
        resolved = _resolve_date_token(m.group(1), anchor)
        if resolved:
            return resolved

    for word in _RELATIVE_OFFSETS:
        if word_in(t, word):
            resolved = _resolve_relative_token(word, anchor)
            if resolved:
                return resolved

    return None


def extract_corridor_label(text: str, pattern: str) -> str | None:
    m = re.search(pattern, (text or ""), re.I)
    if m:
        label = m.group(1).strip(" .,")
        return label or None
    return None


def extract_corridor_for_read(text: str) -> str | None:
    patterns = (
        r"(?:what(?:'s| is) the )?(?:situation|status)\s+(?:at|on|for|in)\s+(.+?)(?:\s+right now)?$",
        r"(?:situation|status)\s+(?:at|on|for|in)\s+(.+?)(?:\s+right now)?$",
        r"at\s+(.+?)\s+right now$",
        r"(?:brief me on|read me)\s+(.+)$",
    )
    for pattern in patterns:
        label = extract_corridor_label(text, pattern)
        if label:
            return label
    return None


def parse_override_reason(text: str) -> str | None:
    t = (text or "").strip()
    for marker in (" because ", " due to ", " reason "):
        idx = t.lower().find(marker.strip())
        if idx >= 0:
            reason = t[idx + len(marker.strip()):].strip(" .")
            if reason:
                return reason
    m = re.search(
        r"override(?:\s+action)?\s+(?:\w+\s+){0,6}(?:because|due to)\s+(.+)",
        t, re.I,
    )
    if m:
        reason = m.group(1).strip(" .")
        return reason or None
    return None


def split_compound(text: str) -> list[str]:
    """Split compound utterances on and/then/comma joiners."""
    t = (text or "").strip()
    if not t:
        return []
    for sep in (r"\s+and then\s+", r"\s+then\s+", r"\s+and\s+"):
        parts = re.split(sep, t, flags=re.I)
        if len(parts) > 1:
            return [p.strip() for p in parts if p.strip()]
    if "," in t:
        parts = [p.strip() for p in t.split(",") if p.strip()]
        if len(parts) > 1:
            return parts
    return [t]


def normalize_for_intent(text: str, src_lang: str | None = None) -> str:
    try:
        from backend.voice.lang import normalize_for_intent as _norm  # type: ignore[import-not-found]
    except ImportError:
        return (text or "").strip()
    return _norm(text, src_lang)
