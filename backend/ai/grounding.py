"""Grounding-verify for assistant output.

Reuses the idea from ``src.briefing.grounding_ok``: every numeric token in the
generated text must appear in the set of allowed (source) numbers. For free-form
chat we build the allowed set from the structured ``sources`` the template/agent
collected (forecast rows, optimizer KPIs, counts), then check the text.

Template answers are grounded by construction (they only emit allowed numbers);
this module exists to gate the OPTIONAL LLM path and to flag any drift.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_TIME_RE = re.compile(r"\b\d{1,2}-\d{2}\b")  # shift labels like "06-14"
# Standard/spec references (e.g. "IRC SP:55", "EPSG:32643") are names, not metrics.
_STD_RE = re.compile(r"\b[A-Za-z]{2,}[ :\-]?\d+\b")


def numbers_in(text: str) -> set[float]:
    """Numeric tokens in ``text`` (dates/shift-labels/standard-refs stripped)."""
    text = _DATE_RE.sub(" ", text or "")
    text = _TIME_RE.sub(" ", text)
    text = _STD_RE.sub(" ", text)
    out: set[float] = set()
    for m in _NUM_RE.findall(text):
        try:
            out.add(round(float(m), 2))
        except ValueError:
            continue
    return out


def _add(allowed: set[float], v: Any) -> None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return
    allowed.add(round(f, 2))
    allowed.add(round(f, 1))
    allowed.add(round(f, 0))


def allowed_numbers(values: Iterable[Any]) -> set[float]:
    """Build the allowed-number set from a flat iterable of source values."""
    allowed: set[float] = {0.0}
    for v in values:
        _add(allowed, v)
    return allowed


def collect_source_values(sources: list[dict]) -> list[Any]:
    """Flatten the assistant's ``sources`` list into candidate numeric values."""
    vals: list[Any] = []
    for s in sources or []:
        for k, v in (s or {}).items():
            if k in ("kind", "label", "corridor_name", "name", "date", "shift_label"):
                continue
            if isinstance(v, (int, float)):
                vals.append(v)
            elif isinstance(v, dict):
                vals.extend(x for x in v.values() if isinstance(x, (int, float)))
            elif isinstance(v, list):
                vals.extend(x for x in v if isinstance(x, (int, float)))
    return vals


def grounding_ok(text: str, sources: list[dict], extra: Iterable[Any] = ()) -> bool:
    """True iff every number in ``text`` is justified by ``sources`` (+ extra).

    Small integers 1..50 are always allowed (ranks, counts, list ordinals) so the
    check targets *fabricated metrics*, not incidental enumeration.
    """
    allowed = allowed_numbers(list(collect_source_values(sources)) + list(extra))
    for i in range(0, 51):
        allowed.add(float(i))
    used = numbers_in(text)
    ungrounded = {n for n in used if n not in allowed}
    return len(ungrounded) == 0
