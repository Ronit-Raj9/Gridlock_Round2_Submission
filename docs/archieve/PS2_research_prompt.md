# Deep-Research Prompt — Theme 2: Event / Incident-Driven Congestion (Bengaluru "Gridlock" Hackathon)

> **How to use this file.** Copy everything inside the horizontal rules below into a research-capable model (Claude with web search, GPT deep-research, Perplexity, Gemini, or a custom agent). It is self-contained: it carries the problem statement, the *real* dataset facts (from our own EDA), the constraints, and an exhaustive list of what to find. Run it in one shot for a broad sweep, or run each "Topic Area" (A–L) separately for maximum depth. A ready-to-paste **search-query bank** is included at the end so you (or the agent) can fire the exact queries.

---

## ROLE & MISSION

You are a **senior transportation-AI research analyst, machine-learning engineer, and operations-research (OR) specialist**. Your mission is to perform an **exhaustive, skeptical, evidence-based literature and tooling review** so that I can build the **best possible hackathon prototype** for the problem described below.

Do not pad. Do not invent sources. Every claim must carry a **real, working URL**. Where you cannot verify something, say so explicitly. Prefer **recent work (2020–2026)** but include **foundational/classic** work where it still defines the field. Prioritize work that is **(a) feasible to implement or adapt in ~5 days** and **(b) applicable to the actual dataset I describe** (not the idealized version of the problem).

For **every** source you surface (paper, repo, dataset, blog, deployed system, tutorial), return a structured record (format specified in "OUTPUT FORMAT" below) including an honest **"how I would actually use this in my project"** note and its **limitations**.

---

## CONTEXT (the hackathon)

- **Event:** Flipkart "Gridlock 2.0" Hackathon — Bengaluru traffic. Round 2 = working prototype, judged by **Bengaluru Traffic Police (BTP)** and **Flipkart** experts. Partners: **MapmyIndia** (mapping) and **BTP's ASTraM unit** ("Actionable Intelligence for Sustainable Traffic Management"). The jury includes **domain experts who run real traffic operations** — they will detect over-claiming instantly.
- **Theme 2 (verbatim):** *"Event-Driven Congestion (Planned & Unplanned). Political rallies, festivals, sports events, construction activities, and sudden gatherings create localized traffic breakdowns. Why it's hard: event impact is not quantified in advance; resource deployment is experience-driven; no post-event learning system. Problem direction: How can historical and real-time data be used to **forecast event-related traffic impact** and **recommend optimal manpower, barricading, and diversion plans**?"*
- **Hard constraint:** For modeling we may use **only the provided dataset**; external *datasets* may cause **disqualification**. Therefore external data (other traffic feeds, OSM, MapmyIndia tiles, GTFS, weather) can be used **only as design inspiration, road-network/simulation scaffolding, or explicitly-labeled "future work"** — never as a training dataset. Your research must flag, for each technique, whether it needs external data and how to achieve a defensible version **without** it.

---

## CRITICAL: THE REAL DATASET (use this to judge relevance — do not assume the idealized problem)

I already performed a rigorous EDA. The provided file is the **ASTraM event/incident operational log**, ~**8,173 rows × 46 columns**, Bengaluru, **2023-11-10 → 2024-04-08**. Key ground-truth facts you must respect:

- **It is an incident/operations log, NOT a planned-event or response-outcome dataset.** `event_cause` is **~60% `vehicle_breakdown`**, plus potholes, water-logging, tree-fall, accidents, construction. **Planned-event-like causes (public_event, procession, vip_movement, protest) = only ~2.4% of rows (~194).** `event_type` = planned 5.7% / unplanned 94.3%.
- **No action labels, no outcome labels:** `assigned_to_police_id` ~98.4% null (no manpower-deployed signal), `resolved_datetime`/`resolved_by_id` ~99% null, `end_datetime` ~94% null (no event duration), `closed_datetime` ~62% null. **There is NO traffic speed, volume, delay, queue-length, or congestion measurement anywhere.**
- **Well-populated onset fields (safe predictors):** `latitude`/`longitude` (100% valid Bengaluru), `start_datetime`, `event_type`, `event_cause`, `corridor` (22 values incl. "Non-corridor"), `police_station` (54), `zone` (10), `requires_road_closure` (bool, 8.3% true), `priority` (High/Low), `veh_type` (sparse).
- **Spatial-stability finding (decisive):** Hotspots are **stable at CORRIDOR level (month-to-month Jaccard ≈ 0.83)** but **unstable at JUNCTION level (≈0.17, and `junction` is ~69% null)**. → The natural spatial unit is the **corridor**.
- **Forecastability:** daily incident series is continuous (no zero days), mean ~54/day, with **weak serial dependence** (autocorr lag-1 ≈ 0.27, weak weekly echo lag-7 ≈ 0.20) and a **Monday dip** that looks like an operational/reporting artifact. → Aggregate/per-corridor forecasting is defensible; precise daily point forecasts will be noisy.
- **Redundancy/leakage:** `zone` ≡ `gba_identifier` (Cramér's V = 1.0); `corridor`~`priority` ≈ 0.70 (priority is location-driven, **not** measured severity). Post-event fields (`status`, `authenticated`, `closed_*`, `resolved_*`, `modified_datetime`, `*_by_id`) must never be used as predictors.

**The honest project framing I have chosen** (validate and enrich it with your research):
> **LEARNED layer** — forecast spatio-temporal **incident demand / hotspot intensity per corridor per time-bin** (purely from onset fields).
> **PRESCRIBED layer** — feed that forecast into an **optimization model** that recommends **where to pre-position response/manpower resources, where barricades/closures are likely needed, and candidate diversion corridors** (this is *prescriptive*, validated by coverage/response-time/simulation KPIs — **never** presented as a "learned optimal-deployment" label).
> **VALIDATION layer** — a **what-if simulation** (e.g., one corridor) to compare plans vs. a no-action baseline.
> **PRODUCT layer** — a control-room-style dashboard.

Your research must **strengthen every layer**, surface the **best methods, baselines, repos, and deployed analogs**, expose **failure modes**, and find **novelty wedges** that win a hackathon judged by traffic-operations experts.

---

## RESEARCH OBJECTIVES (what I need out of this)

1. The **best model families** for each layer, ranked by hackathon feasibility on *this* data.
2. The **strongest open-source repos / notebooks / baselines** I can adapt fast.
3. The most relevant **datasets and benchmarks** (for inspiration/benchmarking/future-work only — not for training, per the constraint).
4. **Real-world deployed systems** (especially Indian / Bengaluru / ASTraM-like) to benchmark credibility and mirror in my architecture.
5. **Failure modes & critiques** (so I pre-empt jury objections).
6. **Evaluation methods when there are no action/outcome labels** (this is the crux).
7. **Novelty wedges / gaps** I can exploit to stand out.
8. A concrete **recommended architecture, tech stack, metrics, and demo plan**, with a **"do-not-claim" list**.

---

## TOPIC AREAS TO RESEARCH (be exhaustive in each)

For each area: find papers (with venue/year), open-source code, datasets, deployed systems, surveys, and known pitfalls. Tag each finding's **relevance to my actual data (High/Med/Low)** and **5-day feasibility (Yes/Risky/No)**.

**A. Problem & local context.**
- Bengaluru traffic congestion characteristics; **ASTraM** (Bengaluru Traffic Police + Arcadis) — what it does, its pipeline (forecast→simulate→alert), data sources. MapmyIndia/Mappls traffic & event APIs (capabilities only).
- Recurrent vs **non-recurrent congestion** literature; what fraction of urban congestion is incident-driven; the operational cost of vehicle breakdowns/incidents.
- Indian Smart City / Integrated Traffic Management System (ITMS) programs and any published outcomes.

**B. Planned special-event traffic (the "planned" half — small in my data, but theme-relevant).**
- Planned Special Event (PSE) traffic management (US FHWA guidance, etc.); forecasting traffic for stadiums/festivals/rallies; crowd egress and ingress demand modeling; VIP-movement/green-corridor management.
- Methods for **few-shot / small-sample** event modeling (because I have only ~150–194 planned-event rows) — rule-based playbooks, analog-event retrieval, Bayesian/hierarchical pooling.

**C. Incident & breakdown occurrence forecasting (the "unplanned" half — the bulk of my data).**
- Traffic **incident occurrence/frequency prediction**; vehicle **breakdown prediction**; accident hotspot prediction; freeway/arterial incident modeling.
- **Incident duration prediction** (note: my durations are ~94% missing → look for **survival analysis / accelerated failure time / censored-data** approaches and how others handle missing end-times).
- **Count-data models** for over-dispersed, zero-inflated spatio-temporal counts: **Poisson / Negative Binomial / ZINB GLMs**, and gradient boosting with Poisson objective (**LightGBM/XGBoost `objective=poisson`/`count:poisson`**).

**D. Spatio-temporal demand / hotspot forecasting methods (core of the LEARNED layer).**
- **Self-exciting point processes / Hawkes processes** (spatio-temporal, neural Hawkes) for clustered/cascading incidents — strong fit because they need only timestamps+locations.
- **Spatio-temporal GNNs** (DCRNN, STGCN, Graph WaveNet, ST-ResNet) — assess whether they're overkill for ~8k sparse points; what minimum data they need.
- Classical baselines: **ARIMA/SARIMA/Prophet** for per-corridor series; **KDE, Getis-Ord Gi\*, LISA, ST-DBSCAN, HDBSCAN** for hotspot detection/recurrence.
- **Crime-hotspot forecasting transfer** (Risk Terrain Modeling, PredPol and its **critiques/bias**) — directly analogous and full of cautionary tales.

**E. Resource-allocation / facility-location optimization (core of the PRESCRIBED layer).**
- **Maximal Covering Location Problem (MCLP), MEXCLP, p-median, set-cover, p-center** — formulations, solvers (PuLP, OR-Tools, Pyomo, mip).
- **The strongest analogs:** **EMS/ambulance location & redeployment**, **Freeway Service Patrol (FSP) / highway incident-response vehicle (tow truck) location and dispatch**, **police patrol allocation / hot-spot policing deployment**, **fire-station siting**. (FSP literature is almost a perfect match: "where to stage breakdown-response units to minimize response time to forecasted incidents.")
- **Dynamic / online redeployment**, districting, demand-weighted coverage, response-time objectives, equity-constrained coverage.

**F. Simulation & what-if (VALIDATION layer; diversion & barricading).**
- **SUMO** (Simulation of Urban MObility) — road-closure / diversion / dynamic-rerouting what-if, KPIs; mesoscopic vs microscopic; how to scope to one corridor in days; **ChatSUMO / scenario auto-generation**.
- **Dynamic Traffic Assignment**, **BPR volume-delay function**, capacity-reduction from lane blockage/parking/incidents; coordinated vs uncoordinated diversion.
- Lightweight alternatives if SUMO is too heavy: network-flow / queueing approximations, `networkx`/`osmnx` betweenness as corridor-criticality (flag external-data caveat).

**G. Manpower, barricading, diversion — police/ops research specifically.**
- Traffic-**police deployment / shift & beat scheduling**; event-security staffing; barricade planning; crowd-management standard operating procedures; green-corridor/diversion playbooks.
- How agencies decide manpower today (experience-based) and any quantitative decision-support that replaced it.

**H. Evaluation WITHOUT action/outcome labels (the make-or-break section).**
- How to **validate a prescriptive recommendation** when you have no logged actions or outcomes: **coverage %, expected response time, demand-weighted coverage, simulation KPIs vs. no-action baseline, backtesting the forecast** (time-split, not random).
- Why **offline reinforcement learning / off-policy evaluation (IS, SWIS, doubly-robust)** is **NOT applicable here** (no logged actions+rewards) — find the citations that establish this so I can defend the choice.
- Forecast evaluation for counts: Poisson deviance, MAE/RMSE, **rank metrics** (does the model put the right corridors on top? — Precision@K, NDCG, hit-rate of top-N hotspots), calibration.

**I. Decision-support / dashboards / digital twin for traffic ops.**
- Traffic control-room dashboards, real-time alerting, **geospatial visualization** (kepler.gl, deck.gl, pydeck, folium, Mapbox GL), **digital-twin** city-traffic projects, operator-in-the-loop UX patterns.
- What makes a traffic-ops dashboard *credible* to police users (alerts, prioritization, "what to do next" cards).

**J. Tooling & feasibility (Python-first, CPU-friendly, 5-day budget).**
- Best libraries per layer: `pandas/geopandas`, `h3`, `scikit-learn`, `lightgbm/xgboost`, `statsmodels`, point-process libs (`tick`, custom Hawkes), `pysal/esda`, `PuLP/OR-Tools/Pyomo`, `osmnx/networkx`, `SUMO/traci`, viz libs, `streamlit`/`FastAPI`+React.
- For each: maturity, learning curve, gotchas, minimal working example links.

**K. Comparable projects & prior art.**
- Past hackathon / Smart-City-Challenge / Kaggle / capstone projects on **event-driven congestion, incident hotspot prediction, EMS/FSP placement, police deployment**. What they built, what judges rewarded, what failed.

**L. State-of-the-art & surveys (anchor the field).**
- Recent (2023–2026) surveys on spatio-temporal traffic forecasting, traffic-incident management, and prescriptive analytics for transportation; plus the canonical older references each survey leans on.

---

## OUTPUT FORMAT (use this exact structure)

For **each topic area A–L**, produce:

1. **A findings table** with columns:
   `Title | Type (paper/repo/dataset/system/blog) | Year | Venue/Org | Link | 1-line what-it-is | Method/keywords | Relevance to my data (High/Med/Low) | 5-day feasibility (Yes/Risky/No) | Needs external data? (Y/N) | How I'd use it here | Key limitation`
2. **A short prose synthesis** (5–10 sentences) of what the area means for my project: the recommended approach, the best 1–2 resources, and the main pitfall.

Then produce a **FINAL SYNTHESIS** section containing:
- **Top-10 must-use resources** across all areas (ranked), each with a one-line reason.
- **Recommended end-to-end architecture** (LEARNED → PRESCRIBED → VALIDATION → PRODUCT) naming the specific model, optimizer, simulator, and stack for each layer, justified by my data.
- **Recommended evaluation plan** given no action/outcome labels (exact metrics + how to compute on the provided data via time-split backtesting + simulation).
- **Novelty wedges** (3–5) that would impress a traffic-ops jury, each tied to a cited gap.
- **"DO-NOT-CLAIM" list** — the over-claims that would get me caught by domain experts (e.g., "model learned optimal manpower", "measured congestion reduction").
- **Risk register** — top failure modes + mitigations.
- **Open data/feature gaps** — what additional fields would unlock the full problem (framed as "future work", since I can't add external data now).

---

## QUALITY & VERIFICATION RULES

- **Real URLs only.** No fabricated papers, repos, authors, or numbers. If a number/claim can't be verified from the source, label it **[UNVERIFIED]**.
- Prefer **primary sources** (arXiv, ACM/IEEE/Elsevier, official docs, GitHub) over secondary blogs; use blogs/tutorials only for implementation help.
- Prefer **2020–2026**; include foundational classics where they still define practice (label as "foundational").
- **India / Bengaluru / global-South-relevant** sources get priority where they exist.
- For each repo: note **license, last-commit recency, and whether it runs** (dependencies, data format expected).
- Explicitly separate **descriptive vs forecasting vs prescriptive vs evaluation** sources — never blur them.
- Always answer the question: **"Can this be done using only the provided incident log, or does it need external data?"**

---

## SEARCH-QUERY BANK (run these; expand as needed)

**Google Scholar / arXiv (academic):**
- `spatio-temporal traffic incident occurrence prediction Poisson`
- `self-exciting point process Hawkes traffic accidents spatio-temporal`
- `traffic incident duration prediction survival analysis censored`
- `non-recurrent congestion prediction machine learning`
- `planned special event traffic forecasting demand`
- `maximal covering location problem emergency vehicle deployment`
- `freeway service patrol fleet location optimization`
- `ambulance location redeployment maximum expected coverage MEXCLP`
- `police patrol allocation optimization hotspot`
- `vehicle breakdown prediction urban road`
- `SUMO road closure diversion simulation what-if`
- `prescriptive analytics resource allocation forecast optimize transportation`
- `crime hotspot forecasting risk terrain modeling bias`  (for cautionary/critique angle)
- `survey spatio-temporal graph neural network traffic forecasting 2024`
- `evaluation forecast resource allocation without ground truth coverage simulation`

**GitHub / Papers-with-Code (code):**
- `traffic incident prediction`, `spatio-temporal forecasting traffic`, `hawkes process python`, `MCLP MEXCLP solver python`, `facility location optimization OR-Tools`, `freeway service patrol`, `ambulance location optimization`, `SUMO traci python tutorial`, `kepler.gl deck.gl traffic dashboard`, `getis ord gi star python esda`, `incident hotspot folium`.

**Kaggle / datasets (inspiration & benchmarking only — NOT for training):**
- `US Accidents dataset`, `traffic incidents`, `NYC events / road closures`, `EMS response times`, `vehicle breakdown`.

**Deployed-systems / industry (credibility benchmarking):**
- `ASTraM Bengaluru traffic police`, `Integrated Traffic Management System India e-challan`, `MapmyIndia Mappls traffic API events`, `smart city traffic control room dashboard India`, `digital twin traffic management city`.

---

## START

Begin with **Topic Area A** and proceed through **L**, then deliver the **FINAL SYNTHESIS**. Be exhaustive, cite everything, stay honest about what fits my actual incident-log data versus the idealized theme, and keep every recommendation inside a realistic 5-day, Python, CPU-friendly hackathon budget.
