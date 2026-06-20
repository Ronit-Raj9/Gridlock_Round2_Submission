# IMPLEMENTATION PLAN — "Praharī" (working name): Predictive Incident Pre-Positioning for Bengaluru Traffic Police

> **Theme 2 — Event/Incident-Driven Congestion.** Win-oriented, complete, robust. Based on `PS2_research.md` + `eda.ipynb`. Decisions locked: **full scope** (all add-ons), **hybrid travel-time** (haversine default + Mappls plug-in), **shift granularity (3×8h)**, **pydeck + replay dashboard**.
>
> **Product one-liner:** *"ASTraM tells BTP where congestion IS (15-min after). Praharī tells them where to STAGE response units BEFORE it forms — per corridor, per shift — and how many."*
>
> **What's LEARNED vs PRESCRIBED (never blur):** forecast incident intensity = learned from data; placement / staffing / diversion = prescribed by optimization + queueing + rules, validated by simulation. We never claim a learned "optimal manpower" label or measured congestion reduction.

---

## 0. System architecture

```
                 ASTraM incident log (data/, read-only)
                              │
                  ┌───────────▼───────────┐
                  │ data_prep + features  │  corridor×date×shift panel (0-filled),
                  │ (Monday-dip exposure) │  cyclical/holiday/lag/rolling/spatial-lag/severity
                  └───────────┬───────────┘
            ┌─────────────────▼──────────────────┐
   LEARNED  │ forecast: LightGBM-Poisson (+NB     │  walk-forward backtest,
            │ baseline) + MAPIE conformal interval│  Poisson-deviance/Precision@K/PAI/PICP
            └───────┬───────────────────┬─────────┘
                    │ λ (rate)          │ q95 upper (robust demand)
        ┌───────────▼─────────┐  ┌──────▼────────────────────────────┐
PRESCR. │ Erlang-C staffing   │  │ MEXCLP (PuLP) robust + fairness    │ travel-time via
        │ "how many" per i,t  │──▶│ placement "where" per shift        │ get_tt() [haversine|mappls]
        └─────────────────────┘  └──────┬───────────────┬────────────┘
                                         │               │
                          ┌──────────────▼───┐   ┌───────▼─────────────┐
                          │ diversion+barricade│   │ Monte-Carlo what-if │ (digital twin)
                          │ (k-SP + IRC SP:55) │   │ vs no-action        │
                          └──────────────┬─────┘   └───────┬─────────────┘
                                         └───────┬─────────┘
                              ┌──────────────────▼───────────────────┐
                   PRODUCT    │ Streamlit + pydeck replay dashboard   │
                              │ action cards · #units slider · KPIs   │
                              │ + GenAI NL shift-briefing (Haiku)     │
                              └───────────────────────────────────────┘
```

Each arrow = a clean module boundary with a typed contract (Section 12).

---

## 1. Repo structure

```
Round_2/
├── data/                       # provided CSV (READ-ONLY, never write)
├── src/
│   ├── config.py               # paths, shift defn, params, MAPPLS flag, VULN list, seeds
│   ├── data_prep.py            # load → clean → dedup → corridor centroids → shift panel
│   ├── features.py             # cyclical/holiday/lag/rolling/spatial-lag/severity/exposure
│   ├── forecast.py             # LightGBM-Poisson + NB baseline + conformal + walk-forward
│   ├── travel_time.py          # get_tt(): haversine | mappls; coverage matrix
│   ├── mappls.py               # OAuth token + Distance-Matrix + Isopolygon + Routing
│   ├── optimize.py             # MEXCLP robust+fair (PuLP) + baselines + Erlang staffing
│   ├── diversion.py            # k-shortest-path detours + IRC barricade spec + signal preempt
│   ├── simulate.py             # Monte-Carlo what-if coverage / response-time
│   ├── briefing.py             # GenAI NL shift-briefing (Claude Haiku) + template fallback
│   └── evaluate.py             # forecast + allocation metrics + face-validity + ablations
├── app/
│   ├── precompute.py           # build per-shift frames (forecast+placement+sim) → cache
│   └── dashboard.py            # Streamlit + pydeck replay UI
├── artifacts/                  # models.pkl, tt_matrix.npy, frames.pkl, metrics.json
├── outputs/                    # figures + tables for the deck
├── notebooks/eda.ipynb         # existing EDA
├── requirements.txt
├── run_all.py                  # one command: prep→features→forecast→optimize→sim→precompute
├── README.md  MODEL_CARD.md  DATASHEET.md
└── PS2_research.md  IMPLEMENTATION_PLAN.md  PS2.md  (archieve/ holds old research)
```

---

## 2. Environment & setup  (Phase 0, ~30 min)

Use the existing **`aisehack` conda env** (already has `lightgbm, statsmodels, scikit-learn, scipy, shapely, networkx`). Install the rest:

```bash
PY=/home/raj/anaconda3/envs/aisehack/bin/python
$PY -m pip install geopandas h3 esda libpysal spopt pulp mapie lifelines \
                   pydeck streamlit holidays anthropic plotly joblib pyarrow
```
Notes:
- `spopt` pulls `geopandas/libpysal/esda` — install together.
- **Use `sklearn.cluster.HDBSCAN`** (already installed) — skip the `hdbscan` build dependency.
- Pin `mapie>=1.0` (v1 renamed `MapieRegressor` → `ConformalizedQuantileRegressor`/`SplitConformalRegressor`).
- `pulp` bundles CBC solver (no extra install).
- `anthropic` only needed for GenAI; **briefing has a template fallback so the app runs without an API key**.
- Pin everything into `requirements.txt` after install (`$PY -m pip freeze | grep -Ei 'lightgbm|spopt|...' > requirements.txt`).

Acceptance: `import lightgbm, spopt, pulp, mapie, lifelines, esda, h3, pydeck, streamlit, holidays` all succeed in `aisehack`.

---

## 3. Data pipeline  (`data_prep.py`)  — Phase 1a, ~1.5h

**Goal:** turn the 8,173-row event log into a clean, complete **corridor × date × shift panel** with incident counts.

Steps:
1. **Load** `data/Astram_event_data_anonymized_*.csv`.
2. **Timestamp QA**: parse `start_datetime` UTC→IST (`format='mixed'`); drop the ~116 NaT; flag/clip midnight-batch piles (00:00:00 exact pile-ups) — they distort shift bins.
3. **Dedup**: exact dup on (`latitude,longitude,start_datetime,corridor`) → drop; near-dup within ±10 min, same corridor + `event_cause` → collapse (tunable; log how many removed).
4. **Spatial unit = corridor** (research-locked, Jaccard 0.83). Keep the 21 named corridors; **map `Non-corridor` (3,124 rows) to nearest named-corridor centroid by haversine** so their demand isn't lost (document as approximation). Drop rows with no valid Bengaluru coords (~few).
5. **Corridor centroids**: `centroid_i = median(lat), median(lon)` over that corridor's incidents (median = robust). Persist `corridors.csv` (id, name, centroid, zone, police_station mode).
6. **Shift binning (3×8h IST)**: S1 `06:00–14:00`, S2 `14:00–22:00`, S3 `22:00–06:00` (config-overridable). Derive `(date, shift_id)`.
7. **Build complete panel**: Cartesian product `21 corridors × all dates × 3 shifts`; left-join incident counts; **fill missing = 0** (true zeros, not missing). Also aggregate per-cell: `n_incidents`, `n_road_closure`, `n_priority_high`, `breakdown_share`, dominant `event_cause`.
8. **Reporting-exposure `r`** (Monday-dip fix, Section 9-style): robust `r_{dow,shift} = median_count(dow,shift) / median_count(reference)` at city level; attach per row. (Used as offset, NOT a feature.)

Output: `artifacts/panel.parquet` (one row per corridor×date×shift) + `corridors.csv`.

Definition of done: panel has no nulls in count/exposure; row count = 21 × n_dates × 3; sanity: total incidents preserved (minus dedup/drops, logged).

---

## 4. Feature engineering  (`features.py`)  — Phase 1b, ~1.5h

All features computed **strictly from past** (≤ previous shift), refit-safe, leakage-free. Per corridor, ordered by (date, shift):

| Group | Features |
|---|---|
| **Cyclical** | `sin/cos` of shift_idx(0–2), dow(0–6), month(1–12), day-of-year |
| **Calendar (allowed)** | `is_weekend`, `is_holiday` & `is_festival` (`holidays.India(subdiv='KA', categories=('public','optional'))`), `is_long_weekend`, `days_to_next_holiday`; **+ dataset-only `anomaly_day`** (city count > median + k·MAD for that dow) — always on |
| **Lags** | `lag_1` (prev shift), `lag_3` (prev day same shift), `lag_21` (prev week same shift) per corridor |
| **Rolling** | mean & std over last 3, 9, 21 shifts (`groupby(corridor).shift(1).rolling(w)`) ; **EWMA** halflife 9 |
| **Spatial-lag** | prev-shift count summed over adjacent corridors (k-NN on centroids, k=3) ; prev-shift **zone** mean ; prev-shift **city** mean (hierarchical pooling for sparse corridors) |
| **Endogenous severity** | rolling `road_closure` rate, `priority_high` share, `breakdown_share`, `time_since_last_incident` (in shifts) |
| **Categorical (native)** | `corridor`, `zone`, `police_station` → LightGBM `categorical_feature` (leak-free; no target-encoding needed) |
| **Exposure** | `log(r)` → used as `init_score`/offset, **not a feature** |

Output: `X` (features), `y` (count), `exposure`, `meta` (corridor,date,shift) → `artifacts/features.parquet`.

Definition of done: no feature uses current/future shift; `X.isna().sum()==0` after cold-start fill (first shifts per corridor get 0/median fill, flagged).

---

## 5. Forecast layer  (`forecast.py`)  — Phase 2, ~4h  ← "highest accuracy" lives here

**Target:** incident count per corridor×shift. Poisson/over-dispersed counts.

### 5.1 Models (select best by walk-forward Poisson deviance)
1. **LightGBM `objective='poisson'`** — primary. `init_score = log(exposure)` (offset → learns true rate). Small-data-safe params: `num_leaves=31`, `min_child_samples=50`, `learning_rate=0.03`, `n_estimators` via early stopping, `feature_fraction=0.8`, `bagging_fraction=0.8`, `lambda_l2=1.0`, `categorical_feature=[corridor,zone,police_station]`.
2. **LightGBM `objective='tweedie'`** (`tweedie_variance_power=1.3`) — challenger (handles excess zeros).
3. **statsmodels `NegativeBinomial` / ZINB GLM** — interpretable baseline + sanity; `offset=log(exposure)`.
4. (Optional, time-permitting) **Optuna** 20-trial tune of LightGBM on the walk-forward objective.
5. **Final model = best by mean Poisson deviance**; optionally **blend** LightGBM + NB (simple average of rate) if it improves CV.

### 5.2 Walk-forward backtest (no leakage)
- Sort dates; **expanding window**: train on dates ≤ cutoff, predict next block (e.g., 2-week blocks), roll across the last ~40% of the timeline.
- **Baselines to beat**: seasonal-naive (same corridor×shift×dow, last week), historical mean per corridor×shift, uniform.

### 5.3 Metrics (`evaluate.py` consumes)
- **Count**: `mean_poisson_deviance` (PRIMARY), MAE, RMSE; calibration-by-bin; Lorenz/Gini (ranking power).
- **Spatial top-K** (the operational metric): **Precision@K / Hit-Rate@K**, **NDCG@K**, **PAI = (n/N)/(a/A)**, **PEI = PAI/PAI\***, on held-out shifts (does top-K corridors capture next-shift incidents?).
- Report skill vs each baseline.

### 5.4 Uncertainty (conformal) → robust demand
- **MAPIE `ConformalizedQuantileRegressor`** wrapping LightGBM quantile (`alpha=0.05/0.95`); time-ordered 3-way split (train/conformalize/test).
- `predict_interval(confidence_level=0.90)` → point + (lower, **upper**). **Round upper up → `d_robust` fed to optimizer.**
- Validate: **PICP ≈ 0.90**, `mean_pinball_loss`, mean width.
- Fallback if quantile models misbehave on sparse corridors: `SplitConformalRegressor` on the Poisson point model.

Output: `artifacts/model.pkl`, per-(corridor,shift) `forecast` table (`lambda_point, lambda_upper`), `metrics.json`.

Definition of done: LightGBM-Poisson **beats all baselines** on Poisson deviance + Precision@K on walk-forward; PICP within ±0.03 of 0.90.

---

## 6. Travel-time module  (`travel_time.py` + `mappls.py`)  — Phase 3a, ~1.5h

**Single interface, two backends** (decision = hybrid):

```python
def get_tt_matrix(corridors_df, backend="haversine", speed_kmph=20, mappls_token=None) -> np.ndarray:
    """Return NxN minutes matrix between corridor centroids.
       backend='haversine': haversine_km / speed * 60.
       backend='mappls'   : one Distance-Matrix call (traffic-aware), 21x21 <100-pt cap."""
def coverage_matrix(tt, tau_min=12) -> np.ndarray:   # a_ij = 1 if tt<=tau
```
- **Default haversine** (zero deps, demo-safe). `mappls.py` implements OAuth token (`outpost.mappls.com`, cache 24h) + `distance_matrix` + `isopolygon` + `routing`; behind a `config.USE_MAPPLS` flag. **If admin OK + signup land, flip flag → real traffic-aware times + isochrone coverage + real detours, zero rearchitecture.**
- Cache `artifacts/tt_matrix.npy`.

Definition of done: `get_tt_matrix("haversine")` returns sane 21×21 minutes; `coverage_matrix` non-trivial at τ=12.

---

## 7. Optimization layer  (`optimize.py`)  — Phase 3b, ~3.5h  ← differentiator

### 7.1 Staffing — "how many" (queueing)
```python
def offered_load(lmbda_per_hr, mean_service_hr): return lmbda_per_hr * mean_service_hr   # a = λ/μ
def erlang_c(c, a): ...            # 15-line numpy (PS2_research.md Area R)
def servers_for_target(a, mu, tau_resp_hr, p_target=0.2): ...  # smallest c s.t. P(wait>tau)<=p_target
```
- `λ` = forecast count / shift-hours; `μ = 1/mean_clearance_hr` from **lifelines `WeibullAFTFitter`** (use the **mean**, not median; AFT handles 94% censoring — `event_observed=1` only when `end_datetime` present).
- Output `c_i,t` = required units per corridor×shift → coverage requirement + self-consistent busy fraction `q = a/c`.

### 7.2 Placement — MEXCLP (PuLP), robust + fair
- Candidate sites = 21 corridor centroids; demand `d_i = lambda_upper` (robust, conformal 90th).
- **MEXCLP objective** `max Σ_i d_i Σ_k (1-q)q^{k-1} y_{i,k}` s.t. coverage-count, budget `p`, order (`y_{i,k}<=y_{i,k-1}`), `q` from §7.1.
- **Fairness floor** (linear): `z_i = 1 ∀ i∈VULN` (VULN = bottom-tertile volume ∩ top-tertile betweenness; curated in `config`). Report **Gini of coverage** before/after.
- **Robust knob**: nominal demand (`lambda_point`) vs robust (`lambda_upper`) → report gap = "price of robustness". (Γ-budget dual = optional stretch; box-upper is the 5-day version.)
- **Multi-period**: solve per shift; optional relocation-limit `Σ|x_{j,t+1}-x_{jt}|≤2R`.
- **Baselines for ablation** (via `spopt` where possible): MCLP (q=0), p-median, random, volume-greedy, centroid.

```python
def solve_mexclp(demand, coverage, p, q, vuln_idx=None) -> dict   # {placement, covered, exp_resp_time, gini}
```
Output: per-shift `placement` (corridor→units), `coverage%`, `expected_response_time`, `gini`, baseline comparison → `artifacts/allocation.parquet`.

Definition of done: MEXCLP solves in <5s for 21×21, p sweep 3–15; robust placement covers ≥ nominal on held-out; fairness floor satisfied; beats random/volume-greedy on covered-demand.

---

## 8. Diversion + barricade  (`diversion.py`)  — Phase 4a, ~2.5h

- **Corridor graph** `G` (networkx DiGraph): nodes = centroids; edges = k-NN adjacency (k=3) or manual ORR/arterial topology; weight = `get_tt`.
- For each closure (`requires_road_closure` or user-selected): primary detour `nx.shortest_path(G−closed)`; **k alts** `islice(nx.shortest_simple_paths(...), 3)`; **penalty diversify** (×1.4 used edges, re-run); **filter** sharing ≤ 0.5, stretch ≤ 1.5× (Abraham et al.).
- **Barricade spec JSON** per closure (IRC SP:55): zones `[advance_warning, taper, buffer, work, termination]`, devices `{type_III_barricades, cones, drums, signs, flagmen, night_lanterns}` scaled by `priority`, `basis:"IRC SP:55"`.
- **Signal-preempt list** for high-priority detours (corridors/junctions along route).
- Mappls Routing backend optional for real road detours (same flag).

```python
def plan_diversion(G, closed_corridor, src, dst, k=3) -> {primary, alternates}
def barricade_spec(corridor, priority) -> dict
```
Definition of done: for a closed ORR corridor, returns ≥2 distinct admissible detours + a barricade JSON; renders as PathLayer in dashboard.

---

## 9. Simulation / what-if  (`simulate.py`)  — Phase 4b, ~2.5h  ← "digital twin"

Monte-Carlo discrete-event-lite, the **validation substitute for missing outcome labels**:
- For a horizon (next shift / a replayed day): `N=500` runs. Each run: sample incidents `~ Poisson(lambda_i)` per corridor; for each incident, assign **nearest available unit** by `tt`; track response time, **% covered within τ**, unmet count, unit utilization.
- Compare placements: **optimized vs no-action (current/uniform) vs random vs volume-greedy**.
- Output KPI distributions + deltas (Δ mean response time, Δ % covered) with CIs.

```python
def montecarlo_eval(lmbda, placement, tt, tau, mu, n=500, seed=0) -> {p_covered, mean_resp, unmet, by_run}
```
Definition of done: optimized placement shows **statistically lower mean response time + higher coverage** than no-action across runs; produces the headline "with vs without" demo numbers (clearly labeled *simulated*).

---

## 10. GenAI shift-briefing  (`briefing.py`)  — Phase 6a, ~2h

- **Input** = optimizer JSON (per corridor: forecast, units, expected_response, top risks) + sim KPIs.
- **Claude Haiku 4.5** (`claude-haiku-4-5`) via `anthropic` SDK, **structured output** (orders schema) + short NL summary. System prompt: *"Use ONLY numbers in the JSON. Recommendation for a human officer to approve — never a command."*
- **Guardrails**: ground in JSON only → constrained/structured output → **post-check every corridor/number in the text exists in the source JSON** (regex/set check; regenerate on mismatch) → human Approve/Edit in UI. LLM **phrases**, never **computes**.
- **Template fallback** (jinja): if no `ANTHROPIC_API_KEY`, deterministic briefing from the same JSON → **app never blocks on the API**.
- Cost ≈ $0.003–0.005/briefing (<$0.50/mo) — note on the slide.

Definition of done: given an allocation JSON, returns a grounded plain-language briefing; with API key uses Haiku, without uses template; grounding-check passes.

---

## 11. Dashboard + replay  (`app/precompute.py`, `app/dashboard.py`)  — Phase 5, ~6h  ← the demo

**`precompute.py`** (avoids pydeck live-query lag): for a chosen demo day (and a few budget `p` variants), compute per-(date,shift): forecast risk per corridor, optimized placement, coverage, sim KPIs, briefing → cache `artifacts/frames.pkl` keyed by `(date,shift,p)`.

**`dashboard.py`** (Streamlit + pydeck):
- **Time-cursor replay**: `st.slider` over the demo day's shifts → **index precomputed frames** (NOT live recompute). Optional auto-play.
- **pydeck layers**: `ColumnLayer`/`H3HexagonLayer` corridor risk (height/color = `lambda_upper`), `ScatterplotLayer` placed units, `ArcLayer` unit→corridor assignment, `PathLayer` diversions, `PolygonLayer` isochrone coverage (Mappls Isopolygon or haversine circle).
- **Left rail — action cards**: *"Corridor X: predicted N incidents this shift → stage k units (from Y); covers M corridors; expected response t min"* + the GenAI briefing + **Approve/Edit**.
- **KPI strip**: predicted incidents, **coverage %**, **expected response time**, **with-vs-without delta** (from sim).
- **Controls**: `#units (p)` slider (pick precomputed variant or live re-solve MEXCLP — fast), `τ` radius, **robust on/off**, **Mappls/haversine toggle**, **close-a-corridor** what-if (triggers diversion + sim delta).
- **Failure-proofing**: all data local/cached → runs **offline**; record an MP4 fallback.

Definition of done: replay scrubs smoothly (pre-cached), toggles work, action cards + briefing render, "close corridor" shows a detour + sim delta. **Demo runs with wifi off.**

---

## 12. Module contracts (so pieces compose)

```python
# panel row:    corridor_id, date, shift_id, n_incidents(int), exposure(float), + severity aggs
# features:     X(DataFrame), y(Series int), exposure(Series), meta(corridor_id,date,shift_id)
# forecast out: corridor_id, date, shift_id, lambda_point(float), lambda_upper(float)
# tt:           np.ndarray [21x21] minutes ; coverage np.ndarray[21x21] {0,1}
# staffing:     corridor_id, shift_id, c_required(int), a_offered(float), q(float)
# allocation:   date, shift_id, p, placement{corridor_id:units}, coverage_pct, exp_resp_min, gini
# diversion:    closed_corridor, primary[path], alternates[[path]], barricade(dict), preempt[list]
# sim:          placement_id, p_covered, mean_resp, unmet, by_run[array]
# briefing:     shift_id, orders[list], summary_text, grounded(bool)
```
`run_all.py` chains: `data_prep → features → forecast → travel_time → optimize(+staffing) → diversion → simulate → precompute`. Dashboard reads only `artifacts/`.

---

## 13. Evaluation & validation pack  (`evaluate.py`)  — Phase 6b, ~2h  ← credibility

Produce figures/tables to `outputs/` for the deck:
1. **Forecast**: deviance/MAE/Precision@K/PAI/PEI vs baselines (table) + calibration plot + PICP.
2. **Allocation**: coverage-vs-response-time **Pareto** across `p`; robust-vs-nominal gap; **Gini** before/after fairness.
3. **Simulation**: with-vs-without response-time + coverage distributions.
4. **Face-validity** (no-label): predicted top-K corridors vs **known Bengaluru chokepoints** (Silk Board, Hebbal, KR Puram/Tin Factory, Mahadevapura, Marathahalli, Whitefield, Sarjapur, St John's) → "k of N hit" + map overlay. Cite BMTC-breakdown 4h-ORR standstill as incident→congestion proof.
5. **Ablations**: drop feature groups (calendar/lags/spatial) → skill drops = features load-bearing.
6. **Baseline beats**: placement vs random/volume-greedy/centroid.
7. **Sensitivity**: sweep Γ/τ/p → **site-set Jaccard stability**.

Definition of done: every claim on a slide has a figure in `outputs/`.

---

## 14. Deliverables & packaging  — Phase 7, ~4h

- **README.md**: one-command run (`python run_all.py && streamlit run app/dashboard.py`), architecture diagram, honest scope/limitations.
- **MODEL_CARD.md** + **DATASHEET.md** (from research Area V): intended use = decision-support, assist-not-decide; out-of-scope = individual/junction targeting; metrics; caveats; DPDP note (§17 exemption for BTP, §8 security still applies; corridor-not-person targeting).
- **requirements.txt** (pinned).
- **Demo video** (≤3 min): pitch-video (why) + tech-video (how); follow the 60–90s demo script in `PS2_research.md` Part B Area M; upload + make public; test in incognito.
- **Pitch deck** (6–7 slides): outline in `PS2_research.md` Part B Area M (hook → gap-vs-ASTraM → solution diagram → live demo → real-world viability → impact+honesty → roadmap/ask). Backup slides: criteria map, metrics, cost, scale.
- **Submission**: GitHub repo (public) + video link + PPT; **confirm Mappls API permission with admin in writing; screenshot for appendix**.

---

## 15. Timeline, critical path, parallelization, cut order

**Total ≈ 30–32h of build.** Critical path (must be serial): `setup → data_prep → features → forecast → optimize → precompute → dashboard`. Add-ons hang off `forecast/optimize` and can be built in parallel if ≥2 people.

| Phase | Task | Hours | Depends on |
|---|---|---|---|
| 0 | Env + install | 0.5 | — |
| 1 | data_prep + features | 3.0 | 0 |
| 2 | forecast + backtest + conformal | 4.0 | 1 |
| 3 | travel_time + optimize (MEXCLP+Erlang+robust+fair) | 5.0 | 1 (2 for demand) |
| 4 | diversion+barricade (2.5) ‖ simulate (2.5) | 5.0 | 3 |
| 5 | precompute + dashboard + replay | 6.0 | 2,3,4 |
| 6 | GenAI briefing (2) ‖ evaluate+figures (2) | 4.0 | 3,(5 for briefing input) |
| 7 | README + model card + video + deck | 4.0 | 5,6 |

**If solo & behind — cut order (drop from the bottom, keep the spine):**
1. Γ-budget robust → keep simple box-upper demand (still "robust").
2. Multi-period relocation → single-shift placement.
3. GenAI → template-only briefing (no API).
4. Replay animation → pydeck **static** per-shift view (keep slider as selector).
5. Diversion alternates → primary detour only.
6. Optuna tuning → fixed good params.
**Never cut:** forecast (beating baselines) + MEXCLP placement + one strong dashboard view + the with-vs-without sim number + honesty slide. That is the minimum winning demo.

---

## 16. How each piece maps to the published judging criteria
- **Innovation**: predict-then-optimize pre-positioning + conformal-robust + queueing "how many" + GenAI briefing (vs the field's dashboards/CCTV/reroute clones).
- **Real-world viability / impact**: runs on existing ASTraM feed, zero new hardware, Mappls partner integration, corridor-level deployable, replicable to any Indian city; with-vs-without response-time delta.
- **Prototype clarity**: one operator screen — risk map → action card → approve.
- **Scalability**: H3/LightGBM/PuLP all CPU, city-scale; config-driven.
- **Robustness**: conformal upper-bound demand + sensitivity/stability + honest limitations.

---

## 17. Risks & mitigations (build-time)
| Risk | Mitigation |
|---|---|
| Mappls signup/permission slips | Haversine default already wired; flag-flip later. Don't block on it. |
| pydeck replay janky | Pre-compute frames → slider indexes; MP4 fallback. |
| MAPIE v1 API shape / Halfin-Whitt β | Verify in a 10-min scratch cell before wiring. |
| Conformal unstable on sparse corridors | Fallback `SplitConformalRegressor` on Poisson point model. |
| AFT mean ill-defined (heavy censoring) | Use fitted-dist mean; cap; sensitivity-sweep service time. |
| PuLP infeasible (fairness floor + small p) | Soften floor to coverage-fraction or raise p; report trade-off. |
| Time crunch | Follow Section 15 cut order; spine first. |
| Over-claiming | Honesty slide + DO-NOT-CLAIM list (forecast risk not delay; simulated not measured; assist-not-decide). |

---

### Start command
`Phase 0 → Phase 1`. First file to write: `src/config.py` (shifts, paths, params, VULN list, `USE_MAPPLS=False`), then `src/data_prep.py`.
