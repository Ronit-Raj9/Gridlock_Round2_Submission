"""Generate tiny VALID stub artifacts so any agent can build/test in isolation.
Run under aisehack from ROOT:  python make_stubs.py
Real artifacts (from Agent 1/2/3) overwrite these during integration.
"""
import json
import os
import sys
from itertools import product

import numpy as np
import pandas as pd

# --- path bootstrap: ml/ on path for `import src.*` ---
_ML = os.path.dirname(os.path.abspath(__file__))
if _ML not in sys.path:
    sys.path.insert(0, _ML)

from src.config import PATHS
from src import contracts as C

for d in (PATHS["artifacts"], PATHS["cache"], PATHS["outputs"]):
    os.makedirs(d, exist_ok=True)

rng = np.random.default_rng(42)
N = 5
dates = [str(x.date()) for x in pd.date_range("2024-01-01", periods=6, freq="D")]

# corridors.csv  (row order = matrix index order)
corr = pd.DataFrame({
    "corridor_id": list(range(N)),
    "name": [f"StubCorridor{i}" for i in range(N)],
    "lat": 12.95 + 0.02 * rng.random(N),
    "lon": 77.60 + 0.02 * rng.random(N),
    "zone": [f"Z{i % 3}" for i in range(N)],
    "police_station": [f"PS{i % 3}" for i in range(N)],
})
C.check_cols(corr, C.CORRIDORS_COLS, "corridors.csv")
corr.to_csv(PATHS["corridors"], index=False)

# forecast.parquet
rows = []
for cid, d, s in product(range(N), dates, range(3)):
    lam = float(rng.gamma(2.0, 1.0))
    rows.append((cid, d, s, lam, lam + float(rng.gamma(2.0, 1.0))))
fc = pd.DataFrame(rows, columns=C.FORECAST_COLS)
fc.to_parquet(PATHS["forecast"], index=False)

# tt_matrix.npy  (symmetric minutes, 0 diagonal)
tt = rng.uniform(3, 25, size=(N, N))
tt = (tt + tt.T) / 2
np.fill_diagonal(tt, 0.0)
np.save(PATHS["tt_matrix"], tt)

# allocation.parquet + summary
alloc = []
for d, s in product(dates, range(3)):
    for cid in range(N):
        alloc.append((d, s, 8, cid, int(rng.integers(0, 3)),
                      bool(rng.random() > 0.4), float(rng.uniform(4, 15))))
pd.DataFrame(alloc, columns=C.ALLOCATION_COLS).to_parquet(PATHS["allocation"], index=False)
json.dump({"coverage_pct": 0.72, "gini": 0.18, "exp_resp_min": 8.4,
           "vs_baselines": {"random": 0.55, "volume": 0.63}},
          open(PATHS["allocation_summary"], "w"), indent=2)

# diversions.json
json.dump({"0": {"primary": [0, 2, 4], "alt": [0, 1, 4],
                 "barricade": {"basis": "IRC SP:55", "type_III": 4, "cones": 12, "flagmen": 2},
                 "preempt": [2]}},
          open(PATHS["diversions"], "w"), indent=2)

print(f"[stubs] wrote {N} corridors, forecast({len(fc)}), tt({N}x{N}), allocation, diversions")
