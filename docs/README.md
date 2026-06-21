# Praharī — Predictive Pre-Positioning & Diversion for Bengaluru Traffic Police

**Theme 2 — Planned & Unplanned Congestion Management.** Praharī ("sentinel") is a
decision-support system that **forecasts where traffic incidents will cluster**
(corridor × shift), then **prescribes** how to pre-position response units, how to
staff them, and how to divert + barricade around a closure — all on the existing
ASTraM incident feed, with **zero new hardware**.

> **Assist, not decide.** Every output is a recommendation for a human officer to
> approve or edit. Praharī forecasts *incident risk*, not measured delay; it
> targets *corridors*, never individuals.

---

## 1. One-command run

All commands use the project's `aisehack` conda environment **explicitly** (no
`conda activate` needed). Run from the repository root.

```bash
# Project layout: ml/ (code+data+artifacts+notebooks), app/ (dashboard), docs/ (this)
# 0. (one-time) tiny valid stub artifacts so any stage can run in isolation
/home/raj/anaconda3/envs/aisehack/bin/python ml/make_stubs.py

# 1. full pipeline: raw CSV -> forecast -> placement/staffing -> diversion
#    -> simulation -> evaluation pack -> precomputed dashboard frames
/home/raj/anaconda3/envs/aisehack/bin/python ml/run_all.py

# 2. UI = Next.js (frontend/ — to build per docs/PRODUCTION_STACK.md §10), served over the FastAPI backend.
#    Streamlit dropped; old demo archived at docs/archieve/streamlit_dashboard.py.bak

# ML iteration: open ml/notebooks/lab.ipynb (kernel: aisehack)
```

> `ml/run_all.py` is produced by the orchestrator. Until then you can run any stage directly — each module has a `__main__`:

```bash
# forecast model (writes artifacts/forecast.parquet + metrics.json)
/home/raj/anaconda3/envs/aisehack/bin/python -m src.forecast

# diversion + IRC SP:55 barricade specs (writes artifacts/diversions.json)
/home/raj/anaconda3/envs/aisehack/bin/python -m src.diversion

# credibility / validation pack (writes figures + tables to outputs/)
/home/raj/anaconda3/envs/aisehack/bin/python -m src.evaluate
```

Install (if recreating the environment):

```bash
/home/raj/anaconda3/envs/aisehack/bin/python -m pip install -r requirements.txt
```

---

## 2. What it does — pipeline

```
        LEARNED                         PRESCRIBED                       VALIDATION            PRODUCT
  ┌───────────────────┐   ┌──────────────────────────────────┐   ┌──────────────────┐   ┌───────────────┐
  │ forecast incident │   │ MEXCLP unit placement            │   │ analytical       │   │ Streamlit +   │
  │ intensity         │──▶│ + Erlang-C "how many" staffing   │──▶│ what-if vs       │──▶│ pydeck replay │
  │ corridor × shift  │   │ + conformal-robust demand        │   │ no-action        │   │ + briefing    │
  │ (LightGBM Poisson)│   │ + diversion (k-SP) + IRC SP:55   │   │ (coverage, resp) │   │ (assist-only) │
  └───────────────────┘   └──────────────────────────────────┘   └──────────────────┘   └───────────────┘
            │                            │
   forecast.parquet  ◀── THE contract ──┘   allocation.parquet · diversions.json · outputs/
```

* **LEARNED** = forecast incident intensity, learned from data.
* **PRESCRIBED** = placement / staffing / diversion, prescribed by optimization +
  queueing + rules, validated by simulation.
* We **never** claim a learned "optimal manpower" label or a *measured* congestion
  reduction. The single handoff is `artifacts/forecast.parquet`
  (`corridor_id, date, shift_id, lambda_point, lambda_upper`); every downstream
  layer reads only that file, so the model can be re-tuned without touching the
  rest of the system.

### Module map

| Module | Role | Owner |
|---|---|---|
| `src/config.py`, `src/contracts.py` | central knobs (`Cfg`) + artifact schemas | bootstrap |
| `src/data_prep.py` | raw CSV → corridor × shift panel (Monday-dip exposure offset) | Agent 1 |
| `src/features.py` | toggleable feature-group registry (leakage-free, past-only) | Agent 1 |
| `src/models.py`, `src/forecast.py` | LightGBM Poisson/Tweedie + conformal upper bound | Agent 1 |
| `src/metrics.py`, `src/experiment.py`, `src/splits.py` | shared scorecard + walk-forward lab | Agent 1 |
| `src/travel_time.py`, `src/optimize.py`, `src/simulate.py` | MEXCLP + Erlang-C + robust/fair + what-if | Agent 2 |
| **`src/diversion.py`** | corridor graph, detours, **IRC SP:55** barricades, signal-preempt | **Agent 3** |
| **`src/evaluate.py`** | forecast / face-validity / ablation / allocation reports → `outputs/` | **Agent 3** |
| `backend/precompute.py`, `src/briefing.py` | replay frames + NL briefing (FastAPI-served; UI = Next.js) | Agent 4 |
| `ml/run_all.py` | one-command chain | orchestrator |

---

## 3. Results (this run)

Forecast — **walk-forward, held-out** (5 folds, 8,001 test rows), `metrics.json`:

| metric | model | seasonal-naive | hist-mean | uniform |
|---|---|---|---|---|
| Poisson deviance ↓ | **1.087** | 1.758 | 1.136 | 1.621 |
| Precision@5 ↑ | **0.624** | 0.588 | 0.619 | 0.376 |
| PAI | **1.97** | — | — | — |
| PEI (vs oracle) | 0.62 | — | — | — |
| PICP @ 0.90 nominal | **0.917** | — | — | — |

Model **beats all baselines** on both Poisson deviance and Precision@5.
Best objective = `poisson`. Data = 21 corridors × 152 days × 3 shifts
(2023-11-09 → 2024-04-08).

Placement — `allocation_summary.json` (p = 8 units, robust demand):

| | coverage % | exp. response (min) |
|---|---|---|
| **Praharī (MEXCLP)** | **90.5** | 8.2 |
| MCLP baseline | 92.4 | 7.9 |
| volume-greedy | 74.2 | — |
| random | 65.7 | — |
| no-action | 48.9 | — |

Coverage Gini = 0.24 (equity floor on vulnerable corridors honoured, slack = 0).

The full evaluation pack regenerates into `outputs/` (run `python -m src.evaluate`):
`forecast_vs_baselines.png`, `forecast_calibration.png`, `face_validity_map.png`,
`face_validity_hits.csv`, `allocation_pareto.png`, `allocation_baseline_beats.png`,
`allocation_equity_lorenz.png`, `ablation_table.png`, plus the matching `.csv`.

### Face-validity (no-label sanity check)

Three independent checks (see `outputs/face_validity_*`):

1. **Data-driven** — top-5 predicted corridors vs top-5 by *actual* incident
   totals: **5 / 5**. The ranking is internally consistent.
2. **Geographic chokepoint match** — the 10 famous Bengaluru chokepoints (Silk
   Board, Hebbal, KR Puram, Tin Factory, Mahadevapura, Marathahalli, Whitefield,
   Sarjapur, St John's, Bhattahalli) mapped to their nearest corridor centroid
   (≤ 3 km): **1 / 4** host corridors land in the predicted top-5 (Hebbal /
   Bellary Road), rising to **3 / 4** at top-10.
3. **Name match** — corridor names vs chokepoint names: **0** — *expected*, and an
   honest caveat: corridors here are **arterials / ORR segments** (Mysore Road,
   Tumkur Road, ORR East…), not junction place-names, so a string match is
   meaningless. The geographic mapping is the meaningful test.

> **Honest read:** the forecast captures *incident intensity*, which is
> ~60 % vehicle-breakdown dominated, so the highest-risk corridors are the long
> arterials (Mysore Rd, Tumkur Rd) rather than only the congestion-famous
> junctions. That is the correct behaviour for an *incident*-risk model.

### Feature ablation (full data, `outputs/ablation_table.csv`)

Dropping a group and measuring the Poisson-deviance change. Positive = the group
is load-bearing.

| dropped group | Δ Poisson deviance |
|---|---|
| `rolling` | **+0.022** (most load-bearing) |
| `spatial` | **+0.008** |
| `severity` | **+0.002** |
| `lags` | −0.000 |
| `calendar` | −0.003 |
| `cyclical` | −0.004 |

Rolling-window, spatial-lag and severity-proxy features carry the signal;
the model is robust to dropping the smaller calendar / cyclical groups.

---

## 4. Scope & limitations (read this)

**What Praharī is:**
* A **corridor-level, shift-level incident-risk forecaster** that beats sensible
  baselines, plus an optimization + rules layer that turns that risk into
  pre-positioning, staffing, diversion and barricade recommendations.
* A **decision-support** tool: assist-not-decide, human Approve/Edit in the loop.

**What Praharī is *not* / does not claim:**
* It forecasts **incident risk, not measured delay / speed / congestion.** The
  dataset has **no speed, flow, queue, or outcome labels**, so we never report a
  measured congestion or travel-time reduction. The simulation what-if numbers
  are **analytical**, not field-measured.
* It targets **corridors, never individuals or specific junctions.** Junction-level
  targeting is explicitly out of scope (and a privacy control — see MODEL_CARD).
* **Daily-precise** prediction is unreliable (weak serial dependence); the useful
  unit is corridor × shift.
* **Planned events are ~2.4 %** of the log and have no outcome labels, so the
  planned-event path is a **rule-based playbook** (FHWA / IRC style), *not* a
  learned model.
* A **"Monday-dip"** in the raw data is a **reporting artifact** (under-reporting),
  corrected with a Poisson exposure offset; we forecast at exposure = 1.

Governance, intended use, out-of-scope, and the DPDP Act 2023 position are in
[`MODEL_CARD.md`](MODEL_CARD.md); the dataset provenance and quirks are in
[`DATASHEET.md`](DATASHEET.md).

---

## 5. Repository layout

```
Round_2/
├── docs/               # README · MODEL_CARD · DATASHEET · PRODUCTION_STACK · FEATURE_ROADMAP · PS2_research · ...
├── ml/                 # model/OR core
│   ├── src/            # config, contracts, data_prep, features, models, forecast, metrics,
│   │                   # experiment, splits, travel_time, optimize, simulate, diversion, evaluate, briefing
│   ├── artifacts/      # forecast.parquet, allocation.parquet, diversions.json, metrics.json, model.pkl, frames.pkl, …
│   ├── outputs/        # evaluation figures (.png) + tables (.csv)
│   ├── notebooks/      # eda.ipynb · lab.ipynb (kernel: aisehack)
│   └── run_all.py      # one-command pipeline
├── backend/            # precompute.py (frames + pure helpers) · [FastAPI service to build]
├── frontend/           # Next.js 16 — the UI (to build)
└── requirements.txt    # pinned key libraries (aisehack env)
```

---

## 6. Method credits / standards

* **Forecast** — LightGBM Poisson/Tweedie count regression; conformal upper bound
  for robust demand; Poisson-deviance / Precision@K / PAI / PEI evaluation.
* **Placement** — Maximum Expected Coverage Location Problem (MEXCLP) + Erlang-C
  staffing; conformal-robust demand; soft equity floor on vulnerable corridors.
* **Diversion** — corridor DiGraph (k-NN adjacency) + shortest-path + penalty
  diversify (Abraham et al.) for one alternate; **barricade bill-of-materials
  grounded in IRC SP:55** work-zone zones/devices; signal-preemption list.
* **Validation** — no-label face-validity (chokepoint geo-match + actual-incident
  rank), feature ablations, baseline-beats, calibration, PICP.
