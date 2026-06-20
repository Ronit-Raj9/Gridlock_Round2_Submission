# Datasheet — ASTraM Incident Log (as used by Praharī)

Format follows Gebru et al., *Datasheets for Datasets* (2018,
[arXiv:1803.09010](https://arxiv.org/abs/1803.09010)). This datasheet documents
the dataset **as consumed by Praharī**: the anonymized ASTraM traffic-incident
event log, and the corridor × shift **panel** derived from it.

---

## 1. Motivation

* **Why created:** the raw log is an operational ASTraM traffic-incident feed for
  Bengaluru. Praharī aggregates it into a corridor × shift count panel to learn
  *where incidents cluster* so response units can be pre-positioned.
* **For Praharī's task** the dataset is used to build a **count panel** (incidents
  per corridor per 8-hour shift), not to model any individual.

---

## 2. Composition

* **Raw log:** ~8,173 incident rows × 46 columns, Bengaluru, **2023-11-09 →
  2024-04-08** (~5 months).
* **Derived panel** (`artifacts/panel.parquet`): **9,576 rows** = **21 corridors ×
  152 days × 3 shifts**. Columns: `corridor_id, date, shift_id, n_incidents,
  exposure, n_road_closure, n_priority_high, breakdown_share, dominant_cause`.
* **Spatial unit:** **corridor** = a named arterial / Outer-Ring-Road segment
  (e.g. Mysore Road, Tumkur Road, ORR East, Bellary Road). 21 corridors; the
  corridor set is **stable** across months (Jaccard ≈ 0.83). Centroids
  (lat/lon), zone and host police-station are in `artifacts/corridors.csv`.
* **Temporal unit:** 3 × 8-hour shifts/day (S1 06–14, S2 14–22, S3 22–06 IST).
* **Dominant incident type:** ~**60 % vehicle breakdowns**; planned-event-like
  rows are only ~**2.4 %**.
* **What it does NOT contain:** **no speed, flow, queue, or travel-time / delay
  measure; no action-taken label; no per-incident outcome/effectiveness label.**
  A response-optimization-ready dataset would pair each event with (a) the action
  taken and (b) a measured traffic outcome — this log has **neither**.
* **Labels:** none for the supervised target in the usual sense; the model target
  is the **observed incident count** per cell (a proxy for risk).

---

## 3. Collection process

* **Source:** operational ASTraM incident reporting (officer / system logged
  events). Provided to the team **already anonymized** for the hackathon.
* **Sampling / bias:** events enter the log only when reported, so the data
  reflects **reporting behaviour**, not ground-truth incident occurrence. A clear
  **"Monday-dip"** (systematic under-reporting on Mondays, Mon ≈ 0.53× the
  reference day) is present — a **missing-not-at-random reporting artifact**, not a
  real safety pattern.

---

## 4. Preprocessing / cleaning / labelling

* **Anonymization:** performed upstream; Praharī additionally **drops raw
  personal / vehicle identifiers** and works only with aggregate corridor counts
  (data minimization).
* **Spatial snap:** `Non-corridor` rows optionally mapped to the nearest named
  corridor centroid; near-duplicate events collapsed within a 10-minute window.
* **Reporting-bias correction:** per-day-of-week exposure ratio `r_dow`
  estimated; `log(r_dow)` used as a Poisson **offset** (LightGBM per-row
  `init_score`); the model **forecasts at exposure = 1** to recover a
  full-reporting-equivalent incident rate.
* **Feature engineering:** strictly **past-only** (≤ previous shift), leakage-free;
  cyclical/calendar/lag/rolling/spatial/severity groups (toggleable registry).
  **Post-event fields are banned as model inputs.**
* **Known chokepoint list** (Silk Board, Hebbal, KR Puram, …) is used **only** for
  external **face-validity** (cite-only reference points), **never ingested as a
  model input.**

---

## 5. Uses

* **Used for:** corridor × shift incident-risk forecasting → unit pre-positioning,
  staffing, diversion/barricade planning (decision-support).
* **Should NOT be used for:** anything requiring **speed / delay / congestion**
  ground truth (absent); **individual-level** inference (prohibited); **junction
  /sub-corridor** targeting (below the data's resolution); **planned-event**
  modelling (too sparse, no labels → rule-based playbook instead);
  **daily-precise** prediction (weak serial dependence).
* **Impact of composition on use:** because the signal is breakdown-dominated,
  the highest-risk corridors are long arterials rather than only the
  congestion-famous junctions — correct for an *incident*-risk task, but a caveat
  when comparing to "worst traffic junction" intuition.

---

## 6. Distribution & access

* **Hackathon-internal**, anonymized. Not for redistribution. Path resolved via
  `src/config.py` (`data/…anonymized….csv`).

---

## 7. Maintenance

* **Cadence:** the live system would ingest the ongoing ASTraM feed and **retrain
  monthly + drift-gated** (not daily); each artifact versioned.
* **Drift monitoring:** **data / prediction** drift via PSI/KS/Chi²/Wasserstein
  (e.g. Evidently) is feasible; **concept drift is unmeasurable without outcome
  labels and is therefore not claimed.**

---

## 8. Legal / privacy

See `MODEL_CARD.md §7`: **DPDP Act 2023 §17(1)(c)** law-enforcement exemption may
apply to BTP, **but §8(1)/§8(5) security and breach-notification duties still
apply.** Praharī adds data minimization, purpose limitation, retention policy,
encryption + RBAC + audit logging, no automated decisions on individuals, and
**corridor-not-person targeting** as the core structural privacy control.
