"""End-to-end pipeline for Praharī (Theme 2). Orchestrator-owned.

Run under aisehack from ROOT:
    /home/raj/anaconda3/envs/aisehack/bin/python run_all.py

Chains: forecast.finalize -> optimize.run (tt+staffing+allocation) ->
diversion.write_diversions -> evaluate.run_all_reports -> precompute.build_frames.
Idempotent; cached panel/features make re-runs fast.
"""
import os
import sys
import time
import traceback

# --- path bootstrap: ml/ on path for `import src.*`, project root for `import app.*` ---
_ML = os.path.dirname(os.path.abspath(__file__))   # .../ml
_PROJ = os.path.dirname(_ML)                         # .../Round_2
for _p in (_ML, _PROJ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.config import Cfg


def _step(name, fn):
    t0 = time.perf_counter()
    print(f"\n=== {name} ... ===", flush=True)
    try:
        out = fn()
        print(f"--- {name} OK ({time.perf_counter() - t0:.1f}s)", flush=True)
        return out
    except Exception as e:
        print(f"!!! {name} FAILED: {type(e).__name__}: {e}", flush=True)
        traceback.print_exc()
        raise


def main():
    cfg = Cfg()
    t0 = time.perf_counter()

    # 1) LEARNED: panel -> features -> forecast.parquet (+ model + metrics)
    from src.forecast import finalize
    _step("forecast.finalize", lambda: finalize(cfg))

    # 2) PRESCRIBED: travel-time -> staffing -> allocation (+ summary)
    from src import optimize
    _step("optimize.run", lambda: optimize.run(cfg))

    # 3) Diversion + barricade outputs
    from src import diversion
    _step("diversion.write_diversions", lambda: diversion.write_diversions(cfg))

    # 4) Evaluation figures/tables
    from src import evaluate
    _step("evaluate.run_all_reports", lambda: evaluate.run_all_reports())

    # 5) PRODUCT: precompute dashboard frames
    from backend import precompute
    _step("precompute.build_frames", lambda: precompute.build_frames(cfg))

    print(f"\n========== run_all DONE in {time.perf_counter() - t0:.1f}s ==========")


if __name__ == "__main__":
    main()
