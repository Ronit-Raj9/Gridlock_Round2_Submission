# Model Card — Praharī Incident-Risk Forecaster

Format follows Mitchell et al., *Model Cards for Model Reporting* (2019,
[arXiv:1810.03677](https://arxiv.org/abs/1810.03677)). This card covers the
**LEARNED** component only — the LightGBM corridor × shift incident-intensity
forecaster that writes `artifacts/forecast.parquet`. The downstream optimization,
diversion and barricade layers are **rule/optimization-based, not learned**, and
are described in the README and `DATASHEET.md`.

---

## 1. Model details

* **Developers:** Praharī hackathon team (Theme 2, Bengaluru traffic).
* **Date / version:** 2026-06; v1 (hackathon prototype).
* **Model type:** Gradient-boosted decision trees (LightGBM) for **count
  regression**, objective `poisson` (selected by walk-forward; `tweedie`
  evaluated as alternative). Per-row reporting-exposure offset
  (`init_score = log(r_dow)`) to correct the Monday under-reporting artifact;
  forecast emitted at exposure = 1.
* **Uncertainty:** split-conformal upper bound (`lambda_upper`) gives a robust
  demand estimate for the optimizer; calibrated to ~90 % nominal coverage.
* **Inputs (features), strictly past-only / leakage-free:** cyclical time
  (hour/dow/month/doy), calendar/holiday (Indian-Karnataka holidays +
  endogenous anomaly-day flag), per-corridor lags, rolling/EWMA windows,
  spatial-lag (neighbour/zone), and endogenous severity proxies. **Post-event
  fields are banned as inputs.**
* **Output:** `lambda_point` (expected incident count) and `lambda_upper`
  (robust upper bound) per `(corridor_id, date, shift_id)`.
* **License / framework:** LightGBM (MIT), scikit-learn (BSD), pinned in
  `requirements.txt`.

---

## 2. Intended use

* **Primary intended use:** **decision-support** for traffic-police shift planning
  — rank corridors by incident risk per shift so commanders can **pre-position**
  response units, plan staffing, and prepare diversion/barricade playbooks.
* **Primary intended users:** Bengaluru Traffic Police control-room operators and
  shift commanders.
* **Operating mode:** **assist, not decide.** Every recommendation is surfaced for
  a human to **Approve / Edit**; the system never auto-dispatches.
* **Decision unit:** **corridor × 8-hour shift.** This is the spatial/temporal
  resolution at which the data is stable (corridor set Jaccard ≈ 0.83 across
  months).

---

## 3. Out-of-scope / prohibited uses

* **No targeting of individuals.** The model consumes aggregate corridor counts;
  it must not be used to profile, track, or make decisions about identifiable
  people or vehicles.
* **No junction-level or sub-corridor targeting.** Outputs are corridor-level;
  finer geographic targeting is unsupported and would exceed the data's
  resolution.
* **No automated enforcement or dispatch.** Human-in-the-loop is mandatory.
* **Not a congestion / delay / travel-time predictor.** It predicts **incident
  risk**, not flow. Do not present its outputs as measured congestion relief.
* **Not a planned-event model.** Planned events are ~2.4 % of the log with no
  outcome labels; that path is a separate rule-based playbook.

---

## 4. Metrics

Reporting uses count-appropriate metrics (NOT classification F1, which is
inappropriate for a rate forecast).

| metric | meaning | this model (walk-forward, held-out) |
|---|---|---|
| **Poisson deviance** (primary) | count-likelihood error, lower better | **1.087** |
| MAE / RMSE | point error | 0.66 / 1.02 |
| **Precision@5** | fraction of top-5 predicted corridors with ≥1 incident | **0.624** |
| **PAI** | Prediction Accuracy Index for top-K (>1 = better than chance) | **1.97** |
| **PEI** | PAI relative to the oracle ranking (0–1) | 0.62 |
| **PICP @ 0.90** | interval coverage of `lambda_upper` band | **0.917** |

* **Evaluation protocol:** expanding-window **walk-forward** backtest (5 folds,
  8,001 held-out test rows); per-block top-K metrics; all metrics from the single
  shared `src/metrics.py` (zero train/eval drift).
* **Baselines beaten:** seasonal-naive, historical-mean, uniform — on **both**
  Poisson deviance and Precision@5.

---

## 5. Evaluation data & quantitative analyses

* **Dataset:** anonymized ASTraM incident log, Bengaluru, 2023-11-09 →
  2024-04-08, aggregated to 21 corridors × 152 days × 3 shifts (9,576 cells).
* **Face-validity (no labels):** predicted top-5 corridors = **5/5** of the top-5
  by *actual* incident totals; geographic match to famous chokepoints = **1/4**
  host corridors at top-5, **3/4** at top-10 (`outputs/face_validity_*`).
* **Ablations:** `rolling`, `spatial`, `severity` feature groups are load-bearing
  (positive Poisson-deviance increase on removal); model robust to
  calendar/cyclical removal (`outputs/ablation_table.csv`).
* **Calibration:** decile-binned predicted vs observed rate
  (`outputs/forecast_calibration.png`).

---

## 6. Ethical considerations, risks & mitigations

| risk | mitigation |
|---|---|
| **Runaway feedback** (police sent where data exists → more reports there) | corridor-level aggregation; reporting-exposure offset; human-in-loop; monitor drift; do **not** feed enforcement outcomes back as labels |
| **Reporting bias** (Monday-dip = under-reporting, MNAR) | Poisson exposure offset, forecast at exposure = 1 |
| **Over-claiming** | honest scope: incident risk ≠ delay; analytical sim ≠ measured; assist-not-decide |
| **Equity** | soft fairness floor on vulnerable corridors (bottom-tertile volume ∩ top-tertile betweenness); coverage Gini reported (0.24) |
| **Privacy** | **corridor-not-person targeting** as a structural control; data minimization (counts only, raw IDs dropped) |
| **Concept drift** (unmeasurable without labels) | not claimed; data/prediction drift via PSI/KS monitoring on roadmap; monthly + drift-gated retrain cadence |

---

## 7. Legal / privacy — DPDP Act 2023 (India)

The Digital Personal Data Protection Act, 2023
([MeitY PDF](https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf)):

* **§17(1)(c)** provides a **law-enforcement / crime-prevention exemption** that
  can apply to a state traffic-police deployment.
* **However, §8(1) and §8(5) security-safeguard and breach-notification duties
  STILL apply** — the exemption is **not** a blanket waiver. The system must
  still protect the data and report breaches.
* **Praharī's self-imposed controls** (defence-in-depth, beyond the exemption):
  * data **minimization** — corridor counts only; raw personal/vehicle IDs
    dropped at ingest;
  * **purpose limitation** + a stated **retention policy**;
  * **encryption + RBAC + audit logging** for any deployment;
  * **no automated decisions about individuals** (human-in-loop gate);
  * **corridor-not-person targeting** as the core structural privacy control.

---

## 8. Caveats & recommendations

* Treat outputs as a **prioritization aid**, not ground truth; commanders override.
* Re-train **monthly + drift-gated**, not daily; version every artifact.
* Before any production use: confirm data-sharing/legal basis with BTP in writing;
  if Mappls routing is enabled, confirm API permission in writing.
* The card will need re-evaluation if the corridor definition, data source, or
  decision resolution changes.
