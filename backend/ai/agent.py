"""Praharī assistant — template-first, optional LLM.

Template mode (default, offline): a deterministic mini-agent that (1) parses the
user's last message for intent (forecast / optimize / divert / briefing), (2)
runs the SAME services the REST routers use as "tools", (3) answers in plain text
using ONLY numbers from those tool outputs, and (4) returns ``sources`` so the UI
shows provenance and ``grounding`` can verify. No model/OR math here.

LLM mode (``settings.enable_llm``): calls providers via the ``litellm`` Python SDK.
On any failure it falls back to the template answer.
"""
from __future__ import annotations

import re
from typing import Any

from backend.ai import grounding, llm as llm_client
from backend.ai.prompts import SYSTEM_PERSONA, TEMPLATE_FOOTER
from backend.data.artifacts import AppCtx
from backend.settings import settings
from backend.util import available_dates, resolve_date, shift_to_api, shift_to_internal
from backend.voice.slots import phrase_in as _phrase_in
from backend.voice.slots import word_in as _word_in


# --------------------------------------------------------------------------- #
# Intent detection (keyword router — deterministic, no LLM)
# --------------------------------------------------------------------------- #
def _last_user(messages: list[dict]) -> str:
    for m in reversed(messages or []):
        if (m.get("role") or "user") == "user":
            return str(m.get("content") or "")
    return str((messages or [{}])[-1].get("content", "")) if messages else ""


_FORECAST_WORDS = (
    "forecast", "predict", "risk", "hotspot", "busiest", "demand",
    "congestion", "traffic",
)
_LIVE_READ_WORDS = ("situation", "status")
_LIVE_READ_PHRASES = (
    "right now", "what's happening", "whats happening", "what is happening",
    "what's going on", "whats going on",
)
_FORECAST_EXPLICIT = _FORECAST_WORDS + ("severity", "clearance")
_COMPARE_PHRASES = (
    "what changed", "what's different", "whats different", "what is different",
)
_HORIZON_PHRASES = (("next shift", "next_shift"), ("this evening", "next_shift"))


def has_strong_tool_signal(text: str) -> bool:
    """True when utterance matches a concrete ops tool keyword (not weak default)."""
    t = (text or "").lower().strip()
    if len(t) < 24 and any(
        _word_in(t, w) for w in ("hi", "hello", "hey", "namaste", "help")
    ):
        return True
    if _phrase_in(t, "who are you"):
        return True
    if any(_word_in(t, w) for w in ("divert", "detour", "barricade", "closure", "reroute")):
        return True
    if _word_in(t, "close") and not _word_in(t, "corridor"):
        return True
    if any(_word_in(t, w) for w in ("brief", "briefing", "orders", "summary")):
        return True
    if any(
        _word_in(t, w)
        for w in ("optimize", "optimise", "place", "placement", "deploy", "stage", "allocate", "where")
    ):
        return True
    if any(_word_in(t, w) for w in _FORECAST_WORDS):
        return True
    if _phrase_in(t, "how many") or _phrase_in(t, "how bad"):
        return True
    if any(_phrase_in(t, p) for p in _COMPARE_PHRASES):
        return True
    if any(_phrase_in(t, p) for p, _ in _HORIZON_PHRASES):
        return True
    return False


def detect_intent(text: str) -> str:
    """Canonical QUERY sub-type router (whole-word matching)."""
    t = (text or "").lower().strip()
    if len(t) < 24 and any(
        _word_in(t, w) for w in ("hi", "hello", "hey", "namaste", "help")
    ):
        return "general"
    if _phrase_in(t, "who are you"):
        return "general"
    if any(_word_in(t, w) for w in ("divert", "detour", "barricade", "closure", "reroute")):
        return "divert"
    if _word_in(t, "close") and not _word_in(t, "corridor"):
        return "divert"
    if any(_word_in(t, w) for w in ("brief", "briefing", "orders", "summary")):
        return "briefing"
    if any(
        _word_in(t, w)
        for w in ("optimize", "optimise", "place", "placement", "deploy", "stage", "allocate", "where")
    ):
        return "optimize"
    if any(_word_in(t, w) for w in _FORECAST_WORDS):
        return "forecast"
    if _phrase_in(t, "how many") or _phrase_in(t, "how bad"):
        return "forecast"
    return "forecast"


_SCOPE_REFUSAL = (
    "I can help with traffic forecasts, corridors, incidents, deployments — "
    "what would you like?"
)


def parse_query_slots(text: str) -> dict[str, Any]:
    """Voice NLU slot hints for QUERY/READ routing (consumed by intent + F2)."""
    t = (text or "").lower().strip()
    slots: dict[str, Any] = {}

    for phrase, horizon in _HORIZON_PHRASES:
        if _phrase_in(t, phrase):
            slots["horizon"] = horizon
            break

    if any(_phrase_in(t, p) for p in _COMPARE_PHRASES):
        slots["compare"] = True

    explicit_forecast = any(_word_in(t, w) for w in _FORECAST_EXPLICIT) or _phrase_in(t, "how bad")
    live_read = any(_word_in(t, w) for w in _LIVE_READ_WORDS) or any(
        _phrase_in(t, p) for p in _LIVE_READ_PHRASES
    )
    if explicit_forecast:
        slots["read_kind"] = "forecast"
    elif live_read:
        slots["read_kind"] = "live"

    return slots


def _first_int(text: str) -> int | None:
    m = re.search(r"\b(\d{1,2})\b", text or "")
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------- #
# Tool calls (reuse services) + grounded text assembly
# --------------------------------------------------------------------------- #
def _ctx_date_shift(ctx: AppCtx, date: str | None, shift_api: int | None):
    d = resolve_date(ctx, date)
    s_int = shift_to_internal(shift_api) if shift_api else 0
    return d, s_int


def _next_shift_date_internal(ctx: AppCtx, date: str, s_int: int) -> tuple[str, int]:
    """Adjacent shift; rolls date forward when current shift is last of the day."""
    if s_int < 2:
        return date, s_int + 1
    dates = sorted(set(available_dates(ctx)))
    try:
        idx = dates.index(date)
        if idx + 1 < len(dates):
            return dates[idx + 1], 0
    except ValueError:
        pass
    if dates:
        return dates[0], 0
    return date, 0


def _next_shift_answer(ctx: AppCtx, date: str, s_int: int) -> tuple[str, list[str], list[dict]]:
    nd, ns = _next_shift_date_internal(ctx, date, s_int)
    body, runs, sources = _forecast_answer(ctx, nd, ns)
    from src.config import SHIFT_LABELS

    api_next = shift_to_api(ns)
    label = SHIFT_LABELS.get(ns, f"S{api_next}")
    lines = body.split("\n")
    if lines:
        lines[0] = (
            f"Next shift (S{api_next} · {label}) forecast for {nd}: "
            + lines[0].split(":", 1)[-1].strip()
        )
    for src in sources:
        if src.get("kind") == "forecast":
            src["horizon"] = "next_shift"
            src["shift_label"] = label
            src["date"] = nd
    return "\n".join(lines), runs, sources


def _spoken_clock(iso_t: str | None) -> str:
    if not iso_t:
        return "unknown time"
    compact = iso_t.replace("T", " ")[:16]
    if len(compact) >= 16 and compact[11:13].isdigit():
        hour = int(compact[11:13])
        minute = compact[14:16] if len(compact) >= 16 else "00"
        suffix = "AM" if hour < 12 else "PM"
        hour12 = hour % 12 or 12
        return f"{hour12}:{minute} {suffix}"
    return compact


def _kpi_delta(
    label: str,
    prev_val: float | int | None,
    curr_val: float | int | None,
    *,
    suffix: str = "",
    decimals: int = 1,
) -> str | None:
    if prev_val is None or curr_val is None:
        return None
    prev_f, curr_f = float(prev_val), float(curr_val)
    diff = round(curr_f - prev_f, decimals)
    if not diff:
        return f"{label} unchanged"
    direction = "up" if diff > 0 else "down"
    mag = abs(diff)
    if decimals == 0:
        mag_s = f"{int(mag)}"
    else:
        mag_s = f"{mag:.{decimals}f}".rstrip("0").rstrip(".")
    unit = f" {suffix}".strip()
    return f"{label} {direction} {mag_s}{unit}"


def _what_changed_answer(
    ctx: AppCtx,
    messages: list[dict],
    date: str,
    s_int: int,
    ui_snapshot: dict | None = None,
    ui_baseline_prev: dict | None = None,
) -> tuple[str, list[str], list[dict]]:
    """Delta vs prior per-turn ui baseline recorded in session memory."""
    from src.config import SHIFT_LABELS

    _ = ctx, messages  # signature parity with other answer helpers
    ui = ui_snapshot or {}
    prev = ui_baseline_prev
    live = ui.get("live_kpis") or {}
    sources: list[dict] = []

    if not prev:
        body = (
            "I don't have an earlier snapshot from this session to compare against."
        )
        return body, ["compare"], [{"kind": "ui_baseline_missing"}]

    prev_kpis = prev.get("live_kpis") or {}
    sources.append({"kind": "ui_baseline_prev", **prev})
    sources.append({
        "kind": "ui_snapshot",
        "replay_clock_t": ui.get("replay_clock_t"),
        "live_kpis": live,
    })

    deltas: list[str] = []

    cov_line = _kpi_delta(
        "coverage", prev_kpis.get("coverage_pct"), live.get("coverage_pct"),
        suffix="points", decimals=1,
    )
    if cov_line:
        deltas.append(cov_line)

    resp_line = _kpi_delta(
        "expected response", prev_kpis.get("exp_resp_min"), live.get("exp_resp_min"),
        suffix="minutes", decimals=1,
    )
    if resp_line:
        deltas.append(resp_line)

    units_line = _kpi_delta(
        "staged units", prev_kpis.get("units"), live.get("units"),
        suffix="units", decimals=0,
    )
    if units_line:
        deltas.append(units_line)

    inc_line = _kpi_delta(
        "open incidents", prev_kpis.get("open_incidents"), live.get("open_incidents"),
        suffix="", decimals=0,
    )
    if inc_line:
        deltas.append(inc_line)

    prev_clock = prev.get("replay_clock_t")
    curr_clock = ui.get("replay_clock_t")
    if prev_clock and curr_clock and prev_clock != curr_clock:
        deltas.append(
            f"replay clock moved from {_spoken_clock(prev_clock)} "
            f"to {_spoken_clock(curr_clock)}"
        )

    prev_top = prev.get("top_forecast_corridor")
    curr_top = ui.get("top_forecast_corridor")
    if prev_top and curr_top and prev_top != curr_top:
        deltas.append(f"top hotspot is now {curr_top}")

    prev_ids = set(prev.get("active_incident_ids") or [])
    curr_ids = set(ui.get("active_incident_ids") or [])
    new_ids = curr_ids - prev_ids
    if new_ids:
        if len(new_ids) == 1:
            deltas.append(f"new active incident {next(iter(new_ids))} on screen")
        else:
            deltas.append(f"{len(new_ids)} new active incidents on screen")

    if not deltas:
        label = SHIFT_LABELS.get(s_int, f"shift {s_int}")
        body = (
            f"Since the last check for {date} · {label}: "
            "no major changes on the live replay view."
        )
        return body, ["compare"], sources

    label = SHIFT_LABELS.get(s_int, f"shift {s_int}")
    body = f"What changed for {date} · {label}: " + "; ".join(deltas) + "."
    return body, ["compare"], sources


def _scope_refusal_result() -> dict:
    return {
        "text": _SCOPE_REFUSAL,
        "tool_runs": [],
        "sources": [{"kind": "scope_refusal"}],
        "mode": "template",
        "grounded": True,
    }


def _forecast_answer(ctx: AppCtx, date: str, s_int: int) -> tuple[str, list[str], list[dict]]:
    from backend.services.optimize_svc import demand_for
    from src.config import SHIFT_LABELS
    names = (ctx.pc_ctx or {}).get("names", {})
    vec = demand_for(ctx, date, s_int, robust=True)
    ranked = sorted(((int(i), float(vec[i])) for i in range(len(vec))),
                    key=lambda t: t[1], reverse=True)[:5]
    total = float(vec.sum())
    label = SHIFT_LABELS.get(s_int, f"shift {s_int}")
    lines = [f"Forecast for {date} · {label}: ~{round(total, 0):.0f} predicted "
             f"Unplanned Micro-Events across {len(vec)} corridors. Top hotspots:"]
    sources = [{"kind": "forecast", "date": date, "shift_label": label, "total": round(total, 0)}]
    for cid, r in ranked:
        nm = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        lines.append(f"  - {nm}: ~{round(r, 0):.0f} predicted")
        sources.append({"kind": "forecast_corridor", "corridor": cid,
                        "corridor_name": nm, "predicted": round(r, 0)})
    return "\n".join(lines), ["forecast"], sources


def _optimize_answer(ctx: AppCtx, date: str, s_int: int) -> tuple[str, list[str], list[dict]]:
    from backend.services import optimize_svc
    p = int(ctx.cfg.p_units)
    tau = float((ctx.pc_ctx or {}).get("tau_min", 12.0))
    sol = optimize_svc.solve(ctx, date, s_int, p, tau, robust=True)
    names = (ctx.pc_ctx or {}).get("names", {})
    placed = sol.get("placement", {})
    cov = sol.get("coverage_pct")
    er = sol.get("exp_resp_min")
    lines = [f"Recommended pre-positioning for {date} (p={p} units, tau={round(tau,0):.0f} min): "
             f"coverage {round(cov,1) if cov is not None else 'n/a'}%, fleet expected response "
             f"{round(er,1) if er is not None else 'n/a'} min. Stage:"]
    sources = [{"kind": "optimize", "date": date, "p": p, "tau": round(tau, 0),
                "coverage_pct": round(cov, 1) if cov is not None else None,
                "exp_resp_min": round(er, 1) if er is not None else None}]
    for cid_s, u in sorted(placed.items(), key=lambda kv: -int(kv[1])):
        cid = int(cid_s)
        nm = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        lines.append(f"  - {nm}: {int(u)} unit(s)")
        sources.append({"kind": "placement", "corridor": cid, "corridor_name": nm, "units": int(u)})
    lines.append("(Proposal — requires human approval to publish.)")
    return "\n".join(lines), ["optimize"], sources


def _divert_answer(ctx: AppCtx, text: str) -> tuple[str, list[str], list[dict]]:
    from backend.services import divert_svc
    closed = _first_int(text)
    if closed is None:
        return ("Tell me which corridor is closed (e.g. 'divert corridor 10') and I'll "
                "return the detour, barricade bill, and signal-preempt list."), [], []
    plan = divert_svc.divert(ctx, int(closed))
    names = (ctx.pc_ctx or {}).get("names", {})
    nm = names.get(int(closed)) or names.get(str(closed)) or f"Corridor {closed}"
    primary = plan.get("primary", [])
    dev = (plan.get("barricade") or {}).get("devices", {})
    lines = [f"Closure plan for {nm} (corridor {closed}):",
             f"  - Primary detour: {primary}",
             f"  - Alternate: {plan.get('alt', [])}",
             f"  - Signal-preempt corridors: {plan.get('preempt', [])}",
             f"  - Barricade (IRC SP:55): {dev.get('type_III', 0)} type-III, "
             f"{dev.get('cones', 0)} cones, {dev.get('flagmen', 0)} flagmen."]
    sources = [{"kind": "divert", "corridor": int(closed), "corridor_name": nm,
                "primary": primary, "alt": plan.get("alt", []),
                "preempt": plan.get("preempt", []), "devices": dev}]
    return "\n".join(lines), ["divert"], sources


def _render_corridor_ops(ops: dict[str, Any], corridor_id: int, nm: str) -> tuple[list[str], list[dict]]:
    """Delegate Layer B ops lines to ops_narrative when available."""
    ui = {"corridor_id": corridor_id, "corridor_name": nm}
    try:
        from backend.services.ops_narrative import render_ops_lines  # type: ignore[import-not-found]
        rendered = render_ops_lines(ops, ui, mode="corridor")
        if isinstance(rendered, str):
            return [ln for ln in rendered.splitlines() if ln.strip()], []
        if isinstance(rendered, (list, tuple)):
            lines = [str(x) for x in rendered if str(x).strip()]
            return lines, []
    except ImportError:
        pass

    lines: list[str] = []
    sources: list[dict] = []
    for item in ops.get("severity_top") or []:
        if int(item.get("corridor_id", -1)) == corridor_id:
            si = item.get("severity_index")
            lines.append(
                f"  - Historical severity index: "
                f"{round(float(si), 2) if si is not None else 'n/a'}"
            )
            sources.append({"kind": "severity", **item})
            break
    for item in ops.get("clearance_hints") or []:
        if int(item.get("corridor_id", -1)) == corridor_id:
            ec = item.get("exp_clearance_min")
            lines.append(
                f"  - Typical clearance (historical model): "
                f"{round(float(ec), 1) if ec is not None else 'n/a'} min"
            )
            sources.append({"kind": "clearance", **item})
            break
    for item in ops.get("hawkes_flags") or []:
        if int(item.get("corridor_id", -1)) == corridor_id:
            cs = item.get("cascade_score")
            lines.append(
                f"  - Cascade score: {round(float(cs), 2) if cs is not None else 'n/a'}"
            )
            sources.append({"kind": "hawkes", **item})
            break
    return lines, sources


def corridor_answer(
    ctx: AppCtx,
    date: str,
    s_int: int,
    corridor_id: int,
    ops: dict[str, Any] | None = None,
) -> tuple[str, list[str], list[dict]]:
    """Grounded single-corridor forecast brief — explicit forecast/risk/severity/clearance only."""
    from backend.services.optimize_svc import demand_for
    from src.config import SHIFT_LABELS

    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    nm = names.get(corridor_id) or names.get(str(corridor_id)) or f"Corridor {corridor_id}"
    vec = demand_for(ctx, date, s_int, robust=True)
    predicted = float(vec[corridor_id]) if 0 <= corridor_id < len(vec) else 0.0
    label = SHIFT_LABELS.get(s_int, f"shift {s_int}")

    lines = [
        f"{nm} (corridor {corridor_id}) for {date} · {label}:",
        f"  - Predicted demand: ~{round(predicted, 0):.0f} micro-events",
    ]
    sources: list[dict] = [{
        "kind": "forecast_corridor",
        "corridor": corridor_id,
        "corridor_name": nm,
        "predicted": round(predicted, 0),
    }]

    ops_lines, ops_sources = _render_corridor_ops(ops or {}, corridor_id, nm)
    lines.extend(ops_lines)
    sources.extend(ops_sources)

    return "\n".join(lines), ["forecast", "corridor"], sources


def _briefing_answer(ctx: AppCtx, date: str, s_int: int) -> tuple[str, list[str], list[dict]]:
    from backend.services import briefing_svc
    b = briefing_svc.briefing(ctx, date, s_int, use_llm=False)
    # the briefing text is grounded-by-construction (make_briefing already verifies
    # EVERY number against the alloc JSON). Surface its order numbers as sources and
    # trust its own grounded flag rather than a weaker chat-level re-derivation.
    sources: list[dict] = [{"kind": "briefing", "date": date,
                            "grounded": bool(b.get("grounded", True))}]
    for o in b.get("orders", []):
        sources.append({
            "kind": "order",
            "corridor": o.get("corridor_id"),
            "predicted": o.get("predicted_micro_events"),
            "units": o.get("units_staged"),
            "exp_resp": o.get("expected_response_min"),
        })
    return b.get("summary_text", ""), ["briefing"], sources, bool(b.get("grounded", True))


def answer_template(
    ctx: AppCtx,
    messages: list[dict],
    date: str | None,
    shift_api: int | None,
    query_slots: dict[str, Any] | None = None,
) -> dict:
    """Deterministic grounded answer. Always works offline."""
    text_in = _last_user(messages)
    slots = query_slots or {}
    horizon = slots.get("horizon")
    compare = slots.get("compare")
    voice_query = query_slots is not None

    if voice_query and not (
        compare or horizon or has_strong_tool_signal(text_in)
    ):
        return _scope_refusal_result()

    intent = slots.get("agent_intent") or detect_intent(text_in)
    d, s_int = _ctx_date_shift(ctx, date, shift_api)

    grounded_override: bool | None = None
    if compare:
        body, runs, sources = _what_changed_answer(
            ctx,
            messages,
            d,
            s_int,
            slots.get("ui_snapshot"),
            ui_baseline_prev=slots.get("ui_baseline_prev"),
        )
    elif horizon == "next_shift":
        body, runs, sources = _next_shift_answer(ctx, d, s_int)
    elif intent == "optimize":
        body, runs, sources = _optimize_answer(ctx, d, s_int)
    elif intent == "divert":
        body, runs, sources = _divert_answer(ctx, text_in)
    elif intent == "briefing":
        body, runs, sources, grounded_override = _briefing_answer(ctx, d, s_int)
    else:
        body, runs, sources = _forecast_answer(ctx, d, s_int)

    text = body + "\n\n" + TEMPLATE_FOOTER
    # grounded: prefer a sub-component's own certified flag (e.g. make_briefing,
    # which verifies every number), else run the chat-level check.
    grounded = grounded_override if grounded_override is not None \
        else grounding.grounding_ok(body, sources)
    return {
        "text": text,
        "tool_runs": runs,
        "sources": sources,
        "mode": "template",
        "grounded": grounded,
    }


# --------------------------------------------------------------------------- #
# Optional LLM path (guarded stub — never required for the contest)
# --------------------------------------------------------------------------- #
def answer_llm(
    ctx: AppCtx,
    messages: list[dict],
    date: str | None,
    shift_api: int | None,
    query_slots: dict[str, Any] | None = None,
) -> dict | None:
    """Try litellm.completion; return None on ANY problem (caller falls back).

    Grounds the model on the same tool output as the template path, then verifies
    every number before returning.
    """
    if not settings.enable_llm:
        return None
    try:
        base = answer_template(ctx, messages, date, shift_api, query_slots=query_slots)
        tool_ctx = "\n".join(
            f"- {s.get('kind', 'source')}: {s}" for s in base.get("sources", [])[:12]
        )
        user_msg = _last_user(messages)
        text = llm_client.complete(
            [
                {"role": "system", "content": SYSTEM_PERSONA},
                {"role": "system", "content": f"Grounded tool data (use ONLY these numbers):\n{tool_ctx}"},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.2,
            max_tokens=800,
        )
        if not text:
            return None
        text = text + "\n\n" + TEMPLATE_FOOTER
        grounded = grounding.grounding_ok(text, base.get("sources", []))
        return {
            "text": text,
            "tool_runs": base.get("tool_runs", []),
            "sources": base.get("sources", []),
            "mode": "llm",
            "grounded": grounded,
        }
    except Exception:  # noqa: BLE001
        return None


def _ops_grounding_sources(ops: dict[str, Any]) -> list[dict]:
    """Numeric Layer B ops values for grounding verification."""
    sources: list[dict] = []
    for item in ops.get("forecast_top") or []:
        sources.append({"kind": "forecast_corridor", **item})
    for item in ops.get("severity_top") or []:
        sources.append({"kind": "severity", **item})
    for item in ops.get("clearance_hints") or []:
        sources.append({"kind": "clearance", **item})
    for item in ops.get("hawkes_flags") or []:
        sources.append({"kind": "hawkes", **item})
    for act in ops.get("top_actions") or []:
        sources.append({"kind": "action", **act})
    card = ops.get("model_card")
    if card:
        sources.append({"kind": "model_card", **card})
    return sources


def _general_answer(ctx: AppCtx, retrieval: dict) -> tuple[str, list[str], list[dict]]:
    """Short greeting + live ops summary (no fabricated metrics)."""
    ops = retrieval.get("ops") or {}
    lines = [
        "Hello — I'm Praharī, your duty-desk copilot for Bengaluru traffic operations.",
        "I can explain forecast hotspots, recommend unit placement, plan diversions, "
        "and generate shift briefings — all grounded to the optimizer and SOP corpus.",
    ]
    if retrieval.get("ui_text"):
        lines.append("")
        lines.append(retrieval["ui_text"])
    if retrieval.get("ops_text"):
        lines.append("")
        lines.append(retrieval["ops_text"])
    sources = [{"kind": "ops_snapshot", "as_of": ops.get("as_of")}]
    sources.extend(retrieval.get("rag_sources") or [])
    return "\n".join(lines), ["context"], sources


def answer_copilot(
    ctx: AppCtx,
    messages: list[dict],
    date: str | None = None,
    shift_api: int | None = None,
    ui_snapshot: dict | None = None,
    query_slots: dict[str, Any] | None = None,
) -> dict:
    """Full copilot path: retrieval (ops + RAG) + tools + optional LiteLLM."""
    from backend.services import copilot_svc

    text_in = _last_user(messages)
    slots = query_slots or {}
    intent = slots.get("agent_intent") or detect_intent(text_in)
    voice_query = query_slots is not None

    if voice_query and not (
        slots.get("compare") or slots.get("horizon") or has_strong_tool_signal(text_in)
    ):
        return _scope_refusal_result()

    retrieval = copilot_svc.build_retrieval(ctx, text_in, date, shift_api, ui_snapshot)

    if intent == "general":
        body, runs, sources = _general_answer(ctx, retrieval)
        tool_runs = runs
        tool_sources = sources
        template_text = body
    else:
        merged = dict(query_slots) if query_slots is not None else None
        if merged is not None and ui_snapshot:
            merged["ui_snapshot"] = ui_snapshot
        template = answer_template(ctx, messages, date, shift_api, query_slots=merged)
        template_text = template["text"]
        tool_runs = template.get("tool_runs", [])
        tool_sources = template.get("sources", [])

    ops_sources = _ops_grounding_sources(retrieval.get("ops") or {})
    grounding_sources = list(tool_sources) + ops_sources
    sources = grounding_sources + list(retrieval.get("rag_sources") or [])
    if ui_snapshot:
        sources.append({"kind": "ui_snapshot", "pathname": ui_snapshot.get("pathname")})

    if settings.llm_ready and query_slots is None:
        llm_messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PERSONA},
            {"role": "system", "content": (
                "You have three context layers:\n"
                "1) UI snapshot (what the officer sees now)\n"
                "2) Ops snapshot (forward forecast + pending actions + open alerts)\n"
                "3) SOP retrieval (BTP protocols — cite doc title when used)\n"
                "4) Grounded tool output (ONLY source for numeric metrics)\n"
                "Answer concisely. For greetings, be helpful and suggest 2-3 things they can ask."
            )},
        ]
        if retrieval.get("ui_text"):
            llm_messages.append({"role": "system", "content": f"## UI snapshot\n{retrieval['ui_text']}"})
        if retrieval.get("ops_text"):
            llm_messages.append({"role": "system", "content": f"## Ops snapshot\n{retrieval['ops_text']}"})
        if retrieval.get("rag_text"):
            llm_messages.append({"role": "system", "content": f"## SOP retrieval\n{retrieval['rag_text']}"})
        llm_messages.append({
            "role": "system",
            "content": f"## Grounded tool output\n{template_text}",
        })
        for m in (messages or [])[-10:]:
            llm_messages.append({
                "role": str(m.get("role") or "user"),
                "content": str(m.get("content") or ""),
            })

        text = llm_client.complete(llm_messages, temperature=0.25, max_tokens=900)
        if text:
            text = text.strip() + "\n\n" + TEMPLATE_FOOTER
            grounded = grounding.grounding_ok(text, grounding_sources)
            return {
                "text": text,
                "tool_runs": tool_runs,
                "sources": sources,
                "mode": "llm",
                "grounded": grounded,
                "retrieval_hits": len(retrieval.get("rag_sources") or []),
            }

    text = template_text
    if retrieval.get("rag_text") and intent != "general":
        text = template_text + "\n\n---\n" + retrieval["rag_text"]
    text = text + "\n\n" + TEMPLATE_FOOTER
    grounded = grounding.grounding_ok(
        template_text if intent != "general" else text,
        grounding_sources,
    )
    return {
        "text": text,
        "tool_runs": tool_runs,
        "sources": sources,
        "mode": "template",
        "grounded": grounded,
        "retrieval_hits": len(retrieval.get("rag_sources") or []),
    }


def answer(
    ctx: AppCtx,
    messages: list[dict],
    date: str | None = None,
    shift_api: int | None = None,
    ui_snapshot: dict | None = None,
    query_slots: dict[str, Any] | None = None,
) -> dict:
    """Public entrypoint: full copilot with retrieval; LLM when ready."""
    return answer_copilot(
        ctx, messages, date, shift_api, ui_snapshot, query_slots=query_slots,
    )
