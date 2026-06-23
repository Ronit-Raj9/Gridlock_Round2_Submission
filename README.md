# Praharī (प्रहरी) — AI Deployment Brain for Bengaluru Traffic Police

> **Gridlock Hackathon 2.0 — Round 2 · Theme 2: Event-Driven Congestion (Planned & Unplanned)**
> Bengaluru Traffic Police × Flipkart. Team **notGRPO**, IIIT Gwalior.
> **Live demo:** https://thisisprahari.vercel.app

Praharī is the **predictive + prescriptive deployment layer on top of ASTraM**. It
forecasts *where incidents will cluster* (corridor × shift), then prescribes how to
**pre-position response units, staff them, and divert + barricade** around a closure —
**3 hours before the jam**, voice-first, in Kannada/English/Hindi, with a human approving
every action.

> **Assist, not decide.** Every output is a recommendation a human officer approves or
> edits. Praharī predicts **incident risk, not measured delay**, and targets **corridors,
> never individuals**.

---

## 1. The problem

- Bengaluru = **3rd-slowest city on Earth** (TomTom 2025, 16.6 km/h rush) → **₹20,000 cr/yr** congestion loss (TQI, Oct 2024).
- Traffic police **~54% manpower short** (1:700 vs benchmark).
- **ASTraM is reactive** — 15-min alerts *after* a jam forms. No forward forecast → deployment is gut + roster + reaction.
- Bandobast force = *"as per local requirement"* (a guess). The **RCB stampede (4 Jun 2025, 11 dead)** — no tool existed to forecast the surge and pre-position the force.

Praharī is that tool.

---

## 2. What it does — `LEARNED → PRESCRIBED → VALIDATE → ACT`

```
ASTraM incident feed
        │
   LEARNED      forecast incident intensity per corridor × shift   (LightGBM-Poisson + conformal)
        │  ── forecast.parquet (the single contract) ──
   PRESCRIBED   place units (MCLP) · staff (Erlang-C) · divert (k-SP) · barricade (IRC SP:55)
        │
   VALIDATE     coverage % + response-time, with-vs-without        (Larson 2-level sim)
        │
   ACT          officer approves / edits — audited, voice or tap
```

Everything downstream reads only `forecast.parquet`, so the model re-tunes without touching the rest.

---

## 3. Results (shipped, walk-forward held-out)

**Forecast** (5 folds, 8,001 held-out rows — `ml/artifacts/metrics.json`):

| metric | Praharī | seasonal-naive | hist-mean | uniform |
|---|---|---|---|---|
| Poisson deviance ↓ | **1.0907** | 1.758 | 1.136 | 1.621 |
| Precision@5 ↑ | **0.624** | 0.588 | 0.619 | 0.376 |
| PAI / PEI | **1.97 / 0.62** | — | — | — |
| PICP @ 0.90 | **0.918** | — | — | — |
| Calibration slope | **0.994** (fixed from 1.377) | — | — | — |

**Beats all three baselines** on both Poisson deviance and Precision@5.

**Deployment** — MCLP + Erlang-C, p=8 units (`ml/artifacts/allocation_summary.json`):

| | coverage % | exp. response (min) |
|---|---|---|
| **Praharī (MCLP, robust+severity-fused)** | **92.09** | **6.63** |
| no-action baseline | 48.07 | 10.81 |

Coverage **Gini 0.239** (equity floor on vulnerable corridors honoured).
Severity classifier **F1-macro 0.717**. Clearance CV L1/MAE **52.3 min** (honest post-event 105.65 min, surfaced as a lesson).

---

## 4. Core ML

**Data processing** (`ml/src/data_prep.py`) — 8,173 raw ASTraM events → IST parse → dedup
(exact + near-dup 10 min) → snap 21 named corridors (BallTree haversine) → 3×8h shift bins
(night wraps to start day) → complete **0-filled panel** (21 × 152 days × 3 shifts) →
**reporting-exposure offset** (Monday-dip correction, used as log-offset not a feature).

**Feature engineering** (`ml/src/features.py`) — 8 toggleable, **leakage-safe** groups
(`groupby(corridor).shift(1)` before any rolling) + native LightGBM categoricals:
`cyclical · calendar (holidays + anomaly-day) · lags · rolling (+ causal base-rate) ·
spatial (k-NN neighbor/zone/city) · severity · bilingual text · static (betweenness, dist-to-bottleneck)`.

**Model** (`ml/src/models.py`, `forecast.py`) — LightGBM **Poisson** (`num_leaves 31, lr 0.03,
L2 1.0, n_est 2000, early-stop 100`), `init_score=log(exposure)`, blend `0.6·LGBM + 0.4·causal
base-rate`, **isotonic recalibration**, **MAPIE conformal** (90%, 3 quantile LGBMs) → `λ_upper`
= robust demand. Validation = **expanding-window walk-forward** (`splits.py`).

**Optimization / OR** — MCLP placement (PuLP/HiGHS, severity-fused, soft Gini equity floor) ·
Erlang-C staffing (`P(wait>τ)≤0.2`) · Larson 2-level response sim · WeibullAFT RMST service-time ·
LightGBM log1p clearance · Hawkes cascade flag · k-shortest-path diversion + IRC SP:55 barricade BoM.

---

## 5. Live, voice-native product

- **Live real-event replay** — 8,173 real events stream at their real timestamps; auto-play
  1×/4×/16× + scrub; risk heats *ahead* of incidents; 3 alert triggers; **predicted-vs-actual hit-rate** chip.
- **Whole-site voice control** — **26 commands**, Kannada/English/Hindi (Sarvam Saaras v3 + Bulbul v3),
  **HITL confirm on every mutation**, grounded-by-construction.
- **AI copilot** — LiteLLM gateway (Claude Opus 4.8 / Sonnet 4.6 / Haiku 4.5 + Gemini), Pydantic-AI
  agents + MCP tools, pgvector RAG with enforced citations.
- **Trust** — hash-chain audit (RTI/court-ready) · per-rec confidence + override-with-reason ·
  predicts roads not persons · DPDP Act 2023 compliant.

All live integrations are **env flags, default OFF, graceful fallback** → the contest build runs **100% offline**.

---

## 6. Architecture

```
ml/ (offline)  → run_all.py → 16 artifacts
      │
backend/ (FastAPI, 70+ routes, ~230 tests) → AppCtx loads artifacts once at lifespan
      │   REST + SSE + /voice/* (Sarvam STT→intent→command[]→TTS) + hash-chain audit
      │
frontend/ (Next.js 16, 25 pages) → deck.gl + MapLibre · Zustand · TanStack Query
                                    VoiceOrb (global, HITL) + live replay clock
```

See `docs/FINAL_INTEGRATION_PLAN.md` and `public/ppt/architecture.svg` for the full diagram.

---

## 7. Tech stack

- **Frontend** — Next.js 16 · React 19 · TypeScript · deck.gl 9.3 · MapLibre GL 5.24 · Zustand 5 · TanStack Query 5 · Tailwind 4
- **Backend** — FastAPI · Uvicorn · Pydantic v2 · sse-starlette · orjson · httpx
- **ML / OR** — LightGBM · MAPIE · PuLP / HiGHS · lifelines (WeibullAFT) · NetworkX · scikit-learn · pandas / numpy / pyarrow
- **AI-native** — LiteLLM · Claude (Opus 4.8 / Sonnet 4.6 / Haiku 4.5) · Gemini · Pydantic-AI · MCP · pgvector RAG · Sarvam (Saaras + Bulbul v3)
- **Data / infra** *(production path, flag-on)* — PostgreSQL 17 + PostGIS + TimescaleDB + pgvector · Valkey · Docker · nginx · AWS ap-south-1 → MeghRaj/NIC

---

## 8. Repository layout

```
Round_2/
├── ml/                 # model + OR core
│   ├── src/            # data_prep, features, models, forecast, optimize, simulate,
│   │                   # diversion, severity, clearance_model, post_event, metrics, splits …
│   ├── artifacts/      # forecast.parquet, allocation.parquet, frames.pkl, metrics.json, model.pkl …
│   ├── outputs/        # evaluation figures (.png) + tables (.csv)
│   └── run_all.py      # one-command pipeline
├── backend/            # FastAPI: routers/ services/ schemas/ ai/ voice/ core/ data/ tests/
├── frontend/           # Next.js 16 app (app/ components/ hooks/ lib/ stores/)
├── docs/               # README · MODEL_CARD · DATASHEET · FINAL_INTEGRATION_PLAN · VOICE · FEATURE_ROADMAP …
└── public/ppt/         # pitch deck (index.html, Prahari_Deck.pptx/pdf, architecture.svg)
```

---

## 9. Run it

```bash
# ML pipeline: raw CSV → forecast → placement/staffing → diversion → severity → clearance → frames
python ml/run_all.py

# Backend (FastAPI) — serves ml/artifacts/*
uvicorn backend.main:app --reload --port 8000        # docs at /docs

# Frontend (Next.js)
cd frontend && pnpm install && pnpm dev               # http://localhost:3000
```

Optional live features via env flags (all default OFF, graceful fallback):
`PRAHARI_ENABLE_VOICE` (+ `SARVAM_API_KEY`) · `PRAHARI_ENABLE_LLM` (+ provider key) ·
`PRAHARI_ENABLE_VALKEY` · `PRAHARI_ENABLE_DB` · `PRAHARI_ENABLE_MAPPLS`.

---

## 10. Scope & honesty

**Is:** a corridor × shift incident-risk forecaster that beats baselines, plus an optimization +
rules layer that turns risk into pre-positioning, staffing, diversion and barricade recommendations.
Decision-support — human in the loop.

**Is not:** a measured congestion/delay/travel-time predictor (the data has **no speed/flow/outcome
labels**, so simulation numbers are *analytical*, not field-measured); it never targets individuals or
sub-corridor junctions; it does **not** claim a learned "optimal manpower" — that's the **PRESCRIBED**
(OR) layer, kept honestly separate from the **LEARNED** (forecast) layer.

Governance, intended use and DPDP position: `docs/MODEL_CARD.md`. Data provenance & quirks: `docs/DATASHEET.md`.

---

## 11. Team — notGRPO · IIIT Gwalior

| | |
|---|---|
| **Ronit Raj** — Team Leader | dev.ronitraj@gmail.com |
| Khushi Singh | Member |
| Vibhor Kumar | Member |
| Jaipreeth Tiruvaipati | Member |

---

*B-ATCS moves vehicles. ASTraM sees the city. **Praharī decides who goes where — before the jam.***
