"""Central config + paths. Owned by Bootstrap/orchestrator. READ-ONLY for all agents.

ALL tunable knobs live in Cfg (one frozen, hashable object). Every artifact path lives
in PATHS. Agents must import from here, never hardcode.

Paths are derived from this file's location so the project can be moved/renamed:
this file lives at <PROJECT>/ml/src/config.py -> ML = <PROJECT>/ml is the source root,
and data/artifacts/outputs/experiments all live under ML.
"""
from __future__ import annotations
from dataclasses import dataclass
import glob
import os

_HERE = os.path.dirname(os.path.abspath(__file__))   # .../ml/src
ML = os.path.dirname(_HERE)                            # .../ml   (source root)
PROJECT = os.path.dirname(ML)                          # .../Round_2
ROOT = ML                                             # base for data/artifacts/outputs
ART = os.path.join(ML, "artifacts")


def _find_data_csv() -> str:
    cands = sorted(glob.glob(os.path.join(ML, "data", "*Astram*event*data*anonymized*.csv")))
    if cands:
        return cands[0]
    return os.path.join(ML, "data", "Astram_event_data_anonymized_Astram_event_data_anonymized.csv")


PATHS = {
    "root": ML,
    "project": PROJECT,
    "data_csv": _find_data_csv(),
    "artifacts": ART,
    "cache": os.path.join(ART, "cache"),
    "corridors": os.path.join(ART, "corridors.csv"),
    "panel": os.path.join(ART, "panel.parquet"),
    "features": os.path.join(ART, "features.parquet"),
    "forecast": os.path.join(ART, "forecast.parquet"),
    "model": os.path.join(ART, "model.pkl"),
    "metrics": os.path.join(ART, "metrics.json"),
    "tt_matrix": os.path.join(ART, "tt_matrix.npy"),
    "staffing": os.path.join(ART, "staffing.parquet"),
    "allocation": os.path.join(ART, "allocation.parquet"),
    "allocation_summary": os.path.join(ART, "allocation_summary.json"),
    "diversions": os.path.join(ART, "diversions.json"),
    "frames": os.path.join(ART, "frames.pkl"),
    "experiments": os.path.join(ML, "experiments.jsonl"),
    "outputs": os.path.join(ML, "outputs"),
}

# Shift definition: 3 x 8h IST. shift_id 0,1,2.
SHIFT_STARTS = (6, 14, 22)  # hour IST at which each shift begins
SHIFT_LABELS = {0: "S1 06-14", 1: "S2 14-22", 2: "S3 22-06"}
N_SHIFTS = 3

# Known Bengaluru chokepoints (for face-validity only; cite, never ingest as model input).
KNOWN_CHOKEPOINTS = [
    "Silk Board", "Hebbal", "KR Puram", "Tin Factory", "Mahadevapura",
    "Marathahalli", "Whitefield", "Sarjapur", "St John", "Bhattahalli",
]


@dataclass(frozen=True)
class Cfg:
    # ---- DATA ----
    dedup_min: int = 10            # near-dup collapse window (minutes)
    snap_noncorridor: bool = True  # map 'Non-corridor' rows to nearest named-corridor centroid
    shifts: tuple = SHIFT_STARTS
    offset: bool = True            # reporting-exposure offset (Monday-dip fix)
    anomaly_k: float = 3.0         # MAD multiplier for endogenous anomaly-day flag
    # ---- FEATURES ----
    groups: tuple = ("cyclical", "calendar", "lags", "rolling", "spatial", "severity")
    # ---- MODEL ----
    objective: str = "poisson"     # 'poisson' | 'tweedie'
    num_leaves: int = 31
    lr: float = 0.03
    l2: float = 1.0
    n_est: int = 2000
    early_stop: int = 100
    # ---- EVAL ----
    seed: int = 42
    horizon_blocks: int = 6        # walk-forward test blocks
    k_top: int = 5                 # Precision@K / PAI top-K corridors
    dev_subsample: int | None = None  # e.g. 90 (last N days) for fast dev loops
    # ---- OPTIMIZE ----
    tau_min: float = 12.0          # coverage radius (minutes)
    speed_kmph: float = 20.0       # haversine speed assumption
    p_units: int = 8               # response-unit budget
    p_target: float = 0.2          # Erlang-C target P(wait>tau)
    resp_tau_hr: float = 0.25      # response-time SLA (hours) for Erlang-C
    # ---- SYSTEM ----
    USE_MAPPLS: bool = False
    VULN: tuple = ()               # corridor_ids softly guaranteed coverage

    def path(self, key: str) -> str:
        return PATHS[key]
