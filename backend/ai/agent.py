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
from backend.util import resolve_date, shift_to_internal


# --------------------------------------------------------------------------- #
# Intent detection (keyword router — deterministic, no LLM)
# --------------------------------------------------------------------------- #
def _last_user(messages: list[dict]) -> str:
    for m in reversed(messages or []):
        if (m.get("role") or "user") == "user":
            return str(m.get("content") or "")
    return str((messages or [{}])[-1].get("content", "")) if messages else ""


def detect_intent(text: str) -> str:
    t = (text or "").lower().strip()
    if len(t) < 24 and any(w in t for w in ("hi", "hello", "hey", "namaste", "help", "who are you")):
        return "general"
    if any(w in t for w in ("divert", "detour", "barricade", "close", "closure", "reroute")):
        return "divert"
    if any(w in t for w in ("brief", "briefing", "orders", "summary")):
        return "briefing"
    if any(w in t for w in ("optimize", "optimise", "place", "placement", "deploy", "stage", "allocate", "where")):
        return "optimize"
    if any(w in t for w in ("forecast", "predict", "risk", "hotspot", "busiest", "demand", "how many")):
        return "forecast"
    return "forecast"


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


def answer_template(ctx: AppCtx, messages: list[dict], date: str | None,
                    shift_api: int | None) -> dict:
    """Deterministic grounded answer. Always works offline."""
    text_in = _last_user(messages)
    intent = detect_intent(text_in)
    d, s_int = _ctx_date_shift(ctx, date, shift_api)

    grounded_override: bool | None = None
    if intent == "optimize":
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
def answer_llm(ctx: AppCtx, messages: list[dict], date: str | None,
               shift_api: int | None) -> dict | None:
    """Try litellm.completion; return None on ANY problem (caller falls back).

    Grounds the model on the same tool output as the template path, then verifies
    every number before returning.
    """
    if not settings.enable_llm:
        return None
    try:
        base = answer_template(ctx, messages, date, shift_api)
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
) -> dict:
    """Full copilot path: retrieval (ops + RAG) + tools + optional LiteLLM."""
    from backend.services import copilot_svc

    text_in = _last_user(messages)
    intent = detect_intent(text_in)
    retrieval = copilot_svc.build_retrieval(ctx, text_in, date, shift_api, ui_snapshot)

    if intent == "general":
        body, runs, sources = _general_answer(ctx, retrieval)
        tool_runs = runs
        tool_sources = sources
        template_text = body
    else:
        template = answer_template(ctx, messages, date, shift_api)
        template_text = template["text"]
        tool_runs = template.get("tool_runs", [])
        tool_sources = template.get("sources", [])

    sources = list(tool_sources) + list(retrieval.get("rag_sources") or [])
    if ui_snapshot:
        sources.append({"kind": "ui_snapshot", "pathname": ui_snapshot.get("pathname")})

    if settings.llm_ready:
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
            grounded = grounding.grounding_ok(text, tool_sources)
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
        tool_sources,
    )
    return {
        "text": text,
        "tool_runs": tool_runs,
        "sources": sources,
        "mode": "template",
        "grounded": grounded,
        "retrieval_hits": len(retrieval.get("rag_sources") or []),
    }


def answer(ctx: AppCtx, messages: list[dict], date: str | None = None,
           shift_api: int | None = None, ui_snapshot: dict | None = None) -> dict:
    """Public entrypoint: full copilot with retrieval; LLM when ready."""
    return answer_copilot(ctx, messages, date, shift_api, ui_snapshot)
