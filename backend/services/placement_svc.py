"""Placement derivation — server-side optimize/shift-plan placement for publish."""
from __future__ import annotations

from backend.data.artifacts import AppCtx
from backend.services import optimize_svc


def derive(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    *,
    p: int | None = None,
    tau: float | None = None,
    robust: bool = True,
) -> dict[str, int]:
    """Return corridor placement from the same optimize solve as shift-plan."""
    budget = int(p) if p is not None else int(ctx.cfg.p_units)
    tau_val = float(tau) if tau is not None else float(ctx.cfg.tau_min)
    sol = optimize_svc.solve(ctx, date, int(shift_internal), budget, tau_val, bool(robust))
    return {str(k): int(v) for k, v in (sol.get("placement") or {}).items()}
