"""Copilot context assembly — Layer A/B + RAG retrieval (mirrors voice stack)."""
from __future__ import annotations

from typing import Any

from backend.data.artifacts import AppCtx
from backend.services import rag_svc, voice_context_svc
from backend.util import resolve_date, shift_to_internal


def _fmt_kpis(kpis: dict | None) -> str:
    if not kpis:
        return "Live KPIs: not available (open command center for replay snapshot)."
    parts = []
    if kpis.get("coverage_pct") is not None:
        parts.append(f"coverage {kpis['coverage_pct']}%")
    if kpis.get("exp_resp_min") is not None:
        parts.append(f"expected response {kpis['exp_resp_min']} min")
    if kpis.get("units") is not None:
        parts.append(f"{kpis['units']} units staged")
    if kpis.get("open_incidents") is not None:
        parts.append(f"{kpis['open_incidents']} open incidents")
    return "Live KPIs at replay clock: " + (", ".join(parts) if parts else "none")


def format_ui_snapshot(ui: dict[str, Any] | None) -> str:
    """Layer A — compact UI + replay state from the client."""
    if not ui:
        return ""
    lines = [
        f"Page: {ui.get('pathname', '/')}",
        f"Date/shift: {ui.get('date')} · shift {ui.get('shift')}",
        _fmt_kpis(ui.get("live_kpis")),
    ]
    if ui.get("replay_clock_t"):
        lines.append(f"Replay clock: {ui['replay_clock_t']} (playing={ui.get('playing')}, speed={ui.get('speed')}x)")
    if ui.get("active_incident_ids"):
        lines.append(f"Active incident ids on screen: {', '.join(ui['active_incident_ids'][:5])}")
    if ui.get("selected_corridor") is not None:
        lines.append(f"Selected corridor: {ui['selected_corridor']}")
    if ui.get("drawer"):
        lines.append(f"Drawer open: {ui['drawer']} ({'open' if ui.get('drawer_open') else 'closed'})")
    return "\n".join(lines)


def format_ops_snapshot(ops: dict[str, Any]) -> str:
    """Layer B — forward-looking forecast + actions + unacked incidents."""
    lines = [f"Ops snapshot as_of {ops.get('as_of', 'now')}:"]
    for item in ops.get("forecast_top") or []:
        lines.append(
            f"  - Forecast hotspot: {item.get('corridor_name')} "
            f"(~{item.get('predicted')} predicted events)"
        )
    for act in ops.get("top_actions") or []:
        lines.append(
            f"  - Action #{act.get('rank')}: {act.get('title')} "
            f"({act.get('units', 0)} units, conf {act.get('confidence', 0):.0%})"
        )
    for inc in ops.get("unacked_incidents") or []:
        lines.append(
            f"  - Open alert: {inc.get('corridor_name')} tier {inc.get('tier')} id {inc.get('id')}"
        )
    if len(lines) == 1:
        lines.append("  (no forward-looking items for this shift)")
    return "\n".join(lines)


def format_rag_hits(rag: dict[str, Any]) -> tuple[str, list[dict]]:
    """Layer C — SOP keyword retrieval with citations."""
    citations = rag.get("citations") or []
    sources = [
        {
            "kind": "sop",
            "doc_id": c.get("doc_id"),
            "title": c.get("title"),
            "section": c.get("section"),
            "snippet": (c.get("snippet") or "")[:200],
        }
        for c in citations
    ]
    if not citations:
        return "SOP retrieval: no matching protocol excerpts.", sources
    lines = ["SOP retrieval (cite when relevant):"]
    for c in citations[:3]:
        lines.append(f"  - {c.get('title')} · {c.get('section')}: {(c.get('snippet') or '')[:220]}")
    return "\n".join(lines), sources


def build_retrieval(
    ctx: AppCtx,
    query: str,
    date: str | None,
    shift_api: int | None,
    ui_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble full copilot context bundle for the LLM / template paths."""
    d = resolve_date(ctx, date)
    s_int = shift_to_internal(shift_api) if shift_api else 0

    ops = voice_context_svc.build_context(ctx, d, s_int)
    rag = rag_svc.query(query or "shift deployment protocol", k=3)
    rag_text, rag_sources = format_rag_hits(rag)

    return {
        "date": d,
        "shift_internal": s_int,
        "ui_text": format_ui_snapshot(ui_snapshot),
        "ops_text": format_ops_snapshot(ops),
        "ops": ops,
        "rag_text": rag_text,
        "rag_sources": rag_sources,
        "rag_confidence": float(rag.get("confidence") or 0.0),
    }