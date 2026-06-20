# Deep-Research Prompt v2 — GAP-FILL (Theme 2: Event/Incident-Driven Congestion, Bengaluru "Gridlock")

> **Purpose.** v1 (`PS2_research_prompt.md`, areas **A–L**) already covered: local context/ASTraM, planned-event/few-shot, incident & duration forecasting, spatio-temporal/Hawkes/hotspot methods, facility-location optimization (MCLP/MEXCLP/FSP/ambulance/police), SUMO/BPR/betweenness simulation, no-label evaluation/OPE, dashboards/digital-twin, tooling, prior art, surveys. **Do NOT re-research those.** This v2 prompt targets the **missing dimensions** that decide whether the prototype actually *wins* and is *defensible/deployable*. Areas continue at **M–X**.
>
> **How to use.** Same as v1 — paste into a web-search-capable model; run all M–X for a broad sweep or each area separately for depth. Self-contained context + constraints + dataset reality are repeated below so it stands alone.

---

## ROLE & MISSION
You are a **senior transportation-AI analyst + ML engineer + OR specialist + hackathon-pitch coach**. Fill the gaps left by v1 so I can build and *present* the best possible 5-day prototype. **Every claim needs a real, working URL.** No invented sources; mark **[UNVERIFIED]** when unsure. Prefer 2020–2026 + foundational classics. Prioritize **5-day-feasible, Python/CPU, dataset-only** solutions, and **India/Bengaluru** relevance. For every source: structured record + honest "how I'd use it here" + limitation.

## CONTEXT (compressed)
Flipkart **Gridlock 2.0** hackathon, Bengaluru traffic, Round 2 = working prototype judged by **Bengaluru Traffic Police (BTP/ASTraM)** + **Flipkart** experts (domain experts — detect over-claiming). Partners: **MapmyIndia/Mappls** + BTP ASTraM. Theme 2 = forecast event-related traffic impact + recommend **manpower, barricading, diversion**; explicitly mentions **"historical AND real-time data."**

## DATASET REALITY (judge relevance vs THIS)
ASTraM incident/ops log, ~8,173×46, Bengaluru 2023-11→2024-04. ~60% `vehicle_breakdown`; planned-event-like ~2.4%; planned 5.7%/unplanned 94.3%. **No action/outcome labels** (`assigned_to_police_id` ~98% null; `resolved_*`/`end_datetime` 94–99% null; `closed_datetime` ~62% null). **No speed/volume/delay/queue/congestion measurement.** Good onset fields: lat/lon, `start_datetime`, `event_cause`, `corridor`(22), `police_station`(54), `zone`(10), `requires_road_closure`(8.3%), `priority`(High/Low). **Hotspots stable at corridor (Jaccard ≈0.83), unstable at junction (0.17, 69% null) → spatial unit = corridor.** Daily series weak serial dependence (acf lag-1 ≈0.27, lag-7 ≈0.20), **Monday dip = reporting/operational artifact**.

## LOCKED FRAMING (strengthen, don't relitigate)
LEARNED (LightGBM-Poisson corridor×time-bin intensity + NB/ZINB + Gi*/ST-DBSCAN + lifelines AFT clearance) → PRESCRIBED (MEXCLP in PuLP + MCLP/p-median via spopt) → VALIDATION (numpy Monte-Carlo vs no-action; SUMO stretch) → PRODUCT (Streamlit+pydeck control room).

## CONSTRAINT (critical, and partly an OPEN QUESTION)
Modeling uses **only the provided dataset**; external *datasets* may cause **disqualification**. **BUT** MapmyIndia/Mappls is an official **partner** and admin said teams may sign up for **free MapmyIndia API credits** — so partner-API *services* (routing/distance/traffic) are plausibly **allowed even though external datasets are not.** **Area P must resolve this boundary explicitly.** For every technique, still flag **NeedsExternalData (Y/N)** and give a defensible dataset-only fallback.

---

## NEW TOPIC AREAS TO RESEARCH (M–X)

**M. Pitch, demo craft, judging psychology & competitive field.**
- How hackathons judged by **government + corporate** panels actually score (innovation/feasibility/impact/clarity weightings); winning **demo scripts**, **slide arcs**, storytelling, live-demo failure-proofing, Q&A handling.
- **Anticipate the competitive field:** what will most teams build for this theme? How to avoid me-too and frame a defensible wedge. What specifically impresses **traffic-police** stakeholders.
- **Submission packaging:** repo structure, README, reproducibility, demo-video best practices, PPT structure for a prototype round, what deliverables top teams submit.

**N. Real-time / streaming framing on a historical dataset (honest).**
- Theme says "historical AND real-time." How to **demonstrate a real-time feel** from a static log honestly: event **replay / time-cursor simulation**, streaming inference, "now-cast" of next-N-hours risk.
- Lightweight online-inference architecture (batch-trained model + live scoring), and how production would ingest a real feed later (ASTraM/Mappls). What to claim vs not.

**O. Feature engineering depth + ALLOWED exogenous signals.**
- Best practices for **cyclical/temporal features** (hour/dow/month sin-cos, holiday flags, lags, rolling, EWMA), **spatial-lag features** (neighbor-corridor recent counts), and deriving **event/severity proxies from the log itself**.
- **Is a static Indian public-holiday / festival calendar an "external dataset"** (DQ risk) or an allowed feature? Find precedent/guidance; propose a defensible stance + dataset-only fallback (e.g., infer anomalous days from the log).
- Leakage-safe construction of all of the above for a corridor×time-bin model.

**P. MapmyIndia/Mappls PARTNER API — legitimacy + capabilities (resolve the boundary).**
- Exact Mappls API products relevant here: **Distance Matrix, Routing/Directions, Isochrone, Traffic, Geocoding/Places, Snap-to-road**; free-tier limits, auth, Python usage.
- Clarify (with any citable admin/partner statement) whether using partner APIs is **allowed/encouraged** vs counts as disqualifying external data. If allowed, how it cleanly solves the **road-network distance/travel-time** problem for MEXCLP/diversion (removing the OSM caveat).
- Dataset-only fallback if partner API is disallowed (haversine + assumed speed).

**Q. Uncertainty quantification & probabilistic forecasting.**
- **Prediction intervals for counts**: quantile regression / quantile loss (LightGBM), **conformal prediction** for count/Poisson models, Bayesian credible intervals, calibration of intervals.
- How to **present uncertainty to ops users** (don't deploy on a point estimate) and use it in **robust** resource placement.

**R. Manpower "HOW MANY" — queueing-theory staffing (the gap v1 left open).**
- Translating forecasted corridor incident **rate** into a **headcount/units** recommendation: **Erlang-C / M/M/c**, **square-root staffing law**, service-level (e.g., P(response < τ)) targeting, offered-load.
- Combining staffing (how many) with placement (where, from MEXCLP) and shift coverage; service-time assumptions when duration is censored.

**S. Diversion & barricading as concrete OUTPUTS (not just SUMO).**
- Algorithms to *produce* a diversion plan: **k-shortest-paths / alternative routing**, **isochrones / service areas**, contraction hierarchies, turn restrictions; how to render a recommended detour.
- **Barricade specification** as an output (where to place, type/count, IRC norms) tied to `requires_road_closure`/`priority`; **green-corridor / signal-preemption** automation as the action layer.
- Dataset-only vs partner-API (Mappls routing) vs OSM versions; flag each.

**T. Optimization under uncertainty & fairness/equity.**
- **Robust / stochastic / chance-constrained facility location** when demand is a noisy forecast; scenario-based MEXCLP; sensitivity to forecast error.
- **Multi-period / dynamic redeployment** formulation detail (shift-by-shift).
- **Equity/fairness constraints** in coverage (don't starve low-volume but vulnerable corridors) — formulations + the ethics narrative judges like.

**U. Ground-truthing & sanity validation WITHOUT labels.**
- Face-validity checks: do predicted hot corridors match **known Bengaluru chokepoints** (e.g., Silk Board, KR Puram, Hebbal, Marathahalli ORR)? How to cite known chokepoints for qualitative validation.
- Expert-in-the-loop validation, stress tests, ablations, residual diagnostics, stability checks — turning "no ground truth" into a credible validation story.

**V. Deployment / MLOps / governance / privacy.**
- Productionization story: retraining cadence, **model card / datasheet**, monitoring & drift detection, human-in-the-loop, cost; how it plugs into **ASTraM / Mappls** in production.
- **Privacy / data governance**: anonymized vehicle/officer IDs, India **DPDP Act** considerations, what a police-facing system must respect. Light security note.

**W. GenAI / LLM augmentation (modern wow-factor — likely valued by Flipkart jury).**
- **Natural-language officer alerts / shift briefings** auto-generated from forecasts; **control-room copilot**; **RAG over BTP SOPs / FHWA playbooks**; scenario narration; turning optimizer output into plain-language orders.
- Feasibility in 5 days, which models (cost/latency), pitfalls (hallucination in ops context), and how to keep it grounded/safe. Honest "assist, not decide" framing.

**X. Data-quality remediation inside modeling.**
- Handling the **Monday-dip / reporting artifacts** and **reporting/selection bias** in the model (transfer from crime-forecasting bias-correction); robustness to structural missingness; de-duplication; timestamp-error handling — so the forecast reflects *incidents*, not *reporting behavior*.

---

## OUTPUT FORMAT (per area M–X)
1. **Findings table:** `Title | Type | Year | Venue/Org | Link(real URL) | 1-line what | Method/keywords | Relevance (H/M/L) | 5-day feasibility (Y/Risky/N) | Needs external data? (Y/N) | How I'd use it here | Key limitation`.
2. **5–10 line synthesis** (best approach + best 1–2 resources + main pitfall).

Then a **GAP-FILL SYNTHESIS**:
- **Top extras to add to the prototype** (ranked) beyond the v1 architecture, each with effort vs payoff.
- **Resolved decisions:** (a) MapmyIndia-partner-API allowed? (with citation), (b) holiday calendar allowed?, (c) how to demo "real-time", (d) how to output "how many" + "where to divert/barricade".
- **Updated DO-NOT-CLAIM additions** and **risk additions**.
- **Pitch outline** (slide-by-slide) + **demo script** tuned to a BTP/Flipkart jury.

## QUALITY & VERIFICATION RULES
Real URLs only; no fabrication; **[UNVERIFIED]** when unsure. Primary sources > blogs (blogs only for how-to). 2020–2026 + foundational. India/Bengaluru priority. Repos: license + last-commit + runs? For every method answer **"dataset-only, partner-API, or external?"** Keep everything inside a 5-day Python/CPU budget.

## SEARCH-QUERY BANK (run; expand)
- Pitch/judging: `hackathon judging criteria government jury`, `winning hackathon demo pitch structure`, `data science hackathon storytelling judges`, `smart city hackathon winning projects traffic`.
- Real-time: `streaming inference batch trained model replay`, `nowcasting incident risk real-time`, `event log replay simulation dashboard`.
- Features: `cyclical time features sin cos machine learning`, `is public holiday calendar feature external data`, `spatial lag features count prediction`, `python holidays library India`.
- MapmyIndia: `Mappls API distance matrix isochrone documentation`, `MapmyIndia routing API free credits`, `mappls traffic API`, `mappls python sdk github`.
- Uncertainty: `LightGBM quantile regression prediction interval`, `conformal prediction count Poisson`, `MAPIE conformal python`, `calibration prediction intervals`.
- Staffing: `Erlang C staffing service level`, `square root staffing law`, `M/M/c queue staffing emergency response`, `offered load staffing police`.
- Diversion/barricade: `k shortest paths alternative routes networkx`, `isochrone service area routing`, `IRC traffic diversion barricading norms India`, `emergency vehicle signal preemption`.
- Robust/fair opt: `robust facility location demand uncertainty`, `chance constrained covering location`, `equity fairness facility location coverage`, `dynamic ambulance redeployment multi-period`.
- Ground-truth: `Bengaluru traffic chokepoints Silk Board KR Puram`, `face validity model validation no ground truth`, `expert in the loop validation`.
- MLOps/privacy: `ML model card datasheet`, `concept drift detection monitoring`, `India DPDP Act data governance`, `mlops retraining pipeline lightweight`.
- GenAI: `LLM RAG standard operating procedures`, `LLM generate operational alerts grounded`, `control room copilot LLM traffic`, `LLM hallucination mitigation grounding`.
- Data quality: `reporting bias correction crime forecasting`, `selection bias incident data model`, `handling missing not at random modeling`.

## START
Begin at **Area M**, proceed through **X**, then deliver the **GAP-FILL SYNTHESIS**. Be exhaustive, cite everything, stay honest about dataset-only vs partner-API vs external, and keep every recommendation inside a 5-day Python/CPU hackathon budget. Explicitly **resolve the MapmyIndia-partner-API and holiday-calendar boundary questions** — they materially change the architecture.
