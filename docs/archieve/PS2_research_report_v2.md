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
