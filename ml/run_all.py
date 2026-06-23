"""End-to-end pipeline for Praharī (Theme 2). Orchestrator-owned.

Run under aisehack from ROOT:
    conda run -n aisehack python ml/run_all.py

Chains: forecast.finalize -> severity.run -> clearance_model.run ->
optimize.run (tt+staffing+allocation; consumes severity/clearance) ->
diversion.write_diversions -> evaluate.run_all_reports -> precompute.build_frames
-> post_event.run.

Writes to a staging directory first; on full success atomically publishes to
``ml/artifacts/`` so a failed run never leaves half-written production files.

Idempotent; cached panel/features make re-runs fast.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
import traceback
from contextlib import contextmanager
from typing import Iterator

import pandas as pd

# --- path bootstrap: ml/ on path for `import src.*`, project root for `import app.*` ---
_ML = os.path.dirname(os.path.abspath(__file__))   # .../ml
_PROJ = os.path.dirname(_ML)                         # .../Round_2
for _p in (_ML, _PROJ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.config import PATHS, Cfg
from src import contracts as C

_ARTIFACT_DIR = PATHS["artifacts"]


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


def _patch_paths_to_staging(staging: str) -> dict[str, str]:
    """Redirect PATHS entries under artifacts/ to ``staging/``; return originals."""
    originals: dict[str, str] = {}
    for key, path in list(PATHS.items()):
        if path.startswith(_ARTIFACT_DIR + os.sep) or path == _ARTIFACT_DIR:
            originals[key] = path
            PATHS[key] = os.path.join(staging, os.path.basename(path))
    originals["artifacts"] = _ARTIFACT_DIR
    PATHS["artifacts"] = staging
    return originals


def _restore_paths(originals: dict[str, str]) -> None:
    for key, path in originals.items():
        PATHS[key] = path


def _seed_staging(staging: str) -> None:
    """Copy current artifacts into staging so unchanged files survive partial rebuilds."""
    os.makedirs(staging, exist_ok=True)
    if not os.path.isdir(_ARTIFACT_DIR):
        return
    for name in os.listdir(_ARTIFACT_DIR):
        if name.startswith(".staging"):
            continue
        src = os.path.join(_ARTIFACT_DIR, name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(staging, name))


def _publish_staging(staging: str) -> None:
    """Atomically replace production artifact files from a completed staging build."""
    os.makedirs(_ARTIFACT_DIR, exist_ok=True)
    for name in os.listdir(staging):
        src = os.path.join(staging, name)
        if not os.path.isfile(src):
            continue
        dst = os.path.join(_ARTIFACT_DIR, name)
        os.replace(src, dst)
    shutil.rmtree(staging, ignore_errors=True)


@contextmanager
def artifact_staging() -> Iterator[str]:
    """Build into ``artifacts/.staging/<id>/``; publish on clean exit only."""
    stamp = f"build_{int(time.time())}_{os.getpid()}"
    staging = os.path.join(_ARTIFACT_DIR, ".staging", stamp)
    _seed_staging(staging)
    originals = _patch_paths_to_staging(staging)
    failed = True
    try:
        yield staging
        failed = False
    finally:
        _restore_paths(originals)
        if failed:
            shutil.rmtree(staging, ignore_errors=True)
        else:
            _publish_staging(staging)


def _validate_parquet(name: str) -> None:
    spec = C.MANIFEST[name]
    path = PATHS[spec["path_key"]]
    df = pd.read_parquet(path)
    C.validate_artifact(name, df)
    print(f"  [contract] {name} OK ({len(df)} rows)", flush=True)


def _validate_json(name: str) -> None:
    import json

    spec = C.MANIFEST[name]
    path = PATHS[spec["path_key"]]
    with open(path, encoding="utf-8") as fh:
        obj = json.load(fh)
    C.validate_artifact(name, obj)
    print(f"  [contract] {name} OK", flush=True)


def refresh_pipeline(cfg: Cfg | None = None) -> None:
    """Run the full artifact pipeline (staging + atomic publish). Safe to call from retrain hook."""
    cfg = cfg or Cfg()
    t0 = time.perf_counter()

    with artifact_staging():
        from src.forecast import finalize

        _step("forecast.finalize", lambda: finalize(cfg))
        _validate_parquet("forecast")
        _validate_json("metrics")

        # severity + clearance BEFORE optimize (OR layer consumes their rollups)
        from src import severity

        _step("severity.run", lambda: severity.run(cfg))
        _validate_parquet("severity_corridor")

        from src import clearance_model

        _step("clearance_model.run", lambda: clearance_model.run(cfg))
        _validate_parquet("clearance_corridor")

        from src import optimize

        _step("optimize.run", lambda: optimize.run(cfg))
        _validate_parquet("staffing")
        _validate_parquet("allocation")
        _validate_json("allocation_summary")

        from src import diversion

        _step("diversion.write_diversions", lambda: diversion.write_diversions(cfg))
        _validate_json("diversions")

        from src import evaluate

        _step("evaluate.run_all_reports", lambda: evaluate.run_all_reports())
        _validate_json("metrics")

        from backend import precompute

        _step("precompute.build_frames", lambda: precompute.build_frames(cfg))

        from src import post_event

        _step("post_event.run", lambda: post_event.run(cfg))

    print(f"\n========== refresh_pipeline DONE in {time.perf_counter() - t0:.1f}s ==========")


def main():
    refresh_pipeline(Cfg())


if __name__ == "__main__":
    main()
