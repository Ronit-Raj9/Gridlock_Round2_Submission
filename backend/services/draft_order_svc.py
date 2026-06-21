"""Draft order generation — template-first with grounded numbers."""
from __future__ import annotations

from backend.data.artifacts import AppCtx
from backend.services import bandobast_svc, optimize_svc


def draft(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    order_type: str,
    corridor: int | None = None,
    event: str | None = None,
) -> dict:
    p = int(ctx.cfg.p_units)
    tau = float(ctx.cfg.tau_min)
    names = (ctx.pc_ctx or {}).get("names", {}) or {}

    if order_type == "bandobast":
        cid = int(corridor) if corridor is not None else 10
        plan = bandobast_svc.plan(
            ctx,
            event_type=event or "planned event",
            venue_corridor=cid,
            expected_crowd=25000,
            date=date,
            shift_internal=shift_internal,
            p=p,
        )
        return {
            "order_text": plan["order_text"],
            "type": "bandobast",
            "date": date,
            "shift": shift_internal,
            "mode": "template",
            "proposal": True,
            "basis": plan.get("basis", "LEARNED+PRESCRIBED"),
        }

    sol = optimize_svc.solve(ctx, date, shift_internal, p, tau, robust=True)
    placement = sol.get("placement") or {}
    lines = [
        f"DEPLOYMENT ORDER — {date} · Shift S{shift_internal + 1}",
        f"Budget p={p} units · τ={round(tau, 0)} min",
        f"Coverage {round(float(sol.get('coverage_pct') or 0), 1)}% · "
        f"Expected response {round(float(sol.get('exp_resp_min') or 0), 1)} min",
        "",
        "STAGING:",
    ]
    for cid_s, units in sorted(placement.items(), key=lambda kv: -int(kv[1])):
        cid = int(cid_s)
        if int(units) <= 0:
            continue
        nm = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        lines.append(f"• {nm}: {int(units)} unit(s)")
    lines.append("")
    lines.append("(Proposal — requires TI/ACP approval before publish.)")
    return {
        "order_text": "\n".join(lines),
        "type": "deployment",
        "date": date,
        "shift": shift_internal,
        "mode": "template",
        "proposal": True,
        "basis": "LEARNED+PRESCRIBED",
    }