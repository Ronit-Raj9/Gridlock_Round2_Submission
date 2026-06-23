"""Single ops→speech renderer — live KPIs vs historical ML signals."""
from __future__ import annotations

from typing import Any, Literal

Mode = Literal["live", "corridor", "forecast"]

_BASIS_SHIFT = "SHIFT"
_BASIS_CORPUS = "CORPUS_ROLLUP"


def _ui_val(ui: Any, key: str, default: Any = None) -> Any:
    if ui is None:
        return default
    if isinstance(ui, dict):
        return ui.get(key, default)
    return getattr(ui, key, default)


def _shift_tag(item: dict[str, Any]) -> str:
    sid = item.get("shift_id")
    dt = item.get("date")
    if sid is not None and dt is not None:
        return f"S{int(sid)}, {dt}"
    if sid is not None:
        return f"S{int(sid)}"
    if dt is not None:
        return str(dt)
    return "this shift"


def _shift_provenance(basis: str | None, item: dict[str, Any] | None = None) -> str:
    """Shared ML provenance tag for severity/clearance lines."""
    if basis == _BASIS_SHIFT:
        tag = _shift_tag(item or {})
        if item and item.get("low_sample"):
            n_ev = item.get("n_events")
            n_s = str(int(n_ev)) if n_ev is not None else "?"
            return (
                f"modeled for this shift ({tag}; limited sample of {n_s}), "
                "model estimate not live"
            )
        return f"modeled for this shift ({tag}), model estimate not live"
    return "historical corpus rollup, model estimate not live"


def _severity_provenance(basis: str | None, item: dict[str, Any] | None = None) -> str:
    return _shift_provenance(basis, item)


def _clearance_provenance(basis: str | None, item: dict[str, Any] | None = None) -> str:
    return _shift_provenance(basis, item)


def format_severity_historical(item: dict[str, Any]) -> str:
    """Severity line — always historical, never current."""
    name = item.get("corridor_name") or f"Corridor {item.get('corridor_id')}"
    idx = item.get("severity_index")
    idx_s = f"{float(idx):.2f}" if idx is not None else "n/a"
    prov = _severity_provenance(item.get("basis"), item)
    line = f"Severity ({prov}): {name} index {idx_s}"
    share = item.get("share_elevated")
    if share is not None:
        line += f", elevated share {float(share):.0%}"
    return line


def format_clearance_historical(item: dict[str, Any]) -> str:
    """Clearance line — always historical, never live."""
    name = item.get("corridor_name") or f"Corridor {item.get('corridor_id')}"
    mins = item.get("exp_clearance_min")
    mins_s = f"{float(mins):.1f}" if mins is not None else "n/a"
    prov = _clearance_provenance(item.get("basis"), item)
    return f"Clearance ({prov}): {name} ~{mins_s} min"


def format_forecast_shift(item: dict[str, Any]) -> str:
    """Shift-level demand forecast — not a live replay reading."""
    name = item.get("corridor_name") or f"Corridor {item.get('corridor_id')}"
    pred = item.get("predicted")
    pred_s = f"{float(pred):.0f}" if pred is not None else "n/a"
    return f"Shift forecast hotspot: {name} (~{pred_s} predicted events)"


def format_hawkes_heuristic(item: dict[str, Any]) -> str:
    """Hawkes cascade — heuristic shift-level qualifier required."""
    name = item.get("corridor_name") or f"Corridor {item.get('corridor_id')}"
    score = item.get("cascade_score")
    score_s = f"{float(score):.2f}" if score is not None else "n/a"
    return (
        f"Hawkes cascade (heuristic, shift-level, not live): {name} "
        f"score {score_s}"
    )


def _live_kpi_lines(ui: Any) -> list[str]:
    kpis = _ui_val(ui, "live_kpis")
    if not kpis:
        ids = _ui_val(ui, "active_incident_ids") or []
        if ids:
            return [f"{len(ids)} active incidents on screen."]
        return []

    def _kget(key: str, default: Any = None) -> Any:
        if isinstance(kpis, dict):
            return kpis.get(key, default)
        return getattr(kpis, key, default)

    parts: list[str] = []
    cov = _kget("coverage_pct")
    resp = _kget("exp_resp_min")
    units = _kget("units")
    if cov is not None:
        parts.append(f"coverage {cov}%")
    if resp is not None:
        parts.append(f"expected response {resp} min")
    if units is not None:
        parts.append(f"{units} units staged")
    lines: list[str] = []
    if parts:
        lines.append("Live KPIs: " + ", ".join(parts) + ".")
    open_inc = _kget("open_incidents")
    if open_inc is not None:
        lines.append(f"{open_inc} open incidents on screen.")
    ids = _ui_val(ui, "active_incident_ids") or []
    if ids:
        lines.append(f"Top active incident id {ids[0]}.")
    return lines


def _replay_prefix(ui: Any, ops: dict[str, Any]) -> str | None:
    clock = _ui_val(ui, "replay_clock_t") or ops.get("t")
    if not clock:
        return None
    playing = _ui_val(ui, "playing")
    speed = _ui_val(ui, "speed")
    suffix = ""
    if playing is not None or speed is not None:
        suffix = f" (playing={playing}, speed={speed}x)"
    return f"Replay clock: {clock}{suffix}"


def _corridor_id(ui: Any, ops: dict[str, Any]) -> int | None:
    cid = ops.get("corridor_id")
    if cid is not None:
        return int(cid)
    sel = _ui_val(ui, "selected_corridor")
    return int(sel) if sel is not None else None


def _filter_corridor(items: list[dict[str, Any]], corridor_id: int | None) -> list[dict[str, Any]]:
    if corridor_id is None:
        return items
    return [it for it in items if int(it.get("corridor_id", -1)) == corridor_id]


def _model_card_line(card: dict[str, Any]) -> str | None:
    parts: list[str] = []
    if card.get("picp_0_90") is not None:
        parts.append(f"PICP@90={card['picp_0_90']:.3f}")
    if card.get("precision_at_k") is not None:
        parts.append(f"P@K={card['precision_at_k']:.3f}")
    if card.get("pai") is not None:
        parts.append(f"PAI={card['pai']:.2f}")
    if card.get("poisson_dev") is not None:
        parts.append(f"PoissonDev={card['poisson_dev']:.3f}")
    if card.get("severity_f1") is not None:
        parts.append(f"SeverityF1={card['severity_f1']:.3f}")
    if card.get("clearance_mae_min") is not None:
        parts.append(f"ClearanceMAE={card['clearance_mae_min']:.1f}min")
    if not parts:
        return None
    return "Model card: " + ", ".join(parts)


def _model_confidence_line(card: dict[str, Any]) -> str | None:
    """One concise model-metadata line for live reads."""
    picp = card.get("picp_0_90")
    pk = card.get("precision_at_k")
    if picp is not None:
        return f"Model metadata: forecast calibration PICP@90={float(picp):.3f}."
    if pk is not None:
        return f"Model metadata: forecast precision@K={float(pk):.3f}."
    return _model_card_line(card)


def _format_unacked_incident(inc: dict[str, Any]) -> str:
    name = inc.get("corridor_name") or f"Corridor {inc.get('corridor_id')}"
    tier = inc.get("tier") or "watch"
    iid = inc.get("id") or "unknown"
    return f"Top unacked incident: {name}, tier {tier}, id {iid}."


def render_ops_lines(
    ops: dict[str, Any],
    ui: Any,
    mode: Mode,
) -> list[str]:
    """THE single ops→speech renderer.

    mode="live"     — replay-clock prefix + live KPIs/incidents; ML lines tagged.
    mode="corridor" — single-corridor ML signals (severity/clearance/hawkes/forecast).
    mode="forecast" — full Layer B snapshot for copilot / LLM grounding.
    """
    ops = ops or {}
    lines: list[str] = []

    if mode == "forecast":
        lines.append(f"Ops snapshot as_of {ops.get('as_of', 'now')}:")
        if ops.get("data_as_of"):
            lines.append(f"  ML artifacts data_as_of: {ops['data_as_of']}")
        if ops.get("t"):
            lines.append(f"  Replay clock t: {ops['t']}")
        bullet = "  - "
    elif mode == "live":
        prefix = _replay_prefix(ui, ops)
        if prefix:
            lines.append(prefix + ".")
        lines.extend(_live_kpi_lines(ui))
        bullet = ""
    else:
        bullet = "  - "

    corridor_id = _corridor_id(ui, ops) if mode == "corridor" else None

    forecast_items = _filter_corridor(ops.get("forecast_top") or [], corridor_id)
    if mode == "live":
        forecast_items = forecast_items[:1]
    for item in forecast_items:
        text = format_forecast_shift(item)
        if mode == "live":
            lines.append(text + ".")
        elif mode == "forecast":
            lines.append(bullet + text)
        else:
            lines.append(bullet + text)

    if mode == "live":
        unacked = ops.get("unacked_incidents") or []
        if unacked:
            lines.append(_format_unacked_incident(unacked[0]))
        card = ops.get("model_card")
        if card:
            mc = _model_confidence_line(card)
            if mc:
                lines.append(mc)
        return lines

    severity_items = _filter_corridor(ops.get("severity_top") or [], corridor_id)
    for item in severity_items:
        text = format_severity_historical(item)
        if mode == "forecast":
            lines.append(bullet + text)
        else:
            lines.append(bullet + text)

    clearance_items = _filter_corridor(ops.get("clearance_hints") or [], corridor_id)
    for item in clearance_items:
        text = format_clearance_historical(item)
        if mode == "forecast":
            lines.append(bullet + text)
        else:
            lines.append(bullet + text)

    hawkes_items = _filter_corridor(ops.get("hawkes_flags") or [], corridor_id)
    for item in hawkes_items:
        text = format_hawkes_heuristic(item)
        if mode == "forecast":
            lines.append(bullet + text)
        else:
            lines.append(bullet + text)

    if mode == "forecast":
        card = ops.get("model_card")
        if card:
            mc = _model_card_line(card)
            if mc:
                lines.append(bullet + mc)
        if ops.get("diversion_ready"):
            lines.append(f"  - Diversion-ready corridors: {ops['diversion_ready']}")
        for act in ops.get("top_actions") or []:
            lines.append(
                f"  - Action #{act.get('rank')}: {act.get('title')} "
                f"({act.get('units', 0)} units, conf {act.get('confidence', 0):.0%})"
            )
        for inc in ops.get("unacked_incidents") or []:
            lines.append(
                f"  - Open alert: {inc.get('corridor_name')} "
                f"tier {inc.get('tier')} id {inc.get('id')}"
            )
        if len(lines) == 1:
            lines.append("  (no forward-looking items for this shift)")

    return lines
