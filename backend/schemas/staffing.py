"""Staffing response schemas.

PRESCRIBED how-many (Erlang-C). Mapped from ``staffing.parquet`` columns:
    c_required -> officers (servers meeting the P(wait>tau) target)
    q          -> utilization (offered load / servers; busy fraction)
    a_offered  -> offered load (Erlangs)
``p_wait`` = P(wait>0) recomputed via ``src.optimize.erlang_c(c, a)`` — honest,
derived from the same queueing model, not stored in the parquet.
"""
from __future__ import annotations

from pydantic import BaseModel


class StaffingRow(BaseModel):
    corridor_id: int
    shift_id: int                 # internal 0/1/2 (the parquet's native id)
    officers: int                 # c_required
    a_offered: float
    utilization: float            # q
    p_wait: float | None = None   # P(wait>0), Erlang-C(c, a)
    basis: str = "PRESCRIBED"
