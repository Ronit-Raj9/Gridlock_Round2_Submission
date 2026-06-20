# PS2 Research Report — Event / Incident-Driven Congestion (Bengaluru "Gridlock" Hackathon)

> Compiled from 5 parallel deep-web-research agents covering Topic Areas A–L of `PS2_research_prompt.md`. Every link below was surfaced by an agent via live web search/fetch; gated/unverified items are flagged. Grounded in our own EDA reality (ASTraM incident log, ~60% vehicle_breakdown, no action/outcome labels, corridor is the stable spatial unit). **Read the FINAL SYNTHESIS first if short on time.**

---

## FINAL SYNTHESIS (read this first)

### The thesis to sell judges
**Learned spatio-temporal incident-intensity (per corridor × time-bin) → predict-then-optimize pre-positioning of response units (MCLP→MEXCLP) → lightweight digital-twin what-if → control-room dashboard with action cards.** Honest split: *forecast is LEARNED; placement/diversion is PRESCRIBED & simulated, never a learned "optimal manpower" label.* This is exactly the **AI-for-Emergency-Response** pipeline (Mukhopadhyay et al. 2023, arXiv 2306.10068) and the **predict-then-optimize / prescriptive-analytics** paradigm (Transp Res Part E 2022) — both give you citable cover.

### Top-10 must-use resources (ranked)
1. **spopt (PySAL)** — ready MCLP/LSCP/p-median/p-center on PuLP+CBC, BSD-3, maintained (v0.7.0, 2025-07). Primary optimizer. https://pysal.org/spopt/ · https://pysal.org/spopt/notebooks/mclp.html
2. **MEXCLP (Daskin 1983)** — expected-coverage w/ busy-fraction q; **your differentiator** (hand-code in PuLP). https://pubsonline.informs.org/doi/10.1287/trsc.17.1.48
3. **LightGBM `objective='poisson'`/`tweedie`** — core count forecaster. https://lightgbm.readthedocs.io/en/latest/Parameters.html
4. **statsmodels `ZeroInflatedNegativeBinomialP` / `NegativeBinomial`** — interpretable count baseline (handles over-dispersion + zeros). https://www.statsmodels.org/stable/generated/statsmodels.discrete.count_model.ZeroInflatedNegativeBinomialP.html
5. **lifelines `WeibullAFTFitter`** — survival/AFT for the 94%-censored duration field. https://lifelines.readthedocs.io/en/latest/fitters/regression/WeibullAFTFitter.html
6. **AI for Emergency Response survey** (Mukhopadhyay/Vorobeychik 2023) — the exact no-label forecast→allocate→simulate template. https://arxiv.org/pdf/2306.10068
7. **GRAND-VISION** (ICAPS 2021, Singapore Police) — real forecast→MIP-deployment precedent; mirror its 3-stage skeleton. https://ojs.aaai.org/index.php/ICAPS/article/view/15992
8. **Optimal Fleet Allocation of Freeway Service Patrols** (Yin 2006) — breakdown-unit ≅ FSP tow-truck; the perfect real-world analog. https://www.safehighways.org/wp-content/uploads/2011/05/Tow-Truck-Placement-2006.pdf
9. **esda Getis-Ord Gi\*** (PySAL) — statistically significant hot corridors (matches stable-corridor Jaccard 0.83). https://pysal.org/esda/
10. **sklearn Poisson example** (deviance + calibration + Gini) **+ crime-hotspot PAI/PEI** (2006.00272) — your evaluation metrics. https://scikit-learn.org/stable/auto_examples/linear_model/plot_poisson_regression_non_normal_loss.html · https://arxiv.org/pdf/2006.00272

Runners-up: **Streamlit + pydeck** (product) · **FHWA PSE Handbook** (planned-event playbook) · **PredPol runaway-feedback critique** 1706.09847 (bias guardrail) · **Hawkes M25** 2004.14194 (secondary-incident story) · **MoveHack Bengaluru accident-hotspot repo** (the India prior-art baseline to beat).

### Recommended end-to-end architecture (5-day-safe, dataset-only)
| Layer | Build | Libs | Notes |
|---|---|---|---|
| **LEARNED — forecast** | Incident **count per corridor × time-bin** via **LightGBM Poisson/Tweedie**; interpretable baseline **statsmodels ZINB/NB**; optional **hierarchical partial pooling** (pymc) for sparse corridors | pandas, geopandas, h3, lightgbm, statsmodels | Aggregate to time-bins (daily acf weak → no daily-precise claims). Features: hour, dow, month, lags, rolling, corridor, zone, cause-group, `requires_road_closure`, `priority`. **Post-event fields banned as inputs.** |
| **LEARNED — support** | **Getis-Ord Gi\*** + LISA (significant hotspots, descriptive) · **ST-DBSCAN/HDBSCAN** (space-time bursts) · **WeibullAFTFitter** censored clearance-time → feeds coverage radius / busy-fraction · optional **Hawkes** secondary-incident flag | esda/libpysal, st-dbscan/hdbscan, lifelines, hawkeslib/tick | Keep descriptive layer rhetorically separate from forecasting. Hawkes optional (install risk). |
| **PRESCRIBED — optimize** | **MEXCLP** (hand-coded PuLP, busy-fraction q) = differentiator; **MCLP & p-median** via **spopt** = baselines/ablation; optional greedy **DMEXCLP** dynamic redeploy | spopt, PuLP+CBC | Cost matrix = haversine between corridor centroids × assumed speed (**NeedsExtData=N**). Real road times = optional flag, default OFF. |
| **VALIDATION — what-if** | **numpy Monte-Carlo** coverage/response-time sim (Poisson arrivals from forecast) vs naive/current placement = **primary**; **SUMO meso + TraCI** one-corridor closure/diversion = stretch; **BPR closed-form** + **osmnx betweenness** = lightweight proxies | numpy, (sumo/traci, osmnx — optional, OSM caveat) | Frame as "lightweight digital twin" (DiTAT 2025). SUMO = future-work if time short. |
| **PRODUCT — dashboard** | **Streamlit + pydeck** (H3HexagonLayer risk surface, ScatterplotLayer staged units, ArcLayer unit→incident); ranked **action cards**; KPI strip (predicted incidents, coverage %, expected response-time before/after); **#units slider re-solves MCLP/MEXCLP live** | streamlit, pydeck, plotly, folium (fallback) | Mirror Snap4City control-room UX; position atop Bengaluru CoSiCoSt/C-DAC command centre. |

### Evaluation plan WITHOUT action/outcome labels (the make-or-break)
- **Forecast (LEARNED) — strict time-split walk-forward** (skforecast / expanding window, never random): **`mean_poisson_deviance` PRIMARY** (proper score, survives heavy zeros), + MAE/RMSE, + calibration-by-bin, + Lorenz/Gini ranking. **Spatial top-K:** Hit-Rate, **Precision@K / HR@K**, **NDCG@K**, **PAI=(n/N)/(a/A)**, **PEI=PAI/PAI\*** (crime-hotspot lit). Beat seasonal-naive + uniform baselines.
- **Allocation (PRESCRIBED) — no outcomes needed:** % forecasted-demand covered within τ, demand-weighted coverage, **expected response time**, MEXCLP expected (busy-adjusted) coverage, and a **coverage-vs-response-time Pareto** across #units.
- **System:** simulated KPI deltas (Δ travel time / Δ delay / Δ queue) vs **no-action** baseline (Monte-Carlo or SUMO). These are *simulated*, not *measured* — say so.
- **OPE is formally inapplicable** — cite: Open Bandit Pipeline schema (needs context/action/propensity/reward), ICML'17 1703.06180, DR 2404.01830. ASTraM has no logged actions/propensities/rewards.

### Novelty wedges (tie each to a cited gap)
1. **MEXCLP busy-fraction pre-positioning of breakdown-response units** driven by forecasted corridor intensity — the FSP analog (Yin 2006) done with *expected* coverage; most teams stop at descriptive maps.
2. **Rigorous no-label evaluation** (Poisson deviance + PAI/PEI + sim) **with an explicit OPE-inapplicability defense** — credibility wedge for a domain jury.
3. **"Lightweight digital twin" what-if slider** that re-solves the optimizer live + **operator action cards** ("Corridor X: 3 predicted breakdowns next 2h → stage Unit 4; covers 5 corridors; ETA 6 min") (DiTAT 2025, Snap4City).
4. **Bias guardrail** — frame outputs as operational aid, cite PredPol runaway-feedback (1706.09847); judges reward ethics awareness.
5. **Beat the known India prior art** — MoveHack Bengaluru accident-hotspot repo (k-means, descriptive only) → you add learned temporal intensity + prescriptive placement.
6. (Theme bonus) **Green-corridor / VIP-movement planner** + **FHWA-style rule-based playbook** for the tiny planned-event slice (uses `requires_road_closure`/`priority`), plus optional **Hawkes secondary-incident** flag.

### DO-NOT-CLAIM list
- ❌ "Model **learned optimal manpower/diversion**" — no action labels exist.
- ❌ "We **reduced/measured X% congestion or delay**" — no speed/flow/queue data; sim deltas are *simulated*, not measured.
- ❌ Precise **daily** incident forecasts — daily acf weak (0.27); forecast aggregate/per-corridor only.
- ❌ **Junction-level** targeting — unstable (Jaccard 0.17) + 69% null.
- ❌ Any **external dataset as model input** (OSM/Mappls/TomTom/US-Accidents) → disqualification; geometry/citation/future-work only.
- ❌ **OPE / off-policy** performance claims.
- ❌ Treating `priority` as **measured severity** — it's location-driven (Cramér's V ≈ 0.70 with corridor).

### Risk register
| Risk | Mitigation |
|---|---|
| `tick` C++ install fails on Py3.9+ (issues #182/#282/#487) | Verify Day 1; fallback `hawkeslib` or skip Hawkes (LightGBM core unaffected) |
| SUMO eats the week (OSM import + calibration) | Monte-Carlo sim is primary; SUMO meso single-corridor = stretch only |
| ST-GNN overfits ~8k sparse points | Don't use; cite STG4Traffic as SOTA-deliberately-skipped |
| External-data disqualification | Train on ASTraM only; OSM = geometry/distance/viz, confirm with organizers |
| MEXCLP needs busy-fraction q + service time (not in data) | q ≈ rate×mean_service_time; assume + sensitivity-sweep; flag [UNVERIFIED] |
| Duration 94% censored → wide CIs | Use WeibullAFTFitter with right-censoring; report uncertainty honestly |
| Enforcement/reporting feedback bias | State PredPol-style caveat; aid not enforcement targeting |

### Data/feature gaps to unlock the full theme (future work — cannot add now)
Actual manpower deployed (count/roles) · barricade type/count + diversion route taken · traffic speed/volume/queue before–during–after · incident clearance & response-vehicle arrival time · event size/crowd estimate + venue capacity · event-permit metadata + scheduled start/end · per-response outcome/effectiveness label. **A response-optimization-ready dataset must pair each event with (a) the action taken and (b) a measured traffic outcome — this log has neither.**

### 5-day kill-list (do NOT attempt)
`tick` heavy install · SUMO/TraCI as core · ST-GNNs (DCRNN/STGCN/GraphWaveNet) · Kafka/Spark streaming · FastAPI+React split · bi-level FSP equilibrium · GA/metaheuristics (CBC solves small instances fine) · stochastic programming.

---

## AREA A — Problem & Local Context

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| ASTraM explainer (InsightsIAS, 2026) | https://www.insightsonindia.com/2026/02/27/astram-actionable-intelligence-for-sustainable-traffic-management/ | H | Y | N | THE source system: forecast→simulate→alert, CCTV+ANPR+open data, 15-min batched officer alerts. Mirror this pipeline. Promo source, no metrics. |
| BTP launches ASTraM (Deccan Herald, 2025) | https://www.deccanherald.com/india/karnataka/bengaluru/bengaluru-police-launch-astram-all-you-need-to-know-about-the-app-2849148 | H | Y | N | Official features: situational dashboard, predictive bottleneck, bot incident report, event simulation. Ground "what BTP wants." |
| TTI Congestion-source pie (2021) | https://static.tti.tamu.edu/tti.tamu.edu/documents/TTI-2021-2.pdf | H | Y | N | Canonical split ~55% non-recurrent (incidents ~25%, events ~5%). Justifies the project. US figures. |
| Skabardonis et al., recurrent vs non-recurrent (2003) | https://journals.sagepub.com/doi/10.3141/1856-12 | M | N | Y | Foundational definition; method needs speed data we lack → future-work. |
| TomTom Traffic Index — India | https://www.tomtom.com/traffic-index/country/india | H | Y | N | Bengaluru rush-hr ~18 km/h (2024)→16.6 (2025), 3rd-slowest globally. Opening stat. |
| Mappls Traffic & Analytics (MapmyIndia) | https://about.mappls.com/traffic-analytics/ | H | Risky | Y | India-native speed/flow API; future-work enrichment ONLY (external→DQ for modeling). Endpoint specs [UNVERIFIED]. |
| ITMS systems overview (India) | https://watsoo.com/blog/top-10-intelligent-traffic-management-systems/ | M | Y | N | Position prototype vs deployed ITMS stack. Vendor marketing. |

**Synthesis:** Frame the prototype as an **ASTraM-style module** on the ASTraM log; cite TomTom/TTI for the "why." Keep Mappls/TomTom/ITMS open data as inspiration/future-work (external = DQ for modeling).

## AREA B — Planned Special Events + Few-Shot

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| FHWA *Managing Travel for Planned Special Events* Handbook | https://ops.fhwa.dot.gov/publications/fhwaop04010/handbook.pdf | H | Y | N | THE PSE bible: 4-phase lifecycle, 6 TMP components, MOEs → backbone of a **rule-based event playbook** keyed by `event_cause`+`requires_road_closure`. US-centric, qualitative. |
| Special-Event KNN short-term prediction (SEKNN, 2019) | https://www.researchgate.net/publication/333888979 | H | Y | N | **Analog-event retrieval**: k-NN over (cause, corridor, time, closure) → "expected impact" template for the ~150 planned rows. |
| Bayes Rules! Ch.15 Hierarchical Models (2022) | https://www.bayesrulesbook.com/chapter-15 | H | Y | N | **Partial pooling** across 22 corridors/54 stations to stabilize sparse-corridor estimates (pymc). |
| Non-parametric Hawkes, UK M25 accidents (2020) | https://arxiv.org/abs/2004.14194 | H | Risky | N | Self-exciting STPP, **needs only lat/lon+timestamp** → fits our onset-only data. Self-excitation ~6.55%, ~100 min/~1 km. Custom code (no repo). |
| Green corridors in India (Business Standard, 2025) | https://www.business-standard.com/health/green-corridors-vital-lifelines-speeding-organs-to-save-precious-lives-125081301083_1.html | H | Y | N | Bengaluru green-corridor = local planned-event analog (59 vs 17.6 km/h; 56/yr). Design a **green-corridor/VIP planner** demo. News-level. |
| Predicting Citywide Crowd Dynamics at Big Events (ACM TIST 2021) | https://dl.acm.org/doi/10.1145/3472300 | H | N | Y | Transfer/few-shot crowd DL — future-work vision; needs flow data + compute we lack. |

**Synthesis:** Do **not** ML the tiny planned-event slice — use a **FHWA rule-based playbook + analog-event k-NN** + a **Bengaluru green-corridor/VIP planner** as the hero demo. Don't promise congestion/delay (no flow data).

## AREA C — Incident/Breakdown Occurrence + Duration

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| statsmodels `ZeroInflatedNegativeBinomialP` | https://www.statsmodels.org/stable/generated/statsmodels.discrete.count_model.ZeroInflatedNegativeBinomialP.html | H | Y | N | **Core interpretable count model** (corridor×time-bin counts, `exposure`=bin length). ZINB finicky → fall back to `NegativeBinomial`. |
| LightGBM poisson/tweedie params | https://lightgbm.readthedocs.io/en/latest/Parameters.html | H | Y | N | **Best ML count baseline** (`objective='poisson'`/`tweedie`). Aggregate to time-bin (daily noisy). |
| lifelines `WeibullAFTFitter` | https://lifelines.readthedocs.io/en/latest/fitters/regression/WeibullAFTFitter.html | H | Y | N | **THE fix for 94%-null end_datetime**: right-censored AFT, event=1 only if end known. ~6% observed → wide CIs (report honestly). |
| Incident-duration flexible hazard models (2014, open) | https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4235144/ | H | Y | N | Weibull/log-logistic/gen-gamma guidance for the AFT distribution choice. |
| STZINB-GNN (ZINB head on ST-GNN) + repo | https://arxiv.org/pdf/2307.13816 · https://github.com/ZhuangDingyi/STZINB | H | Risky | N | Borrow the **ZINB-likelihood head idea**; skip the GNN (overkill at ~8k pts). MIT, 3 commits, taxi data. |
| Snapshot-stacked vehicle-breakdown prediction (2023) | https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10300828/ | L | N | **Y** | Needs telematics/warranty data → **disqualifying**; substitute = corridor×time breakdown-count model. |

**Synthesis:** Core = **LightGBM Poisson + statsmodels NB/ZINB** on corridor×time counts; **lifelines WeibullAFTFitter** for censored clearance-time (feeds coverage radius). All dataset-only.

## AREA D — Spatio-Temporal Hotspot / Point-Process

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| Hawkes primary+secondary accidents, M25 (2020) | https://arxiv.org/abs/2004.14194 | H | Risky | N | Best "incident triggers incident" framing; only timestamps+locations. Expect small self-excitation on breakdown-heavy data. No repo. |
| `tick` Hawkes library | https://github.com/X-DataInitiative/tick | H | Risky | N | Fast parametric Hawkes (`HawkesExpKern`); **C++ install pain** → verify Day 1 or use `hawkeslib`. BSD-3. |
| esda (PySAL) Getis-Ord Gi\* / LISA | https://pysal.org/esda/ | H | Y | N | **Descriptive hotspot evidence** (significant hot corridors; aligns Jaccard 0.83). Needs spatial weights. Keep separate from forecast. |
| ST-DBSCAN / HDBSCAN | https://pypi.org/project/st-dbscan/ · https://scikit-learn.org/stable/modules/generated/sklearn.cluster.HDBSCAN.html | H | Y | N | Space-time incident bursts / corridor hot-windows. Param-sensitive; descriptive. |
| Urban accident risk under **sparsity** (2024) | https://arxiv.org/pdf/2407.19668 | H | N(model) | N | Read for **sparsity-handling principles** (our core problem). |
| Runaway Feedback Loops in Predictive Policing (FAT* 2018) | https://arxiv.org/pdf/1706.09847 | H | Y(read) | N | **Bias guardrail** — responded-incident log → same sampling bias. Cite; add caveat. |
| STG4Traffic / GNN4Traffic (DCRNN/STGCN/GraphWaveNet) | https://github.com/trainingl/STG4Traffic · https://github.com/jwwthu/GNN4Traffic | L | **N** | N | **Reference to justify NOT using GNNs** (need dense sensor graphs; overfit sparse data). |

**Synthesis:** Forecast with LightGBM/ZINB; add **Gi\* + ST-DBSCAN** descriptive layer; optional Hawkes narrative. **Skip GNNs.** Carry the PredPol bias caveat.

## AREA E — Facility-Location Optimization (PRESCRIBED core)

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| MCLP (Church & ReVelle 1974, foundational) | https://link.springer.com/article/10.1007/BF01942293 | H | Y | N | Base: place p units to max covered forecasted demand within radius. Single-coverage only. |
| MEXCLP (Daskin 1983, foundational) | https://pubsonline.informs.org/doi/10.1287/trsc.17.1.48 | H | Y | N | **Expected coverage w/ busy-fraction q** — the honest model for busy breakdown units. **Differentiator** (hand-code in PuLP). |
| spopt (PySAL) | https://pysal.org/spopt/ · https://pysal.org/spopt/notebooks/mclp.html | H | Y | N | **Primary solver**: MCLP/LSCP/p-median/p-center on PuLP+CBC, BSD-3, maintained. No native MEXCLP → hand-code. Cost matrix from dataset coords. |
| Optimal Fleet Allocation of FSP (Yin 2006) | https://www.safehighways.org/wp-content/uploads/2011/05/Tow-Truck-Placement-2006.pdf | H | Risky | N | **Killer analog**: tow-truck placement = breakdown-unit placement. Borrow objective; skip bi-level. |
| Dynamic ambulance redeployment heuristic (DMEXCLP, 2015) | https://www.sciencedirect.com/science/article/abs/pii/S2211692314200075 | H | Y | N | **Stretch**: greedy hourly re-optimize MEXCLP on rolling forecast → "dynamic redeployment" demo (−16.8% late arrivals in source). |
| Ambulance routing/location survey (2020) | https://arxiv.org/pdf/2001.05288 | M | Y | N | Lit-review backbone (MCLP/MEXCLP/p-median/dynamic taxonomy). |

**Concrete MEXCLP (PuLP-ready) — from agent E:**
```
SETS  I=demand corridors; J=candidate sites; k=1..p
PARAMS d_i=forecasted demand at i; q=busy fraction; p=#units; N_i={j: t(j,i)<=T}
VARS  x_j in {0,1,2,..} units at j;  y_{i,k} in {0,1} (i covered by >=k units)
MAX   sum_i sum_{k=1..p} d_i*(1-q)*q^(k-1)*y_{i,k}
s.t.  (C1) for i: sum_{k} y_{i,k} <= sum_{j in N_i} x_j
      (C2) sum_j x_j = p
      (C3) for i,k: y_{i,k} <= y_{i,k-1}
      (C4 opt) x_j <= cap_j
# q->0 collapses to classic MCLP (free baseline/ablation)
```

**Synthesis:** **MEXCLP (PuLP) primary; MCLP/p-median via spopt as baselines.** Coverage matrix = haversine(corridor centroids)×assumed speed (NeedsExtData=N). q ≈ rate×mean_service_time (sensitivity-sweep). Validate by coverage/response-time/sim — never "optimal manpower."

## AREA F — Simulation & What-If (VALIDATION)

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| SUMO Rerouter docs | https://sumo.dlr.de/docs/Simulation/Rerouter.html | H | Y | Y(OSM) | `closingReroute`/`closingLaneReroute` = core closure/diversion primitive. |
| SUMO Mesoscopic | https://sumo.dlr.de/docs/Simulation/Meso.html | H | Y | Y(OSM) | `--mesosim` ~100× micro, error-tolerant → fits 5d. Use meso, single corridor. |
| SUMO OSM import tutorial | https://sumo.dlr.de/docs/Tutorials/Import_from_OpenStreetMap.html | H | Risky | Y(OSM) | OSMWebWizard one-shot net+demand. **Calibration is the days-eater.** |
| TraCI Python tutorial | https://medium.com/@mohamad.razzi.my/road-traffic-simulation-using-sumo-traci-and-python-63604977a4d1 | H | Y | N | Drive sim from Python, pull KPIs per step. Blog — verify vs docs. |
| TFBI critical-link betweenness (PLOS ONE 2020) | https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0227474 | H | Y | Y(OSM) | **Lightweight SUMO-alt**: osmnx weighted betweenness = corridor-criticality, no sim. |
| BPR volume-delay function | https://komunikacie.uniza.sk/pdfs/csl/2010/11/04.pdf | H | Y | N* | Closed-form delay `t=t0(1+0.15(V/C)^4)`; model lane block as C→C(1−k). Notebook-only what-if. Static UE. |
| ChatSUMO (2024) | https://arxiv.org/abs/2409.09040 | M | Risky | Y(OSM) | Scenario-autogen precedent (cite); no public repo → don't depend on it. |

**Synthesis:** **Primary = numpy Monte-Carlo coverage/response-time sim** (see Area H). **SUMO meso one-corridor = stretch.** Lightweight proxies: **BPR closed-form** + **osmnx betweenness** (flag OSM caveat). Report *relative deltas vs baseline*, not calibrated absolutes.

## AREA H — Evaluation WITHOUT labels (make-or-break)

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| AI for Emergency Response survey (2023) | https://arxiv.org/pdf/2306.10068 | H | Y | N | **THE template**: forecast→allocate→simulate eval when no logged outcomes. |
| OPE from logged bandit feedback (ICML'17) | https://arxiv.org/abs/1703.06180 | H | Y | N | Cite to prove **OPE needs (context, action, propensity, reward)** → not in ASTraM. |
| Doubly-robust OPE (2024) | https://arxiv.org/pdf/2404.01830 | H | Y | N | Even DR needs logged actions+rewards → inapplicable here. |
| sklearn Poisson regression example | https://scikit-learn.org/stable/auto_examples/linear_model/plot_poisson_regression_non_normal_loss.html | H | Y | N | `mean_poisson_deviance` + calibration + Gini/Lorenz on ~94%-zero data. Copy code. |
| ST-KDE crime hotspot PAI/PEI (2020) | https://arxiv.org/pdf/2006.00272 | H | Y | N | **PAI=(n/N)/(a/A)**, PEI, Hit-Rate for top-K corridor eval on held-out future. |
| skforecast backtesting | https://skforecast.org/latest/user_guides/backtesting.html | H | Y | N | Walk-forward / expanding-window backtest (no random split). |
| Coverage vs response-time (ambulance, 2021) | https://pmc.ncbi.nlm.nih.gov/articles/PMC8254255/ | H | Y | N* | Define KPIs: %demand covered within τ + expected response time + Pareto. |

**Synthesis:** Two evals — **forecast** (time-split: Poisson deviance + Precision@K/PAI/PEI + calibration) and **allocation** (coverage %, demand-weighted coverage, expected response time, Pareto), plus **simulated** KPI deltas vs no-action. **OPE inapplicable — say so with citations.**

## AREA G — Manpower / Barricading / Diversion (police ops)

| Source | Link | Rel | 5d | Ext | Use / limitation |
|---|---|---|---|---|---|
| GRAND-VISION (ICAPS 2021, Singapore Police) | https://ojs.aaai.org/index.php/ICAPS/article/view/15992 | H | Risky(full)/Y(core) | N | **Best domain precedent**: DL forecast → MIP hourly deployment minimizing risk of missing response-time target. Mirror 3-stage skeleton. PDF was access-gated — verify before quoting numbers. |
| Traffic-police manpower by standby+patrol (IJRDO) | https://ijrdo.org/index.php/ams/article/download/3655/3018/ | H | Y | N | Demand-rate→min-staffing integer program; pairs with MEXCLP. |
| Managing Large-Scale Security Events Primer (US DOJ/BJA) | https://bja.ojp.gov/sites/g/files/xyckuh186/files/Publications/LSSE-planning-Primer.pdf | M | Y | N | Event-staffing ratios + risk matrix → playbook for `requires_road_closure`/`priority`. Qualitative. |
| Bengaluru green-corridor ops (Deccan Herald) | https://www.deccanherald.com/india/karnataka/bengaluru/now-oxygen-tankers-get-signal-free-movement-on-bengaluru-roads-977855.html | M | Y | N | Local SOP grounding for diversion/green-corridor playbook. Anecdotal. |
| IRC diversion/barricade SOP (TSMP example) | https://www.ashokabuildcon.com/files/qhse/TSMP-BSRP.pdf | M | Y | N | Concrete barricade/diversion checklist tied to closure flag. Construction-context. |

**Synthesis:** Agencies decide manpower by **experience today** — that's the gap. **GRAND-VISION** legitimizes forecast→MIP-deploy; **IJRDO** gives demand→staffing IP; layer a **rule-based diversion/barricade playbook** on `requires_road_closure`/`priority`. Keep shift/route scheduling out of core (scope-creep).

## AREA I — Dashboards / Digital Twin (PRODUCT)

| Source | Link | Rel | Use / limitation |
|---|---|---|---|
| Snap4City Smart City Control Room (DSS) | https://www.snap4city.org/drupal/node/525 | H | Gold UX template: role-aware dashboards, ingests police traffic events + alerts. Emulate feature checklist. |
| Bengaluru Adaptive Traffic Control (CoSiCoSt/C-DAC, 2026) | https://indianinfrastructure.com/2026/04/06/smart-mobility-a-case-study-of-the-bengaluru-adaptive-traffic-control-system/ | H | India/Bengaluru credibility — position your tool as the missing **incident-pre-positioning layer** atop signal-centric ATCS. |
| DiTAT: Digital-Twin-Aided Municipal Traffic Control (SUMO Conf 2025) | https://sumo.dlr.de/pdf/2025/pre-print-2619.pdf | H | Frame your what-if sim as a **lightweight digital twin** ("test policy before deploy"). |
| Streamlit + pydeck 3D geospatial dashboard tutorial | https://medium.com/@agiraldoal/how-to-create-a-3d-geospatial-dashboard-with-python-streamlit-and-pydeck-c1f2cc3c2cf4 | H | Dashboard skeleton to copy. |

**Synthesis:** **Streamlit + pydeck** operator screen: H3 risk surface + staged-unit scatter + unit→incident arcs, left-rail **action cards**, KPI strip, **#units slider re-solving the optimizer live**. Mirror Snap4City; anchor on Bengaluru C-DAC command centre; call it a lightweight digital twin.

## AREA J — Tooling (recommended stack)

`pandas` + `geopandas` + **`h3-py`** (corridor→H3, pin v4 API) · **`esda`/`libpysal`** (Gi\*/LISA) · **`lightgbm`** (Poisson) + `statsmodels` (NB/ZINB baseline) · `lifelines` (AFT) · **`spopt`** + **`PuLP`+CBC** (MCLP/p-median; hand-code MEXCLP) · `numpy` Monte-Carlo sim · **`streamlit`+`pydeck`** (+`folium`/`plotly` fallback). **Risky/optional:** `tick` (C++ build), `osmnx`/`networkx` (OSM caveat), `SUMO`/`traci` (time sink). Install command: `pip install spopt pulp lightgbm statsmodels lifelines esda libpysal h3 geopandas pydeck streamlit`.

## AREA K — Comparable Projects / Prior Art

| Source | Link | Rel | Use / limitation |
|---|---|---|---|
| MoveHack Bengaluru accident-hotspot (NITI Aayog) | https://github.com/ansin218/accident-hotspot-prediction | H | **Baseline-to-beat** (same city): naive k-means, descriptive only, no forecast/optimization, used external weather. |
| FSP deployment planning (Transp Res Part C 2010) | https://www.sciencedirect.com/science/article/abs/pii/S0968090X10000987 | H | Closest real-world analog to the prescribed layer (breakdown-response fleets). |
| Optimization of Emergency Traffic Patrols (US DOT) | https://rosap.ntl.bts.gov/view/dot/55596 | M | Govt-report credibility ("patrols reduce clearance time"). |

**Synthesis:** Explicitly beat the **MoveHack Bengaluru k-means** prior art with learned intensity + prescriptive placement. Judges reward a clear decision/action + quantified before/after + label honesty; they penalize streaming/infra theater and GA that wastes the budget.

## AREA L — SOTA & Surveys (anchor)

| Source | Link | Rel | Use / limitation |
|---|---|---|---|
| STG4Traffic survey+benchmark (2023) | https://arxiv.org/html/2307.00495v2 | H | Cite as SOTA frontier you **deliberately don't use** (no sensor graph). |
| GNN for Traffic Forecasting survey (2021/23) | https://arxiv.org/pdf/2101.11174 | H | Canonical lit-review anchor judges expect. |
| Traffic Incident Duration: systematic review (Wiley 2024) | https://onlinelibrary.wiley.com/doi/10.1155/atr/3748345 | H | Bridge: predicted duration → clearance time → coverage radius/busy-fraction. |
| Prescriptive analytics for freight transport review (TRE 2022) | https://www.sciencedirect.com/science/article/abs/pii/S136655452200343X | H | **Backbone citation** for predict-then-optimize thesis. |
| US Accidents dataset (Moosavi 2019) | https://arxiv.org/abs/1906.05409 | H(method) | Accident-prediction framing/feature design only — **using as input = DQ**. |

**Synthesis:** Position the problem as **spatio-temporal incident-intensity forecasting → predict-then-optimize**; cite GNN survey (SOTA-skipped) + incident-duration review (bridge) + prescriptive-analytics review (thesis). US-Accidents = framing reference, never an input.

---

### Verification caveats (carried from agents)
- GRAND-VISION full PDF and a couple of SUMO/crime-hotspot PDFs were access-gated to the fetchers; method/abstract confirmed via multiple snippets — verify before quoting exact numbers.
- Mappls API endpoint names/pricing **[UNVERIFIED]** (docs gated).
- Quoted numbers (self-excitation 6.55%, meso ~100×, BPR 0.15/4, ~93.9% zeros, DMEXCLP −16.8%) are from the cited sources, not invented.
- Repo "runs?" status: confirm license + last-commit before relying (several are stale or have build issues — `tick`, cyang-kth MCLP).
