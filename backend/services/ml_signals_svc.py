"""Pure ML signal helpers for Layer B voice context (no FastAPI)."""
from __future__ import annotations

from typing import Any, Literal

from backend.data.artifacts import AppCtx
from backend.services import hawkes_svc

Basis = Literal["SHIFT", "CORPUS_ROLLUP"]

# F7 corpus-wide fallback sentinel: date IS NULL & shift_id == 0 (one row per corridor).
_ROLLUP_SHIFT_SENTINEL = 0
_MIN_SHIFT_EVENTS = 3


def _corridor_name(names: dict, cid: int) -> str:
    return names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"


def _has_shift_keys(frame) -> bool:
    cols = set(frame.columns)
    return "date" in cols and ("shift_id" in cols or "shift" in cols)


def _shift_col(frame) -> str:
    return "shift_id" if "shift_id" in frame.columns else "shift"


def _rollup_sentinel_frame(frame):
    """F7 fallback rows: date IS NULL & shift_id == 0 (21 corridors)."""
    if frame is None or frame.empty or not _has_shift_keys(frame):
        return frame
    sc = _shift_col(frame)
    sub = frame[frame["date"].isna() & (frame[sc] == _ROLLUP_SHIFT_SENTINEL)]
    return sub if not sub.empty else frame


def _filter_shift_frame(frame, date: str | None, shift: int | None):
    """Return (subset, basis) — SHIFT when keyed, else F7 corpus rollup sentinel."""
    if frame is None or frame.empty:
        return frame, "CORPUS_ROLLUP"
    rollup = _rollup_sentinel_frame(frame)
    if not _has_shift_keys(frame):
        return frame, "CORPUS_ROLLUP"
    if date is None or shift is None:
        return rollup, "CORPUS_ROLLUP"
    sc = _shift_col(frame)
    sub = frame[(frame["date"] == date) & (frame[sc] == int(shift))]
    if not sub.empty:
        return sub, "SHIFT"
    return rollup, "CORPUS_ROLLUP"


def _n_events_from_row(row) -> int | None:
    if row is None:
        return None
    try:
        if hasattr(row, "index") and "n_events" in row.index:
            return int(row["n_events"])
    except (TypeError, ValueError):
        pass
    return None


def _low_sample(basis: Basis, n_events: int | None) -> bool:
    return basis == "SHIFT" and n_events is not None and n_events < _MIN_SHIFT_EVENTS


def _corridor_row(
    scoped,
    rollup,
    corridor_id: int,
    *,
    basis: Basis,
) -> tuple[Any, Basis, bool]:
    """Pick shift row when present; corpus sentinel only when no shift row."""
    cid = int(corridor_id)
    sub = scoped[scoped["corridor_id"] == cid] if scoped is not None and not scoped.empty else scoped

    if basis == "SHIFT" and sub is not None and not sub.empty:
        row = sub.iloc[0]
        n_ev = _n_events_from_row(row)
        if n_ev is None or n_ev >= 1:
            return row, "SHIFT", _low_sample("SHIFT", n_ev)

    if rollup is not None and not rollup.empty:
        fb = rollup[rollup["corridor_id"] == cid]
        if not fb.empty:
            return fb.iloc[0], "CORPUS_ROLLUP", False

    if sub is not None and not sub.empty:
        row = sub.iloc[0]
        n_ev = _n_events_from_row(row)
        return row, basis, _low_sample(basis, n_ev)

    return None, basis, False


def _clearance_record(
    ctx: AppCtx,
    corridor_id: int,
    date: str | None = None,
    shift: int | None = None,
) -> dict[str, Any] | None:
    """One corridor clearance row with basis tag."""
    clr = ctx.clearance_corridor
    if clr is None or clr.empty:
        return None
    scoped, basis = _filter_shift_frame(clr, date, shift)
    rollup = _rollup_sentinel_frame(clr)
    row, basis, low_sample = _corridor_row(scoped, rollup, corridor_id, basis=basis)
    if row is None:
        return None
    n_ev = _n_events_from_row(row)
    rec: dict[str, Any] = {
        "exp_clearance_min": round(float(row["exp_clearance_min"]), 1),
        "basis": basis,
        "low_sample": low_sample,
    }
    if n_ev is not None:
        rec["n_events"] = n_ev
    if basis == "SHIFT":
        if date is not None:
            rec["date"] = date
        if shift is not None:
            rec["shift_id"] = int(shift)
    return rec


def _severity_item(
    row,
    *,
    corridor_id: int,
    names: dict,
    basis: Basis,
    low_sample: bool = False,
    date: str | None = None,
    shift: int | None = None,
) -> dict[str, Any]:
    n_ev = _n_events_from_row(row)
    item: dict[str, Any] = {
        "corridor_id": corridor_id,
        "corridor_name": _corridor_name(names, corridor_id),
        "severity_index": round(float(row["severity_index"]), 4),
        "basis": basis,
        "low_sample": low_sample,
    }
    if n_ev is not None:
        item["n_events"] = n_ev
    if basis == "SHIFT":
        if date is not None:
            item["date"] = date
        if shift is not None:
            item["shift_id"] = int(shift)
    share = row.get("share_elevated") if hasattr(row, "get") else getattr(row, "share_elevated", None)
    if share is not None and not (isinstance(share, float) and share != share):
        item["share_elevated"] = round(float(share), 4)
    return item


def severity_top(
    ctx: AppCtx,
    date: str,
    shift: int,
    names: dict,
    k: int = 3,
) -> list[dict[str, Any]]:
    """Top-k corridors by severity_index; per-row basis SHIFT vs CORPUS_ROLLUP."""
    sev = ctx.severity_corridor
    if sev is None or sev.empty or "severity_index" not in sev.columns:
        return []
    scoped, frame_basis = _filter_shift_frame(sev, date, shift)
    rollup = _rollup_sentinel_frame(sev)
    if scoped is None or scoped.empty:
        return []
    ranked = scoped.sort_values("severity_index", ascending=False).head(int(k))
    out: list[dict[str, Any]] = []
    for _, row in ranked.iterrows():
        cid = int(row["corridor_id"])
        picked, basis, low_sample = _corridor_row(scoped, rollup, cid, basis=frame_basis)
        if picked is None:
            continue
        out.append(_severity_item(
            picked,
            corridor_id=cid,
            names=names,
            basis=basis,
            low_sample=low_sample,
            date=date,
            shift=shift,
        ))
    return out


def clearance_for_corridor(ctx: AppCtx, corridor_id: int) -> float | None:
    """Canonical parquet reader for expected clearance minutes (one corridor)."""
    rec = _clearance_record(ctx, corridor_id)
    return rec["exp_clearance_min"] if rec else None


def clearance_hints(
    ctx: AppCtx,
    corridor_ids: list[int],
    names: dict,
    date: str | None = None,
    shift: int | None = None,
) -> list[dict[str, Any]]:
    """Expected clearance minutes — reuses clearance_for_corridor / _clearance_record."""
    if not corridor_ids:
        return []
    out: list[dict[str, Any]] = []
    for cid in corridor_ids:
        rec = _clearance_record(ctx, int(cid), date, shift)
        if rec is None:
            continue
        out.append({
            "corridor_id": int(cid),
            "corridor_name": _corridor_name(names, int(cid)),
            "exp_clearance_min": rec["exp_clearance_min"],
            "basis": rec["basis"],
            "low_sample": rec.get("low_sample", False),
            **({k: rec[k] for k in ("date", "shift_id", "n_events") if k in rec}),
        })
    order = {int(c): i for i, c in enumerate(corridor_ids)}
    out.sort(key=lambda x: order.get(x["corridor_id"], 999))
    return out


def hawkes_flags(
    ctx: AppCtx,
    date: str,
    shift: int,
    names: dict,
) -> list[dict[str, Any]]:
    """Cascade risk flags — canonical hawkes_svc, Layer B field names."""
    raw = hawkes_svc.enriched_flags(ctx, date, shift, names)
    return [
        {
            "corridor_id": int(item["corridor_id"]),
            "corridor_name": item.get("corridor_name") or _corridor_name(names, int(item["corridor_id"])),
            "cascade_score": float(item["cascade_risk"]),
        }
        for item in raw
    ]


def model_card_summary(ctx: AppCtx) -> dict[str, Any] | None:
    """Compact model-quality card from metrics.json."""
    m = ctx.metrics or {}
    if not m:
        return None
    wf = m.get("walk_forward") or {}
    sev = m.get("severity") or {}
    clr_cv = (m.get("clearance") or {}).get("cv") or {}
    card = {
        "picp_0_90": m.get("picp_0.90"),
        "precision_at_k": wf.get("precision_at_k"),
        "pai": wf.get("pai"),
        "poisson_dev": wf.get("poisson_dev"),
        "severity_f1": sev.get("f1_macro"),
        "clearance_mae_min": clr_cv.get("mae_min"),
    }
    if all(v is None for v in card.values()):
        return None
    return card


def diversion_ready(ctx: AppCtx, forecast_top_ids: list[int]) -> list[int]:
    """Corridor ids in forecast_top that have precomputed diversion plans."""
    divs = ctx.diversions or {}
    div_keys = {str(k) for k in divs}
    return [int(cid) for cid in forecast_top_ids if str(cid) in div_keys]
