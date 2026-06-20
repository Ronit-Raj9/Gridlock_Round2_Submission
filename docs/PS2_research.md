# PS2 Unified Research — Event / Incident-Driven Congestion (Bengaluru "Gridlock" Theme 2)

> Single source of truth. Merges the two research sweeps: **Part A** = methods & prior work (areas A–L), **Part B** = gap-fill (areas M–X). Original prompts + per-sweep reports are archived in `archieve/`. **Read the MASTER SYNTHESIS below; Parts A/B hold the full findings tables + citations.**
>
> Grounded in our own EDA (`eda.ipynb`): ASTraM incident log, ~8,173×46, Bengaluru 2023-11→2024-04. ~60% `vehicle_breakdown`; planned-event-like ~2.4%; **no action/outcome labels; no speed/delay/congestion measure**; corridor is the stable spatial unit (Jaccard ≈0.83); daily series weak serial dep + Monday-dip artifact.

---

# MASTER SYNTHESIS

## Thesis (sell this)
**Learned spatio-temporal incident-intensity (per corridor × time-bin) → predict-then-optimize resource pre-positioning → lightweight what-if simulation → control-room dashboard.** Honest split: *forecast is LEARNED; placement / staffing / diversion is PRESCRIBED + simulated — never a learned "optimal manpower" label.* Position as the **proactive pre-positioning layer ASTraM lacks** (it alerts ~15 min *after*; we give hours of lead time *before*).

## Locked architecture (5-day, dataset-only unless flagged)
| Layer | Build | Key libs | Notes |
|---|---|---|---|
| **LEARNED — forecast** | Incident count per corridor×time-bin: **LightGBM `objective='poisson'`/tweedie** + **statsmodels NB/ZINB** interpretable baseline. **Monday-dip fix:** `log(r_dow)` exposure offset / per-row `init_score`; forecast at exposure=1. | pandas, geopandas, h3, lightgbm, statsmodels | Aggregate to time-bins (daily noisy). Features: cyclical(hour/dow/month/doy), holiday (`holidays` IN-KA, **allowed**) + anomaly-day fallback, lags/rolling/EWMA per corridor, spatial-lag (neighbor/zone), endogenous severity proxies, LightGBM-native categoricals. Post-event fields **banned** as inputs. |
| **LEARNED — uncertainty** | **MAPIE `ConformalizedQuantileRegressor`** on LightGBM quantile → 90% interval; **upper bound = robust demand** for optimizer. | mapie | Validate PICP≈0.90 + `mean_pinball_loss` + width. Time-ordered split. |
| **LEARNED — support** | **esda Getis-Ord Gi\*** + LISA (significant hotspots) · **ST-DBSCAN/HDBSCAN** (bursts) · **lifelines `WeibullAFTFitter`** censored clearance-time (μ for staffing) | esda/libpysal, st-dbscan/hdbscan, lifelines | Use AFT **mean** (not median) for service time. Keep descriptive layer separate from forecast. |
| **PRESCRIBED — place** | **MEXCLP** hand-coded in PuLP (busy-fraction q) = differentiator; **MCLP/p-median** via **spopt** = baselines. **Γ-robust** variant uses PI-upper demand; **fairness floor** `z_i=1 ∀ i∈VULN` + Gini KPI. Multi-period (TIMEXCLP) + relocation-limit optional. | spopt, PuLP+CBC | Travel-time matrix via `get_tt(i,j)` dual-backend (**Mappls Distance Matrix** if allowed | haversine÷speed). |
| **PRESCRIBED — staff** | **"How many" = queueing**: offered load `a=λ/μ` (λ=forecast rate, μ=1/AFT-mean) → **Erlang-C** (15-line numpy) or square-root `s≈a+β√a`, per bin (SIPP). `c` → MEXCLP coverage requirement; q=a/c. | numpy, scipy | β recompute from `α=[1+βΦ(β)/φ(β)]⁻¹`. |
| **PRESCRIBED — divert/barricade** | k-shortest-paths (networkx `shortest_simple_paths`) + penalty diversify + admissibility filter → detours; **IRC SP:55** barricade-spec JSON; signal-preempt list (high-priority). | networkx | Mappls Routing for real detours if allowed; else corridor-graph k-SP. |
| **VALIDATION** | **numpy Monte-Carlo** coverage/response-time sim (Poisson arrivals from forecast) vs no-action = primary; SUMO meso 1-corridor = stretch; BPR + Mappls/osmnx isochrone = proxies. | numpy | "Lightweight digital twin." |
| **PRODUCT** | **Streamlit + pydeck** (H3 risk surface, unit scatter, detour arcs), **replay/time-cursor** (pre-compute frames→`st.slider`), ranked **action cards**, KPI strip, **#units slider re-solves optimizer live**, + **NL shift-briefing** (Claude Haiku 4.5, grounded, assist-not-decide). | streamlit, pydeck, plotly, anthropic | Mirror Snap4City; atop Bengaluru CoSiCoSt/C-DAC. |

## Resolved decisions (these set the build)
1. **MapmyIndia/Mappls partner API = ALLOWED** (partner *service* ≠ disqualifying external *dataset*; precedent: Mappls challenge grants APIs to teams). **Get 1-line written admin OK.** Use Distance Matrix (22×22 traffic-aware, 100-pt cap fine), Isopolygon (isochrone coverage), Routing (diversions). OAuth2 token at `outpost.mappls.com`, raw `requests`. **Design `get_tt`/`get_route` dual-backend → flip via config flag.** Fallback = haversine÷assumed-speed.
2. **Holiday/festival calendar = ALLOWED** (deterministic timestamp transform). `holidays` (vacanza, MIT, IN subdiv='KA') + dataset-only anomaly-day fallback (always on).
3. **"Real-time" = batch-train + replay/time-cursor now-cast** (Lambda pattern). Claim "live-scorable," never live streaming or speed/delay prediction.
4. **Manpower "how many" = queueing** (Erlang-C / square-root staffing on forecast rate + AFT-mean service time). Solved.

## Top resources (ranked)
1. **spopt (PySAL)** — MCLP/p-median, PuLP+CBC, BSD-3 — https://pysal.org/spopt/
2. **MEXCLP (Daskin 1983)** — expected-coverage differentiator — https://pubsonline.informs.org/doi/10.1287/trsc.17.1.48
3. **LightGBM poisson/tweedie** — https://lightgbm.readthedocs.io/en/latest/Parameters.html
4. **statsmodels ZINB/NB** — https://www.statsmodels.org/stable/generated/statsmodels.discrete.count_model.ZeroInflatedNegativeBinomialP.html
5. **lifelines WeibullAFTFitter** — censored clearance — https://lifelines.readthedocs.io/en/latest/fitters/regression/WeibullAFTFitter.html
6. **MAPIE** — conformal intervals — https://github.com/scikit-learn-contrib/MAPIE
7. **AI-for-Emergency-Response survey** (forecast→allocate→simulate, no-label template) — https://arxiv.org/pdf/2306.10068
8. **GRAND-VISION** (ICAPS 2021, police forecast→MIP-deploy) — https://ojs.aaai.org/index.php/ICAPS/article/view/15992
9. **Freeway Service Patrol fleet allocation** (Yin 2006; breakdown-unit analog) — https://www.safehighways.org/wp-content/uploads/2011/05/Tow-Truck-Placement-2006.pdf
10. **esda Getis-Ord Gi\*** + **sklearn Poisson example / crime-hotspot PAI-PEI** (eval) — https://pysal.org/esda/ · https://arxiv.org/pdf/2006.00272
+ **Mappls Distance Matrix** — https://developer.mappls.com/documentation/sdk/rest-apis/mappls-distance-matrix-api/readme/ · **MoveHack Bengaluru k-means** (baseline-to-beat) — https://github.com/ansin218/accident-hotspot-prediction

## Evaluation plan (no labels)
- **Forecast (time-split, walk-forward):** `mean_poisson_deviance` PRIMARY + MAE/RMSE + calibration + Gini/Lorenz; spatial top-K: **Hit-Rate, Precision@K, NDCG, PAI, PEI**. Beat seasonal-naive + uniform.
- **Allocation:** % forecast-demand covered within τ, demand-weighted coverage, expected response time, **coverage-vs-response-time Pareto**.
- **System:** simulated KPI deltas vs no-action (Monte-Carlo / SUMO) — *simulated, not measured*.
- **OPE formally inapplicable** (no logged actions/propensity/reward) — cite Open Bandit Pipeline / ICML'17 1703.06180.
- **Face-validity:** predicted hot corridors vs known chokepoints (Silk Board, Hebbal, KR Puram/Tin Factory, Mahadevapura, Marathahalli, Whitefield, Sarjapur, St John's). Incident→congestion proof: BMTC breakdown 4h ORR standstill.

## Novelty wedges
1. MEXCLP busy-fraction pre-positioning of breakdown-response units on forecasted corridor intensity (FSP analog, expected coverage).
2. Rigorous no-label eval + explicit OPE-inapplicability defense.
3. Lightweight digital-twin **what-if slider** (re-solve live) + operator **action cards**.
4. **Robust (conformal upper-bound) + fair (VULN floor)** optimization — "price of robustness" curve.
5. Queueing **"how many"** layer (most teams skip the staffing number).
6. **GenAI NL shift-briefing** grounded in optimizer output, assist-not-decide.
7. Bias guardrail (PredPol runaway-feedback caveat) + beat MoveHack Bengaluru k-means prior art.

## DO-NOT-CLAIM
Learned optimal manpower · measured congestion/delay reduction · daily-precise forecast · junction-level targeting · external dataset as model input · real-time/live-streaming (it's replay) · concept-drift monitored (no labels → data/pred drift only) · LLM stating any number it wasn't given · median (vs mean) clearance for staffing.

## Risk register (top)
Partner-API permission ambiguity → written admin OK + haversine fallback flag · pydeck 3s re-render → pre-compute frames + MP4 fallback · `tick`/Erlang libs install/quality → numpy impls · SUMO time-sink → Monte-Carlo primary · MEXCLP busy-fraction q + service time not in data → estimate + sensitivity sweep · duration 94% censored → wide CIs, report honestly · MAPIE return-shape + Halfin-Whitt β → verify in minutes.

## Pitch + demo
6–7 slide outline + 60–90s demo script in **Part B → Area M**. Make 2 videos (pitch + tech), public; offline-cache demo + recorded fallback. Out-position me-too field (generic dashboards / CCTV-YOLO / reroute clones).

## 5-day build order
1. Data prep + corridor×time-bin counts + Monday-dip offset + features (~3h)
2. LightGBM-Poisson + walk-forward backtest + MAPIE intervals (~4h)
3. MEXCLP (PuLP) placement + Erlang-C staffing + Γ-robust/fairness (~5h)
4. Diversion/barricade outputs + Monte-Carlo sim (~4h)
5. Streamlit+pydeck dashboard + replay + action cards + NL briefing (~6h)
6. Pitch deck + demo video + README + model card (~4h)

---
*Full findings tables, per-area syntheses, and all citations follow in Part A (A–L) and Part B (M–X).*


---

# PART A — Methods & Prior Work (areas A–L)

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


---

# PART B — Gap-Fill (areas M–X)

# PS2 Research Report v2 — GAP-FILL (areas M–X)

> Compiled from 6 parallel deep-research agents covering the gaps v1 (A–L) left. All links surfaced via live web search/fetch; gated/uncertain items flagged `[UNVERIFIED]`. Grounded in our EDA reality + locked stack. **Read the GAP-FILL SYNTHESIS first.**

---

## GAP-FILL SYNTHESIS (read first)

### Resolved decisions (these change the build)
1. **MapmyIndia / Mappls partner API = ALLOWED (high confidence — get 1-line admin confirmation in writing).** Strongest evidence: Mappls' own challenge page states *"Registered teams will be given Mappls APIs which should be used to build the location-based aspect of the app"* (https://about.mappls.com/mapmyindia-challenge/). A partner API computing on *our* coordinates is a *service*, not a disqualifying *external dataset*. **Impact:** removes the OSM/haversine caveat — use **Distance Matrix** (traffic-aware corridor×corridor travel-time; 100-point cap → our 22 corridors = one 22×22 call), **Isopolygon/Driving-Range** (native isochrone coverage footprints), **Routing** (real diversion detours). Auth = OAuth2 `client_credentials` → `https://outpost.mappls.com/api/security/oauth/token`, cache 24h token, `requests` (no official Python SDK). **Design `get_tt(i,j)` / `get_route()` behind one interface with two backends (`mappls` | `haversine`) so the verdict flips via a config flag, zero rearchitecture.** Fallback if disallowed: haversine ÷ assumed speed (~20 km/h arterial). [Mappls free-tier exact quota = UNVERIFIED; demo call volume is trivial.]
2. **Holiday/festival calendar = ALLOWED** (deterministic calendar transform of the timestamp, *not* an external observational dataset). Use python **`holidays`** (vacanza, MIT, `holidays.India(subdiv='KA', categories=('public','optional'))`) → `is_holiday`, `is_long_weekend`, `days_to_next_holiday`, festival windows. **Keep a dataset-only fallback ON regardless:** infer anomalous "event days" from the log (count deviates >k·MAD from same-dow baseline) — doubles as the artifact detector for Area X.
3. **"Real-time" framing (honest):** you have a static log → claim **"batch-trained, live-scorable"** (Lambda pattern: batch layer = train, speed layer = score), and *demonstrate* real-time via **event replay / time-cursor** that now-casts next-N-hours corridor risk. Never claim live streaming or speed/delay prediction. Production path = same scoring fn on live ASTraM/Mappls feed via a feature store (diagram only, don't build).
4. **Manpower "how many" is SOLVED via queueing:** offered load `a = λ/μ` (λ = LightGBM-Poisson rate per corridor×bin; μ = 1/mean-clearance-time from **lifelines AFT — use the MEAN, not median, or you understaff**) → **Erlang-C** (15-line numpy, search smallest `c` meeting P(wait>τ)≤target) **or square-root staffing** `s ≈ a + β√a`. Per-bin stationary Erlang-C matches the per-bin forecast (Green-Kolesar-Whitt SIPP). The resulting `c` becomes the corridor coverage requirement feeding MEXCLP, with self-consistent busy fraction `q = a/c`.

### Top extras to add to the v1 architecture (ranked by payoff/effort)
| # | Add | Effort | Why it wins |
|---|---|---|---|
| 1 | **Mappls Distance Matrix + Isopolygon** for real travel-time matrix & coverage | Low | Real road/traffic times → credible MEXCLP + isochrone coverage; uses the partner's own tool (judges love it) |
| 2 | **Conformal prediction interval** (MAPIE on LightGBM) → feed **upper-quantile demand** to optimizer | Low-Med | "Plan for the bad 1-in-10 day" — robustness story, calibrated, cheap |
| 3 | **Queueing staffing layer** (Erlang-C numpy) → "how many" per corridor/shift | Low | Answers the theme's "manpower" ask quantitatively, not hand-wavy |
| 4 | **NL shift-briefing from optimizer JSON** (Claude Haiku 4.5, grounded, "assist not decide") | Low | GenAI wow for Flipkart jury, <$0.50/month, zero external data |
| 5 | **Diversion (k-shortest-paths + penalty) + IRC-SP:55 barricade spec** as outputs | Med | Delivers the theme's "barricading & diversion" as concrete artifacts |
| 6 | **Γ-robust MEXCLP + fairness floor** (`z_i=1 ∀ i∈VULN`) + Gini KPI | Med | Robust + ethical optimization; "price of robustness" curve impresses OR-literate judges |
| 7 | **Evidently drift report + model card + datasheet + DPDP checklist** | Low | Deployability/governance credibility for a police system |
| 8 | **No-label validation pack** (chokepoint face-validity, ablations, baseline beats) | Med | Turns "no ground truth" into a rigorous validation narrative |

### Updated DO-NOT-CLAIM (additions to v1)
- ❌ "Real-time AI / live streaming" — it's batch-trained + replay. Say "live-scorable."
- ❌ "Concept-drift monitored" — no outcome labels → concept drift unmeasurable; claim **data + prediction** drift only (Evidently), NannyML as roadmap.
- ❌ LLM stating any number it wasn't given — all counts/times come from LightGBM+MEXCLP; LLM only phrases them.
- ❌ Median clearance time as service time for staffing — use the **mean** (skew → understaffing).
- ❌ Treating Mappls/holiday calendar use without a written admin OK — get it in writing, screenshot for the appendix.

### Updated risk register (additions)
| Risk | Mitigation |
|---|---|
| Partner-API permission ambiguity | Get written admin OK; build `get_tt` dual-backend so haversine fallback is one flag |
| pydeck re-renders ~3s/param change → janky replay | Pre-compute every frame into a dict; `st.slider` just indexes; MP4/GIF fallback |
| MAPIE v1 `predict_interval` return shape; Halfin-Whitt β values | Both recomputable in minutes — verify before submission |
| Bias-correction lowers raw test MAE | Expected (you predict incidents not reports); report corrected + uncorrected as sensitivity |
| LLM hallucination in ops | Ground in optimizer JSON only + structured output + grounding-verify pass + human approve |

### Pitch outline (finale, ~6–7 slides) — from Area M
1. **Hook + problem** — one Bengaluru number; *"Today the city responds AFTER gridlock forms. We move the response BEFORE."*
2. **The gap vs ASTraM (respectful)** — "ASTraM = world-class situational awareness + 15-min alerts. Missing layer = deciding WHERE to pre-stage scarce units. That's us." (additive, not competitive)
3. **Solution in one diagram** — ASTraM log → LightGBM corridor×hour risk now-cast → MEXCLP placement → Monte-Carlo what-if → Streamlit/pydeck. No code.
4. **LIVE DEMO** (title slide; talk to screen).
5. **Real-world viability** — runs on existing ASTraM/Mappls feed, zero new hardware, replicable to any Indian city. (hits "scalability"+"real-world-viability" verbatim)
6. **Impact + honesty** — what improves; explicitly state data limits (predict risk/demand, not measured delay) — honesty scores with technical jurors.
7. **Roadmap/ask** — pilot N corridors with BTP; name any BTP-mentor feedback implemented.
(Backup hidden slides: criteria-mapping table, metrics, cost-to-deploy, scale-to-other-cities.)

### 60–90s demo script — from Area M
> **[0–10s]** "Real Bengaluru day from the BTP incident log, replaying 1 min/sec — watch the corridors." *(start time-cursor)*
> **[10–30s]** "Each corridor is painted by predicted incident risk for the NEXT three hours — Outer Ring Road heats up before a single call." *(corridors glow)*
> **[30–55s]** "The optimizer places BTP's limited units for max coverage. Flip to today's reactive baseline — these red corridors are uncovered. Ours covers them." *(toggle, side-by-side)*
> **[55–75s]** "Add one more tow-truck — Monte-Carlo coverage jumps here." *(slider)*
> **[75–90s]** "Same data ASTraM already collects — no new cameras. It turns the 15-minute *after* into hours of lead time *before*. Ready to pilot." *(stop, eye contact)*
> Fallback if it lags: *"Let me run the recorded version while this loads."*

### Competitor field to out-position
Expect a flood of: (a) generic congestion dashboards, (b) CCTV/YOLO violation detectors, (c) Google-Maps-style reroute apps. **Differentiate on:** prescriptive optimization (not just viz) + honest "real-time-on-historical" + speaking ASTraM's vocabulary + queueing-based "how many" + governance/GenAI polish.

> **Note (resolved):** an agent flagged the official page describing a CCTV/violation track — that's **Theme 3 (CV)**. Theme 2 = the ASTraM event/incident log (our track). Mapping is correct; no action needed.

---

## AREA M — Pitch / Judging / Competitive Field
- Criteria are **published**: Phase-2 = feasibility, relevance, innovation, real-world impact; Phase-3 = robustness, innovation, prototype clarity, scalability, real-world viability. **"Innovation" + "real-world viability/impact" appear in both → weight there.** https://gridlock2point0.hackerearth.com/
- ASTraM already does dashboards/event-sim/15-min alerts → **don't demo "a dashboard"; be the proactive pre-positioning layer.** https://www.insightsonindia.com/2026/02/27/astram-actionable-intelligence-for-sustainable-traffic-management/
- Gov/India juries grill **cost-to-deploy, scale-to-other-cities, GTM, tech-stack** (SIH winner reports) — pre-bake answers. https://www.scribd.com/document/712193023/Evaluation-Guideline-for-Smart-India-Hackathon-2023
- Deck 4–6 slides; **video reviewed first & gates eval** → make 2 (pitch + tech), public, test in incognito. https://info.devpost.com/blog/6-tips-for-making-a-hackathon-demo-video · https://blog.colosseum.com/perfecting-your-hackathon-submission/
- **Failure-proof demo**: cache data locally (offline-run), recorded fallback, best-mic narrator; backups never penalized, crashes are. https://medium.com/@BizthonOfficial/pitch-perfect-how-to-present-your-hack-like-a-pro-1104430a5d93

## AREA N — Real-time on Historical Data
- **Lambda/Kappa** framing (batch-train + speed-score). https://learn.microsoft.com/en-us/azure/architecture/databases/guide/big-data-architectures
- **Demo = replay + time-cursor**; pydeck re-renders ~3s/param → **pre-compute frames into dict, `st.slider` indexes** (key gotcha). https://github.com/streamlit/streamlit/issues/1491 · https://discuss.streamlit.io/t/best-setup-for-a-map-animation/2878 · https://docs.streamlit.io/develop/api-reference/charts/st.pydeck_chart
- **LightGBM > LSTM/GRU on spatiotemporal traffic** (defend "why not deep learning" + fast enough for live scoring). https://link.springer.com/article/10.1007/s42452-025-06746-3
- Predict-hotspot→max-coverage placement has gov precedent. https://pmc.ncbi.nlm.nih.gov/articles/PMC10616342/ · https://link.springer.com/article/10.1007/s10479-017-2528-x
- Production path (diagram only): Feast/Redis offline+online feature store. https://github.com/feast-dev/feast

## AREA O — Feature Engineering + Allowed Exogenous
- **Cyclical** sin/cos(hour, dow, month, doy); **lags** (lag1, lag7) + **rolling** (7/14/28 mean/std) + **EWMA** per corridor, computed `groupby(corridor).shift(1)` then rolling (leakage-safe: feature at t uses only ≤t-1). https://www.analyticsvidhya.com/blog/2026/02/lag-and-rolling-features/ · https://dotdata.com/blog/preventing-data-leakage-in-feature-engineering-strategies-and-solutions/
- **Spatial-lag** = neighbor-corridor recent counts (adjacency / shared zone); trees ≫ linear with these. https://www.sciencedirect.com/science/article/abs/pii/S0020025523009994 · review https://pmc.ncbi.nlm.nih.gov/articles/PMC7319308/
- **Holiday verdict: ALLOWED** (calendar transform). `holidays` (vacanza, MIT). https://github.com/vacanza/holidays
- High-card categoricals (police_station 54, corridor 22) → **LightGBM native categorical** (leak-free) or out-of-fold target encoding. https://maxhalford.github.io/blog/target-encoding/
- **Recommended feature set:** cyclical + calendar(holiday/festival + anomaly-day fallback) + temporal lags/rolling/EWMA + spatial-lag(neighbor/zone/city) + endogenous severity proxies (rolling closure-rate, priority mix, cause-share, time-since-last) + categorical(corridor/zone/station) + **exposure offset** (→ Area X).

## AREA X — Data-Quality Remediation (Monday-dip / reporting bias)
- Bias structure = **binomial thinning** (observed = Binomial(true, q), q = reporting prob); separate incident rate from reporting behavior. https://pmc.ncbi.nlm.nih.gov/articles/PMC10337961/ · under-reporting-aware models https://arxiv.org/abs/2406.04382
- Monday-dip = MNAR-on-reporting → cleanest fix = **Poisson exposure/offset**: estimate `r_dow = median(dow)/median(ref)` (Mon≈0.53), put `log(r)` as offset (statsmodels `offset=`; LightGBM per-row `init_score=log(r)`), **forecast at exposure=1** for full-reporting-equivalent incident rate. https://www.theanalysisfactor.com/the-exposure-variable-in-poission-regression-models/
- **Concrete recipe:** (1) estimate r_dow robustly (median/MAD); (2) offset/init_score; (3) keep dow features for *genuine* weekly variation (separation of concerns) + `sample_weight`↓ artifact periods + compute lags on reporting-normalized counts; (4) dedup (same lat/lon+start+corridor; near-dup ±N min same cause) + timestamp QA; (5) validate: residual-by-dow flat + report metrics with/without offset (sensitivity, per arXiv 2406.04382). MVP = steps 1+2+5.

## AREA P — MapmyIndia/Mappls Partner API
- **Distance Matrix** (traffic-aware, `resource=distance_matrix_traffic`, 100-pt cap): https://developer.mappls.com/documentation/sdk/rest-apis/mappls-distance-matrix-api/readme/
- **Isopolygon/Driving-Range** (isochrones): https://about.mappls.com/api/driving-range/
- **Routing/Directions** (multi-profile, alternatives → diversions): https://developer.mappls.com/mapping/Routing-API-methods/
- **OAuth2 token** (24h): https://developer.mappls.com/documentation/sdk/Legacy/rest-apis%20Legacy/mappls-token-generation-api/readme/
- Precedent grant statement: https://about.mappls.com/mapmyindia-challenge/ ; no official Python SDK → raw `requests`. **VERDICT: allowed-but-confirm.**

## AREA S — Diversion & Barricading as Outputs
- **k-shortest-paths**: Yen 1971 (https://pubsonline.informs.org/doi/10.1287/mnsc.17.11.712) via networkx `shortest_simple_paths` (https://networkx.org/documentation/stable/reference/algorithms/generated/networkx.algorithms.simple_paths.shortest_simple_paths.html). Raw k-SP overlaps ~99% → **penalty method** (×1.4 used edges, re-run) + **admissibility filter** (limited sharing + bounded stretch, Abraham et al. https://arxiv.org/pdf/1002.4330).
- **Barricade spec** grounded in **IRC SP:55** work-zone zones + devices (type-III barricades, black-white stripes, night lanterns, flagmen). https://www.roadvision.ai/blog/work-zone-traffic-management-best-practices-from-irc-sp-55
- **Green-corridor / signal-preemption** = recommendation layer. https://www.econolite.com/application-areas/emergency-vehicle-preemption/
- **Per-method version matrix:** travel-time = haversine | Mappls Distance Matrix | OSMnx; detour = corridor-graph k-SP | Mappls Routing | OSM k-SP; isochrone = radius | Mappls Isopolygon | `nx.ego_graph` hull. Single swap point `get_tt()`/`get_route()`.
- **5-day recipe:** build corridor DiGraph (centroids from ASTraM, edges=adjacency, weight=`get_tt`) → mark closed corridors → primary detour + `islice(shortest_simple_paths, 3)` → penalty-diversify (overlap≤50%, stretch≤1.5×) → emit barricade JSON (zones/devices/basis="IRC SP:55", scaled by priority) → signal-preempt list for high-priority → render in pydeck (PathLayer detours, barricade icons, isochrone coverage).

## AREA Q — Uncertainty Quantification
- **Recommendation (1 method, 5d): MAPIE `ConformalizedQuantileRegressor` wrapping LightGBM quantile** (BSD-3, v1.4.1 2026-06; fallback `SplitConformalRegressor` on Poisson point model). https://github.com/scikit-learn-contrib/MAPIE · CQR https://arxiv.org/abs/1905.03222
- Chain: LGBM `objective='quantile'` α=0.05/0.95 → conformalize on **time-ordered** split → `predict_interval(confidence_level=0.9)` → **round upper bound up → robust demand → MEXCLP**.
- Count-specific conformal precedent exists. https://arxiv.org/abs/2307.13124
- **Validate**: PICP≈0.90 + `sklearn.metrics.mean_pinball_loss` + mean width (calibration AND sharpness). https://scikit-learn.org/stable/modules/generated/sklearn.metrics.mean_pinball_loss.html
- Ops phrasing: *"expect ~7, plan for up to 12 (90% confidence)."* Bayesian PyMC NB = future-work (MCMC too slow ×22).

## AREA R — Manpower "How Many" (Queueing)
- Foundations: Halfin-Whitt 1981 (https://pubsonline.informs.org/doi/10.1287/opre.29.3.567), Borst-Mandelbaum-Reiman 2004 (https://pubsonline.informs.org/doi/10.1287/opre.1030.0081), time-varying via Green-Kolesar-Whitt 2007 SIPP (https://www.columbia.edu/~ww2040/Green_Kolesar_Whitt.pdf). EMS precedent: Restrepo-Henderson 2009 (https://link.springer.com/article/10.1007/s10729-008-9077-4).
- **Formula chain:** `a = λ/μ` (λ=LightGBM-Poisson rate; μ=1/AFT-**mean** clearance) → Erlang-C smallest `c` s.t. `P(wait>τ)=ErlangC(c,a)·exp(−(c−a)μτ) ≤ target`, or square-root `s=⌈a+β√a⌉`. Run **per time-bin** (SIPP). `c` → MEXCLP coverage requirement; `q=a/c`.
- **15-line numpy Erlang-C** (preferred over fragile libs — `erlanglib`/`qtheory` license/recency [UNVERIFIED]):
```python
import numpy as np
from math import factorial
def erlang_c(c, a):
    if a >= c: return 1.0
    s = sum(a**k/factorial(k) for k in range(c))
    top = a**c/(factorial(c)*(1-a/c))
    return top/(s+top)
def servers_for_target(a, mu, tau, p_target):
    c = max(1, int(np.ceil(a)))
    while erlang_c(c, a)*np.exp(-(c-a)*mu*tau) > p_target: c += 1
    return c
```
- **Caveat:** AFT default is median; offered load needs **mean** → use fitted-dist mean or understaff. β anchor values [UNVERIFIED] — recompute from `α=[1+βΦ(β)/φ(β)]⁻¹`.

## AREA T — Robust + Fair Optimization
- **Γ-robust MEXCLP** (Bertsimas-Sim 2004 https://www.semanticscholar.org/paper/The-Price-of-Robustness... ; emergency 2-stage robust https://pmc.ncbi.nlm.nih.gov/articles/PMC11754587/): demand `d_i = mean_i + (q95_i−mean_i)` (PI-upper), budget Γ corridors deviate at once → linear; sweep Γ → "price of robustness" curve.
- **Fairness** = linear floor `z_i = 1 ∀ i∈VULN` (never starve vulnerable corridors) + report **Gini of coverage** KPI (full OWA/Gini = MISOCP, too heavy). https://arxiv.org/abs/2204.06446 · https://pmc.ncbi.nlm.nih.gov/articles/PMC11052746/
- **Multi-period** TIMEXCLP + relocation-limit `Σ|y_{j,t+1}−y_{jt}|≤2R` (Schmid-Doerner 2010 https://pmc.ncbi.nlm.nih.gov/articles/PMC2982752/).
- **PuLP-expressible robust-MCLP + fairness:**
```
maximize  Σ_i  q95_i * z_i                      # upper-quantile demand
s.t.  z_i <= Σ_{j: a_ij=1} y_j   ∀i             # covered iff a sited unit reaches i
      Σ_j y_j = p                               # budget
      z_i = 1   ∀ i ∈ VULN                       # fairness floor (linear)
      y_j ∈ Z≥0 ;  z_i ∈ {0,1}
# report Gini(coverage) before/after floor; sweep Γ/radius/p
```
Solver: PuLP+CBC or `spopt.locate.MCLP`. cvxpy only for SOCP chance-constraint stretch.

## AREA U — No-Label Validation
- **Face-validity checklist — predicted hot corridors MUST include known Bengaluru chokepoints:** Silk Board, Hebbal flyover, KR Puram/Tin Factory, Mahadevapura ORR, Marathahalli (+Devarabeesanahalli/Kadubeesanahalli/Karthik Nagar), Whitefield, Sarjapur/ORR, St John's Hospital Jn, Bhattahalli, (south) Kudlu Gate/East-End Circle. Sources: ORR-overhaul https://www.deccanherald.com/india/karnataka/bengaluru/traffic-police-plans-orr-overhaul-to-untangle-hebbal-silk-board-chaos-3756331 · CM-10-bottlenecks https://www.deccanherald.com/amp/story/india%2Fkarnataka%2Fbengaluru%2Fkarnataka-cm-bommai-orders-steps-to-decongest-10-major-traffic-bottlenecks-in-bengaluru-1121496.html
- **Incident→congestion proof** (Theme-2 core): BMTC breakdown → 4h ORR standstill. https://www.deccanherald.com/india/karnataka/bengaluru/bmtc-bus-breakdown-brings-bengalurus-outer-ring-road-to-a-standstill-3764390
- **Validation pack:** chokepoint hit-rate · temporal hold-out (Spearman ρ on later-period counts) · leave-one-corridor-out CV · residual Moran's I (no spatial autocorr left) · ablations (drop time-of-day/lag/spatial → skill drops) · **baseline beats** (vs random / population-centroid / volume-greedy) · sensitivity sweep (Γ/radius/p → site-set **Jaccard stability**) · equity audit (Gini + VULN floor) · expert sign-off. City benchmark: Bengaluru 17.6 km/h, 3rd-slowest 2024 (cite-only). https://www.thenewsminute.com/karnataka/bengaluru-ranked-worlds-third-slowest-city-in-2024-traffic-index

## AREA V — MLOps / Governance / Privacy
- **Model card** (Mitchell 2019 https://arxiv.org/abs/1810.03677) + **datasheet** (Gebru https://arxiv.org/abs/1803.09010): document intended use (decision-support, assist-not-decide), out-of-scope (no individual/junction targeting), metrics (Poisson deviance/PAI, no F1), caveats (daily-precise unreliable, planned-events 2.4%).
- **Drift = Evidently** (Apache-2.0, data + prediction drift via PSI/KS/Chi²/Wasserstein) — **concept drift unmeasurable (no labels), don't claim**; **NannyML** (perf-without-labels) = roadmap. https://github.com/evidentlyai/evidently · https://github.com/NannyML/nannyml
- **Retrain cadence = monthly scheduled + drift-gated** (NOT daily); show a `retrain.py` (refit + walk-forward eval + versioned artifact). https://aws.amazon.com/blogs/machine-learning/mlops-for-batch-inference-with-model-monitoring-and-retraining-using-amazon-sagemaker-hashicorp-terraform-and-gitlab-ci-cd/
- **DPDP Act 2023** (https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf): **§17(1)(c) law-enforcement exemption** applies to BTP, **but §8(1)+§8(5) security/breach duties STILL apply.** Checklist: data minimization (corridor counts only, drop raw IDs), purpose limitation, retention policy, encryption+RBAC+audit log, **no automated decisions on individuals** (self-imposed human-in-loop), **corridor-not-person targeting** = structural privacy control.

## AREA W — GenAI Augmentation
- **Feature (5d): NL shift-briefing from optimizer JSON** — Claude **Haiku 4.5** (`claude-haiku-4-5`), grounded on the optimizer output ONLY, **structured outputs** (`output_config.format`, `strict:true`) for machine-readable orders + short NL summary, **"assist not decide" + human Approve/Edit**. Cost ≈ **$0.003–0.005/briefing, <$0.50/month**. https://platform.claude.com/docs/en/build-with-claude/structured-outputs · pricing https://www.cloudzero.com/blog/claude-api-pricing/
- **Guardrails (layered):** ground in own data only · constrained/schema output · **citations** for SOP-RAG path (`citations:{enabled:true}`) · grounding-verification pass (every corridor/number must exist in source JSON) · human-in-loop gate · LLM phrases, never computes numbers. Hallucination-mitigation backbone: https://www.mdpi.com/2073-431X/14/8/332
- **Optional:** RAG over BTP/FHWA SOPs (needs small external SOP corpus, not the dataset → roadmap/tiny demo); control-room copilot ("where's risk highest tonight?") as thin layer. Self-host option: Llama + Llama Guard / NeMo Guardrails.

---

### Verification caveats (carried from agents)
- Mappls free-tier quota + Isopolygon GeoJSON format = **[UNVERIFIED]** (docs partly gated) — confirm at signup. Partner-API permission = get written admin OK.
- MAPIE v1 `predict_interval` return shape + Halfin-Whitt β anchor values = recompute before quoting.
- Some arXiv IDs returned by 2026 search (e.g. citation-enforced RAG `2603.14170`) — verify exact ID before formal citation; patterns sound.
- Erlang Python libs (`erlanglib`, `qtheory`) license/recency unverified → use the numpy impl above.
- External chokepoint/blackspot/TomTom sources = **cite-only for face-validity**, never ingested as model input (preserves dataset-only rule).
