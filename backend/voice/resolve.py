"""Corridor name/alias resolution for voice utterances."""
from __future__ import annotations

import difflib
import functools

import pandas as pd

from src.config import KNOWN_CHOKEPOINTS, KNOWN_CHOKEPOINT_COORDS, PATHS

_FUZZY_CUTOFF = 0.8
_MATCH_KM = 3.0


@functools.lru_cache(maxsize=1)
def _corridors_df() -> pd.DataFrame | None:
    path = PATHS.get("corridors")
    if not path:
        return None
    try:
        return pd.read_csv(path)
    except (OSError, pd.errors.EmptyDataError):
        return None


def _chokepoint_coords() -> dict[str, tuple[float, float]]:
    return {ck: (float(la), float(lo)) for ck, la, lo in KNOWN_CHOKEPOINT_COORDS}


def _build_alias_map(names: dict[int, str]) -> dict[str, int]:
    """Map lowercase aliases (corridor names + KNOWN_CHOKEPOINTS) → corridor_id."""
    aliases: dict[str, int] = {}
    norm_names: dict[int, str] = {}

    for cid_raw, name in names.items():
        cid = int(cid_raw)
        nm = str(name).lower().strip()
        if nm:
            aliases[nm] = cid
            norm_names[cid] = nm

    df = _corridors_df()
    coords = _chokepoint_coords()

    for ck in KNOWN_CHOKEPOINTS:
        ck_l = ck.lower().strip()
        matched: int | None = None

        for cid, nm in norm_names.items():
            if ck_l in nm or nm in ck_l:
                matched = cid
                break

        if matched is None and df is not None and ck in coords:
            from src.diversion import haversine_km

            la, lo = coords[ck]
            best: tuple[float, int] | None = None
            for row in df.itertuples(index=False):
                d = haversine_km(la, lo, float(row.lat), float(row.lon))
                if best is None or d < best[0]:
                    best = (d, int(row.corridor_id))
            if best is not None and best[0] <= _MATCH_KM:
                matched = best[1]

        if matched is not None:
            aliases[ck_l] = matched

    return aliases


def _cid_for_label(label: str, aliases: dict[str, int], names: dict[int, str]) -> int | None:
    key = label.lower().strip()
    if key in aliases:
        return aliases[key]
    for cid_raw, name in names.items():
        if str(name).lower().strip() == key:
            return int(cid_raw)
    return None


def resolve_corridor(text: str, names: dict[int, str]) -> int | None:
    """Resolve a corridor id from free text.

    Uses KNOWN_CHOKEPOINTS geo/name aliases, case-insensitive substring match on
    corridor names, then difflib fuzzy fallback (cutoff 0.8). Returns None when
    ambiguous (>1 strong match) or no match.
    """
    t = (text or "").lower().strip()
    if not t or not names:
        return None

    aliases = _build_alias_map(names)
    strong: set[int] = set()

    for alias, cid in sorted(aliases.items(), key=lambda kv: -len(kv[0])):
        if len(alias) >= 3 and alias in t:
            strong.add(cid)

    for cid_raw, name in names.items():
        nm = str(name).lower().strip()
        if len(nm) >= 3 and nm in t:
            strong.add(int(cid_raw))

    if len(strong) == 1:
        return next(iter(strong))
    if len(strong) > 1:
        return None

    fuzzy: set[int] = set()
    labels = list(aliases.keys()) + [str(n).lower().strip() for n in names.values() if n]
    for label in labels:
        if len(label) < 3:
            continue
        if difflib.SequenceMatcher(None, t, label).ratio() >= _FUZZY_CUTOFF:
            cid = _cid_for_label(label, aliases, names)
            if cid is not None:
                fuzzy.add(cid)
        for token in t.split():
            if len(token) >= 4 and difflib.SequenceMatcher(None, token, label).ratio() >= _FUZZY_CUTOFF:
                cid = _cid_for_label(label, aliases, names)
                if cid is not None:
                    fuzzy.add(cid)

    if len(fuzzy) == 1:
        return next(iter(fuzzy))
    return None
