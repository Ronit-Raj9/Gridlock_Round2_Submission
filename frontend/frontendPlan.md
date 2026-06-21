# Praharī — Frontend Design & Build Plan

> **Praharī** (प्रहरी — *sentinel / watchman*) — predictive incident **pre-positioning** console for the Bengaluru Traffic Police (BTP). Theme 2: Event / Incident-Driven Congestion ("Unplanned Micro-Events").
>
> Single source of truth for the frontend. The Next.js app lives directly at `frontend/`.
>
> **Design = Coinbase.** Light, white, **Coinbase Blue `#0052FF`**, big bold headlines, **pill buttons**, large rounded cards, **asset rows with sparklines** — the full Coinbase look, applied to every screen and feature below. Nothing is cut.

---

## 0. TL;DR (at a glance)

| | |
|---|---|
| **Framework** | Next.js 16 (App Router, React 19, RSC-first), TypeScript strict |
| **Look** | **Coinbase UI — light theme only** — white canvas, Coinbase Blue accent, pills, large rounded cards, asset rows, generous whitespace; map-first, clean. No dark mode. |
| **Map** | deck.gl (GPU layers) on Mappls Web SDK (prod) / MapLibre light style (contest) |
| **AI** | Vercel AI SDK v6 copilot, streaming, tool-calls, grounded citations, Sarvam voice |
| **State** | TanStack Query (server) + Zustand (client) + `nuqs` (URL) + SSE hook (live) |
| **Pages** | Command Center · Forecast · Deploy · Diversions · Incidents · Simulate · Briefing · Bandobast · Corridor · Analytics · Copilot · Settings · Login (+ Field PWA) |
| **Access** | Login/RBAC are designed (§7.13, §17) but **deferred** — for now the app opens **directly** to Command Center, no sign-in |
| **Backend** | Thin BFF over FastAPI (`backend/`) via REST + SSE — **zero ML/OR logic in the frontend** |
| **Non-negotiable** | Predict **roads / junctions / corridors — never persons**. Contest build = offline, dataset-only |

---

## 1. Product & users

Praharī turns the ML/OR core (`ml/`) into a decision surface for BTP. The core answers four questions; the UI makes each *actionable*:

1. **Where will incidents likely cluster?** (forecast → risk per corridor × shift, with conformal upper bound)
2. **Where do we put officers now?** (MEXCLP placement + Erlang-C staffing)
3. **If a corridor closes, how do we reroute + barricade?** (k-shortest-path diversion + IRC SP:55)
4. **How much better is this than business-as-usual?** (analytical what-if simulation)

### 1.1 Personas → primary screens

| Role (BTP) | Goal | Lands on | Key screens |
|---|---|---|---|
| **Control Room / TMC operator** | Watch the city, dispatch, triage incidents | **Command Center** | Command Center, Incidents, Diversions |
| **Traffic Inspector (TI)** — sub-division | Manage my 3–5 corridors this shift | **Forecast** (filtered) | Forecast, Deploy, Corridor detail, Briefing |
| **PSI / field officer & Home Guards** | "What's my assignment, navigate, report" | **Field PWA** | Field view (mobile) |
| **ACP / DCP (Traffic)** | Plan deployment, bandobast, approve | **Deploy / Bandobast** | Deploy, Bandobast, Simulate, Analytics |
| **Jt. Commissioner / Commissioner** | Strategic view, outcomes, accountability | **Analytics** | Analytics, Model transparency, Briefing |

### 1.2 The decision loop (every screen serves one step)

`SENSE` (forecast, live incidents) → `DECIDE` (deploy, divert, simulate) → `ACT` (briefing, orders, field) → `LEARN` (analytics, audit).

---

## 2. Design principles

1. **Map is the hero.** Decisions are spatial. Map-first screens with clean white panels (Coinbase cards) beside/over the map — not a wall of charts.
2. **Answer "what do I do now?"** Every view surfaces ranked **action rows** with a recommendation, not just charts. Charts justify; actions decide.
3. **Explainable by default.** Every recommendation shows **why** (drivers), a **confidence**, and an **override**. AI assists, humans decide.
4. **Coinbase-clean & calm.** White canvas, generous whitespace, one blue accent, big bold numbers. No glass, no glow, no neon. New/critical events earn attention (a red emphasis, a tint); nothing else competes.
5. **Snappy = trustworthy.** The UI never makes the operator wait: precomputed frames, optimistic updates, debounced re-solves, GPU rendering, skeletons over spinners.
6. **Honest scope.** Clearly label LEARNED (forecast) vs PRESCRIBED (placement/diversion/sim). Show "analytical estimate," show baselines, show the model card. Never overclaim.
7. **Degrade gracefully.** Offline (contest) → offline map style, template AI fallback, cached frames. Online (production) → Mappls live, LLM, SSE.

### 2.1 Ethical red lines (enforced in UI)

- **No person-level prediction or markers.** Risk is on **corridors / junctions / road segments** only. No "suspect," no person dots, no demographic layers. Hard product rule (predictive-policing red line) and a pitch differentiator.
- **Human-in-the-loop.** AI/optimizer outputs are *proposals* — require accept/override; log the decision.
- **Audit everything.** Every accepted recommendation writes to a tamper-evident (hash-chained) audit log, visible in Settings.
- **Data residency / DPDP.** No PII rendered; production data stays in-region (surfaced in Model Transparency page).

---

## 3. Brand & design language (Coinbase)

### 3.1 Brand

- **Name / wordmark:** `प्रहरी PRAHARĪ` — Latin wordmark in **General Sans** (Coinbase-Sans-like geometric grotesk); Devanagari lockup available.
- **Logo mark:** a simple **sentinel node** — one blue vertex on a faint road-network graph; flat, Coinbase-clean. Works as a 24px favicon and a map pin.
- **Tagline:** *"Hours before, not minutes after."*
- **Tone:** confident, trustworthy, public-service — the Coinbase fintech-trust register.

### 3.2 Color tokens — real Coinbase Design System (light theme only)

```css
/* ---- BRAND ---- */
--blue-500:#0052FF;   /* Coinbase Blue — primary, links, active nav, brand */
--blue-550:#014CEC;   /* pressed/hover */
--blue-tint:#EBF1FF;  /* soft fills, selected row */

/* ---- NEUTRALS (CDS) ---- */
--black:#0A0B0D;      /* headlines, black pill buttons, dark cards */
--white:#FFFFFF;
--gray-50:#F9FAFB;    /* bands / card fill */
--gray-100:#EEF0F3;   /* bands / hairline */
--gray-200:#DCDFE4;   /* borders, dividers */
--gray-500:#9397A0;   /* muted text */
--gray-700:#5B616E;   /* secondary / body text */
--gray-900:#1A1D21;

/* ---- SEMANTIC (CDS) ---- */
--green-500:#098551;  /* up / positive delta */
--red-500:#CF202F;    /* down / negative */
--amber-500:#ED702F;  /* warning */

/* ---- RISK RAMP (mapped onto the Coinbase palette — low→severe) ---- */
--risk-1:#098551;     /* very low (green)  */
--risk-2:#7CA80F;     /* low               */
--risk-3:#ED702F;     /* moderate (amber)  */
--risk-4:#E0531F;     /* high              */
--risk-5:#CF202F;     /* very high (red)   */
/* critical/escalating = red-500 + ring/weight emphasis + hatch (never color alone) */

/* ---- SURFACES ---- */
--bg:var(--white);        --band:var(--gray-50);
--surface:var(--white);   --surface-2:var(--gray-50);
--dark:var(--black);      --dark-fg:var(--white);   /* black contrast cards */
--text:var(--black); --text-2:var(--gray-700); --text-3:var(--gray-500);
--border:var(--gray-100); --border-strong:var(--gray-200);
--focus:0 0 0 3px rgba(0,82,255,.35);

/* ---- DATA-VIZ categorical (charts) ---- */
--viz: #0052FF #00D2FF #098551 #ED702F #CF202F #7C3AED #9397A0;
```

One blue accent, black/white/gray neutrals, green/red deltas, the signal risk ramp. **Light theme only — no dark mode.** Black is used only for text, pill buttons, and the occasional Coinbase-style accent card; every app surface stays white/gray. No gradients, no glow.

### 3.3 Typography

- **UI / display:** **General Sans** (Fontshare, OFL — closest free to Coinbase Sans; fallbacks Satoshi / Mona Sans). Big bold tight headlines (700, `-0.02em`); body 400/500 in `--text-2`.
- **Numbers:** **General Sans** with `font-variant-numeric: tabular-nums` (KPIs, prices, λ, %, times) — Coinbase renders figures in its own sans.
- **Kannada:** `Noto Sans Kannada` for `kn`. Optional mono (JetBrains Mono) only for raw coordinates.
- **Scale (rem):** 0.8125 / 0.875 / 1 / 1.125 / 1.25 / 1.5 / 2 / 2.5 / 3.25 / 4.5. Line-heights 1.1 (display) → 1.5 (body). Headings `text-wrap: balance`.

### 3.4 Spacing, radius, elevation, motion (Coinbase)

- **Grid:** 4px base. Component padding 8/12/16; section padding 80–112; container `max-w 1240px`.
- **Buttons = pills** (`rounded-full`): **Primary** (blue/white), **Dark** (black/white), **Secondary** (gray-100/black), **Ghost**. Height ~48px (lg 56).
- **Cards = large radius** (~20px, `rounded-[20px]`), soft shadow `0 2px 8px rgba(10,11,13,.06)`, white or gray-50. An **optional** Coinbase-style black accent card (like Coinbase's prices card) may be used sparingly within the light theme — or kept all-white. Pills = `full`.
- **Elevation:** soft shadows + hairline borders. **No glass, no glow.**
- **Motion:** durations `120 / 180 / 240ms`, easing `cubic-bezier(.2,.7,.2,1)`; subtle hover lift on cards/rows, smooth fades, gentle section reveals on the landing/login. Respect `prefers-reduced-motion`.

All tokens live in `styles/tokens.css`, exposed to Tailwind v4 via `@theme` (`bg-surface`, `text-2`, `text-risk-4`, `rounded-card`).

---

## 4. Tech stack (pinned)

| Layer | Choice | Why |
|---|---|---|
| Framework | **Next.js 16** App Router, React 19, TS strict | RSC, streaming SSR, route handlers as BFF |
| Styling | **Tailwind CSS v4** (`@theme` = CDS tokens) + `cva` + `tailwind-merge` + `clsx` | token-driven, pill/card variants |
| Components | **shadcn/ui** (Radix primitives) themed to Coinbase + `lucide-react` | accessible, ownable, themeable |
| Fonts | **General Sans** + Noto Sans Kannada (self-host) | closest free to Coinbase Sans |
| Map render | **deck.gl 9** (`@deck.gl/react`,`layers`,`aggregation-layers`,`geo-layers`) | GPU layers over 21 corridors + arcs + hexes |
| Basemap | **Mappls Web SDK** (prod) · **MapLibre GL 5** light style (contest) | BTP partner + offline-safe demo |
| Server state | **TanStack Query 5** + **TanStack Table 8** + **TanStack Virtual** | caching, prefetch, virtualized lists |
| Client state | **Zustand 5** | map/UI/scenario stores |
| URL state | **nuqs** | shareable `?date&shift&corridor` deep links |
| Live | native **EventSource** wrapped in `useSSE` | incident / alert / KPI push |
| AI | **Vercel AI SDK v6** (`ai`, `@ai-sdk/react`) | `useChat` streaming, tool UI, copilot |
| Charts | **Recharts** + **visx** (sparklines, forecast band) + **ECharts** (heatmap) | Coinbase-clean data viz |
| Forms/validate | **react-hook-form** + **zod** | bandobast/scenario forms |
| Animation | **Motion** (ex-Framer Motion) | subtle hover/reveal only |
| i18n | **next-intl** | EN + Kannada (kn-IN) |
| Auth | **Auth.js v5** (NextAuth) — Keycloak OIDC | RBAC by rank (deferred — see §7.13/§17) |
| Toasts/cmd | **sonner** + **cmdk** (command palette) | feedback + power-user nav |
| Contracts | **openapi-typescript** + **openapi-fetch** | types from FastAPI OpenAPI (zero drift) |
| Tooling | **pnpm** · **Biome** (lint+format) · **Vitest** + RTL · **Playwright** (e2e) · **Storybook 8** | speed + component dev |

---

## 5. Information architecture & routes

### 5.1 Site map

```
/login                         (auth)        Keycloak sign-in (Coinbase hero) — deferred
/                              Command Center  ← role-aware home
/forecast                      Risk Explorer
/deploy                        Deployment / Allocation Planner
/diversions                    Diversion & Barricade Planner
/incidents                     Live Incident Feed
/simulate                      What-if Simulation Lab
/briefing                      Shift Briefing (GenAI orders)
/bandobast                     Planned-Event Force Planner
/corridors/[id]                Corridor drill-down
/analytics                     Analytics & Model Performance
/copilot                       AI Copilot (full page; also a global drawer)
/settings                      Settings / Admin
   /settings/users               RBAC
   /settings/model               LiteLLM model + thresholds
   /settings/audit               Hash-chain audit log
   /settings/transparency        Model card / datasheet / DPDP
/field                         Field PWA (officer mobile view)
```

### 5.2 Route table (route → role gate → features)

> Auth is **deferred** — for now every route is open and the app opens directly. The role column is the intended production gate (§17).

| Route | Min role | Primary FEATURE_ROADMAP IDs |
|---|---|---|
| `/` | operator+ | F11 replay, F12 cards, F14 KPI, F15 alerts |
| `/forecast` | operator+ | F1 forecast, F2 conformal, F10 corridors, F30 why |
| `/deploy` | inspector+ | F3 MEXCLP, F4 Erlang, F31 confidence, F32 override |
| `/diversions` | operator+ | F5 diversion, F6 IRC SP:55 barricade |
| `/incidents` | operator+ | F15 alerts, F22 escalation |
| `/simulate` | inspector+ | F7 what-if, F13 inject-event |
| `/briefing` | inspector+ | F19 briefing, F33 grounded approve |
| `/bandobast` | ACP+ | F13/F27 force calculator |
| `/corridors/[id]` | operator+ | F10, F1, F4, F23 SOP-RAG |
| `/analytics` | DCP+ | model metrics, coverage/response trends |
| `/copilot` | operator+ | F20 chat, F21 actions, F24 voice |
| `/settings/*` | DCP/admin | F36 audit, F37 RBAC, F39 model card |

---

## 6. Global layout — App Shell (Coinbase-clean)

A persistent shell wraps every authenticated route (`app/(app)/layout.tsx`).

- **Sidebar (left, white, 64px → 240px):** icon nav; expands on hover/pin. Groups: *Operate* (Command, Incidents, Diversions), *Plan* (Forecast, Deploy, Simulate, Bandobast), *Decide* (Briefing, Copilot), *Review* (Analytics, Settings). Active item = **Coinbase-blue** left bar + blue label + `--blue-tint` fill.
- **Top bar (56px, white, hairline border):** wordmark · **global Date + Shift selector** (drives every screen, URL + Zustand) · **search pill** (`⌘K`, gray rounded-full) · **LIVE/connection pill** · **alerts bell** (count → incident drawer) · **copilot toggle** · **theme/lang** · **user menu** (role badge). On marketing/login, the full Coinbase horizontal nav (centered links + Sign-in gray pill + blue primary pill).
- **Content:** map-first pages render full-bleed with white cards beside/over the map; document pages (briefing, analytics, settings) use a centered max-width column.
- **Right drawer (380px):** swaps **Action Queue**, **Detail** (corridor/incident), **Copilot**. Solid white, `rounded-[20px]`, soft shadow. Resizable.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ ◉ PRAHARĪ   Fri 21 Jun · S2 14:00–22:00 ▾    (⌕ Search…)   ● LIVE  🔔3  ✦  ◍ DCP │
├──┬───────────────────────────────────────────────────────────────────────┬───┤
│ C│                                                                         │   │
│ F│                          PAGE CONTENT                                   │ R │
│ D│                     (map-first or document)                            │ I │
│ I│                                                                         │ G │
│ …│                                                                         │ H │
│ S│  Risk now ● elevated · 4 open incidents                                │ T │
└──┴───────────────────────────────────────────────────────────────────────┴───┘
```

---

## 7. Page specifications

Each page below: **purpose · wireframe · components · data · interactions**. Coinbase styling throughout (pills, rounded cards, asset rows, big-number headers).

### 7.1 Command Center  `/`  — the hero

**Purpose:** one glance = current risk, where units are, what's happening, what to do next.

```
┌ KPIs (BalanceHeader — big bold numbers) ────────────────┐        ┌ Action Queue ─┐
│ Coverage 90.4% ↑41   Resp 7.9m ↓4.2   Units 18   Inc 4  │        │ ① Deploy 2 →  │
└─────────────────────────────────────────────────────────┘        │   Hebbal  ▸why│
                                                                    │   conf 0.86   │
                 [ deck.gl MAP — Bengaluru (light) ]               │  (Assign)(Edit)│
        risk corridors (ramp) · unit pins · incident pulses        ├───────────────┤
                     · live diversion arcs                         │ ② Pre-position│
                                                                    │   Silk Board  │
┌ Legend ───────────────┐                         ┌ ✦ Copilot ◎ ┐  │ ③ Watch KR Pn │
│ risk ▁▂▃▄▅  ⦿unit  ◉inc│                         └─────────────┘  └───────────────┘
└───────────────────────┘
◀ 06:00 ░░░░░▓▓▓▓▓▓░░░░░ 22:00 ▶   ▷ play replay   ·   speed 1×        [time scrubber]
```

- **Components:** `MapCanvas` + layers (risk, units, incidents, diversions), `BalanceHeader`/`KpiStat`×5 (big tabular numbers + delta vs no-Praharī baseline), `ActionCard`/`ActionRow` queue (ranked, blue/gray pills), `MapLegend`, `LayerControl`, `TimeScrubber` (replay precomputed frames `frames.pkl` via `/frames`), `ConnectionPill`, `CopilotFab`.
- **Data:** `GET /frames?date` (Arrow, drives scrubber), `GET /forecast`, `GET /optimize` (or current allocation), SSE `/stream/alerts`.
- **Interactions:** scrub time → swap frame pointer (no recompute, no flicker); click corridor → right drawer = Corridor detail; click incident → Incident card; **Assign/Accept** → optimistic map update + toast + audit; copilot FAB → right drawer chat.

### 7.2 Forecast / Risk Explorer  `/forecast`

**Purpose:** predicted incident **risk per corridor × shift** with conformal **upper bound** + drivers. LEARNED layer.

```
┌───────────────────────────────┬───────────────────────────────────────────────┐
│                               │  Corridors by risk (S2)   [Point | Upper] tabs  │
│      [ MAP: risk choropleth ] │  ◉ Silk Board      ╱╲  HIGH   0.82  ↑ conf      │ ← AssetRow
│       corridors colored by λ  │  ◉ Hebbal Flyover  ╱╲  HIGH   0.74              │
│                               │  ◉ KR Puram        ╱   ELEV   0.61              │
│                               │  ┌ Forecast band — Silk Board (visx) ─────────┐ │
│                               │  │ λ + 90% conformal interval over the day     │ │
│                               │  │   PICP 0.92 · PAI 1.97 · P@5 0.624          │ │
│                               │  └──────────────────────────────────────────────┘│
│                               │  ▸ Why: recent-incident momentum, peak shift,  │
│                               │    weekday, rain-flag, planned-event-flag      │
└───────────────────────────────┴───────────────────────────────────────────────┘
```

- **Components:** `MapCanvas` (choropleth), `AssetRow` list (corridor · sparkline · `RiskBadge` · λ · `ConfidenceMeter`) virtualized + sortable, `ForecastBandChart` (visx), `WhyPanel`, `SegmentedTabs` (point/upper), model-quality chips (PICP, PAI, P@k).
- **Data:** `GET /forecast?date&shift`, `GET /corridors`.
- **Interactions:** select corridor (map ↔ list sync) → band + drivers update; toggle point vs robust upper bound; deep-link `?corridor=`. **Honest:** model beats baselines modestly — show the numbers straight.

### 7.3 Deployment / Allocation Planner  `/deploy`

**Purpose:** PRESCRIBED — given N units, **where** (MEXCLP) and **how many officers** per corridor (Erlang-C).

```
┌───────────────────────────────┬───────────────────────────────────────────────┐
│   [ MAP: unit pins draggable  │  Units (p)   [───●────] 18                      │
│     coverage rings · risk ]   │  Coverage τ  [──●─────] 6 min                   │
│                               │  ☑ Robust (use upper-bound demand)              │
│                               │  Fairness    [────●───] balance load            │
│                               │  Coverage 90.4% · Resp 7.9m · Gini 0.14         │
│                               │  ┌ Staffing (Erlang-C) ──────────────────────┐ │
│                               │  │ Corridor      Officers  Util  Queue(P_w)  │ │
│                               │  │ Silk Board       4      71%    0.18       │ │
│                               │  │ Hebbal           3      66%    0.12       │ │
│                               │  └────────────────────────────────────────────┘│
│                               │  ( Re-optimize )   ( Publish deployment → )     │
└───────────────────────────────┴───────────────────────────────────────────────┘
```

- **Components:** `MapCanvas` (draggable `UnitMarker`s + coverage rings via deck.gl), `UnitSlider`, `RobustToggle`, `FairnessSlider`, `StatDelta`, staffing `DataTable`, pill actions.
- **Data:** `POST /optimize {date,shift,p,tau,robust,vuln}` → `{placement, coverage_pct, exp_resp_min, gini}`; `GET /staffing?date&shift`.
- **Interactions:** control change → **debounced** `POST /optimize` (optimistic skeleton); drag a unit → local override → live `/simulate` re-score; **Publish** → briefing draft + audit. Show recommended-vs-override diff.

### 7.4 Diversion & Barricade Planner  `/diversions`

**Purpose:** corridor closes → primary detour + alternates + **IRC SP:55** barricade plan + signal preemption.

```
┌───────────────────────────────┬───────────────────────────────────────────────┐
│   [ MAP ]                     │  Close corridor:  [ Silk Board ▾ ]              │
│   ✕ closed (red)              │  From [Central Silk Bd]  To [HSR Layout]        │
│   ━ primary detour            │  Route steps (primary)        +3.4 km · +7 min  │
│   ┄ alternate 1/2             │   1. … 2. … 3. …                                │
│   ▣ barricade points          │  ┌ Barricades (IRC SP:55) ──────────────────┐ │
│   ◆ signal-preempt nodes      │  │ # Loc          Type        Cones  Officer │ │
│                               │  │ B1 jn @ …      Lane-close   12     2      │ │
│                               │  │ B2 ramp @ …    Diversion     8     1      │ │
│                               │  └────────────────────────────────────────────┘│
│                               │  Signal preempt: 4 junctions → green corridor   │
│                               │  ( Export barricade order — PDF )               │
└───────────────────────────────┴───────────────────────────────────────────────┘
```

- **Components:** `MapCanvas` (closed segment, `ArcLayer` detours, `BarricadeMarker`, preempt nodes), corridor/src/dst selectors, route-step list, barricade `DataTable`, `ExportMenu`.
- **Data:** `POST /divert {closed_corridor,src,dst}` → `{primary, alt, barricade, preempt}`.
- **Interactions:** pick closure → routes + barricades render; toggle alternates; export PDF order; "send to field" → Field + briefing.

### 7.5 Live Incident Feed  `/incidents`

**Purpose:** real-time triage of incoming incidents (SSE).

```
┌ Feed (live) ─────────┬─────────────────────────────┬ Detail ──────────────────┐
│ ◉ 14:22 Breakdown    │                             │ Vehicle breakdown        │
│   Silk Board · TIER2 │     [ MAP: selected         │ Corridor: Silk Board     │
│ ◉ 14:19 Waterlog     │       incident centered ]   │ Tier: 2 (escalating ↑)   │
│   KR Puram · TIER1   │     nearest units + ETA     │ Nearest unit: U-07 · 3m  │
│ ○ 14:05 Signal fail  │                             │ Suggested: divert + 1 PCR│
│   Hebbal · TIER1     │                             │ ( Acknowledge ) ( Assign )│
│ [filter: type/tier ▾]│                             │ ( Open diversion plan → )│
└──────────────────────┴─────────────────────────────┴──────────────────────────┘
```

- **Components:** virtualized `AlertCard`/`AssetRow` feed (new = brief tint, `aria-live`), `TierBadge`, filters, `MapCanvas` focus, `IncidentDetail` (nearest-unit ETA, suggested response), escalation banner.
- **Data:** SSE `/stream/alerts` (`incident.new`, `alert.tier`, `kpi.update`) merged into Query cache; `GET /corridors`.
- **Interactions:** click → center map + detail; **Acknowledge/Assign** (optimistic, audit); "Open diversion plan" deep-links `/diversions` prefilled.

### 7.6 What-if Simulation Lab  `/simulate`

**Purpose:** inject a hypothetical event; compare BAU vs Praharī (analytical Larson — labeled honestly).

```
┌───────────────────────────────┬───────────────────────────────────────────────┐
│  [ MAP: scenario overlay      │  Scenario builder                               │
│    injected event + re-solved │  Corridor  [ Chinnaswamy/MG Rd ▾ ]              │
│    placement + diversions ]   │  Magnitude [────●──] surge ×3                   │
│                               │  Time      [ 19:00 ]   Preset: ▶ RCB match-end │
│                               │  ( Inject & re-solve )                          │
│                               │  ┌ Outcome (analytical) ─────────────────────┐ │
│                               │  │              BAU        Praharī            │ │
│                               │  │ Coverage     48.9%  →   90.4%   ↑          │ │
│                               │  │ Resp (min)   12.1   →   7.9     ↓          │ │
│                               │  └────────────────────────────────────────────┘│
│                               │  Saved scenarios: A ▸  B ▸  ( compare A/B )     │
└───────────────────────────────┴───────────────────────────────────────────────┘
```

- **Components:** `ScenarioBuilder` (corridor, magnitude, time, **presets** incl. *RCB match-end* demo), `Inject` action, BAU-vs-Praharī `ResponseDeltaBar`/table, `ScenarioCard` (save/compare), "analytical estimate" disclaimer.
- **Data:** `POST /inject-event {corridor, magnitude}` → re-solved `{placement,…,diversion}`; `POST /simulate`.
- **Interactions:** inject → map + metrics update; save to `scenario-store`; A/B compare side-by-side.

### 7.7 Shift Briefing  `/briefing`

**Purpose:** GenAI shift orders from the optimizer JSON — verified, approvable, exportable.

```
┌ Briefing — Fri 21 Jun · Shift S2 ─────────────────  Verified ✓  EN | ಕನ್ನಡ ┐
│ Summary: 18 units across 21 corridors; priority Silk Board, Hebbal, KR Puram… │
│ Orders                                                                         │
│  • Silk Board — deploy 4 (2 PCR + 2 HG), watch 18:00–20:00 surge              │
│  • Hebbal Flyover — pre-position 3, ready diversion to Ring Rd                 │
│  • KR Puram — 2 + signal-preempt junctions 7,9                                 │
│ KPIs: coverage 90.4% · expected response 7.9 min · Gini 0.14                  │
│ ( Edit )   ( Approve & publish )   ( Export PDF )   ( Send to field )          │
└────────────────────────────────────────────────────────────────────────────────┘
```

- **Components:** `BriefingCard` document, `VerifiedBadge` (✓ when LLM output checks against optimizer JSON, else "Template (no model)"), language toggle, edit, approve, export, send.
- **Data:** `GET /briefing?date&shift` → `{summary_text, orders[]}` (LiteLLM or template fallback).
- **Interactions:** edit/approve (human-in-loop, audit); export PDF; offline → template briefing with a "Template" tag.

### 7.8 Bandobast / Planned-Event Force Planner  `/bandobast`

**Purpose:** plan force for a *planned* event (match, rally, festival) — the **force calculator** + pre-position plan.

- **Form:** venue (Chinnaswamy / Palace Grounds / …), expected crowd, start/end, event type → **force calculator** (officers, barricades, diversions, PCR vans) using crowd-to-force ratios + corridor risk uplift.
- **Output:** map plan (deploy zones, barricade ring, diversion arcs), staffing table, downloadable bandobast order. Reuses the **inject-planned-event** preview.
- **Components:** `EventForm` (rhf+zod), `ForceCalculator`, `MapCanvas` plan, `ExportMenu`. **Role:** ACP+.

### 7.9 Corridor detail  `/corridors/[id]`

Drill-down for one of the 21 corridors: mini-map (geometry), current deployment, risk **history** + forecast, live incidents on it, staffing, nearby corridors, **SOP / playbook** (pgvector RAG). Trend `Sparkline`s + `RiskTimeline`.

### 7.10 Analytics & Model Performance  `/analytics`

**Purpose:** outcomes for seniors + model honesty.

- **Sections:** KPI trends (coverage, response, Gini over time), **model performance** (forecast vs baselines: poisson-dev 1.087 vs naive/hist/uniform; PICP, PAI, P@k; ablation chart), incident pattern heatmap (type/corridor/shift), fairness, "with vs without Praharī" headline. Export PDF/CSV. Link to Transparency.
- **Components:** Recharts charts, `AblationChart`, `IncidentHeatmap` (ECharts), KPI blocks, `ExportMenu`.

### 7.11 AI Copilot  `/copilot` (+ global right-drawer)

Detailed in §12. Full page **and** a drawer (same component). Clean Coinbase styling (no glow): streamed answer, tool-run chips, **Sources** list, optional voice. Can highlight corridors / propose a deployment **for human review**.

### 7.12 Settings / Admin  `/settings/*`

- **/users** — RBAC by rank (assign roles, sub-division → corridors mapping).
- **/model** — active LLM via LiteLLM (Sonnet/Haiku/Flash), default τ / robust, risk thresholds, refresh cadence; **voice settings** (input on/off · spoken alerts off/critical/actionable · language · test mic/speaker).
- **/audit** — hash-chained decision log (who accepted/overrode what, when) + voice interactions, filterable, integrity badge.
- **/transparency** — embedded **Model Card** + **Datasheet** + DPDP note + "predicts roads, not persons" (trust page for judges).

### 7.13 Login  `/login`  *(deferred)*

Coinbase hero split: left = big bold headline (*"Be there before it happens."*) + gray sub-line + **blue "Sign in with BTP SSO" pill** (Keycloak OIDC); right = product mockup on a large gray rounded panel. Role-based redirect. Offline/demo → mock-session button.

> **Deferred — not wired up now.** The app opens **directly** to the Command Center with no sign-in. This page + Keycloak/RBAC (§17) are the production path, added later without restructuring (the `(app)` shell stays the same).

### 7.14 Field PWA  `/field` (mobile-first)

Installable PWA: **My assignment** (corridor, time, orders), **Navigate** (Mappls turn-by-turn), **Acknowledge**, **Report incident** (type + photo + auto-geotag → `/incidents`), **current diversions**. 44px targets, offline cache. **Primary voice input** (hold mic → "What's my corridor?" / "Any diversions near me?"; narrow tool allow-list — no publish from field without supervisor). TTS for assignment + critical alerts.

---

## 8. Component library (inventory)

Grouped under `components/`. Each is typed, Storybook-documented, with loading/empty/error states. Themed to Coinbase tokens (pills, `rounded-[20px]` cards, blue accent).

**`layout/`** — `AppShell` · `Sidebar` · `TopBar` · `MarketingNav` (landing/login) · `RightDrawer` · `CommandPalette` (cmdk) · `ShiftDateSelector` · `UserMenu` · `RoleBadge` · `ConnectionPill` · `Footer`

**`coinbase/`** (design-language primitives) — `Button` (`.Primary/.Dark/.Secondary/.Ghost`, pills) · `SegmentedTabs` (Tradable-style) · `AssetRow` (icon · name · sparkline · value · delta) · `BalanceHeader` (big number + delta + mini sparkline) · `FeatureCard` (rounded card + icon + heading + dark pill CTA) · `DarkCard` (black contrast card) · `DeltaText` (green/red) · `Sparkline`

**`map/`** — `MapCanvas` (Mappls/MapLibre + deck.gl bridge) · `DeckOverlay` · `layers/RiskLayer` · `layers/UnitLayer` · `layers/IncidentLayer` · `layers/DiversionArcLayer` · `layers/BarricadeLayer` · `layers/CoverageRingLayer` · `MapLegend` · `LayerControl` · `MapTooltip` · `TimeScrubber` · `MapBasemapSwitch`

**`cards/`** — `ActionCard` (recommendation + why + confidence + accept/override) · `KpiStat` · `AlertCard` · `BriefingCard` · `CorridorCard` · `ScenarioCard`

**`charts/`** — `RiskTimeline` (visx) · `ForecastBandChart` (line + conformal band) · `CoverageGauge` · `ResponseDeltaBar` · `GiniBar` · `AblationChart` · `IncidentHeatmap` (ECharts) · `Sparkline`

**`ai/`** — `CopilotPanel` · `ChatMessage` (markdown + streaming) · `ToolCallChip` · `CitationChip` · `VoiceButton` (Sarvam) · `SuggestedPrompts` · `VerifiedBadge`

**`controls/`** — `UnitSlider` · `RobustToggle` · `FairnessSlider` · `CoverageRadiusSlider` · `ScenarioBuilder` · `EventForm` · `PointUpperToggle`

**`data/`** — `DataTable` (TanStack Table + Virtual) · `RiskBadge` · `TierBadge` · `ConfidenceMeter` · `StatDelta` · `WhyPanel` · `ForceCalculator`

**`common/`** — `PageHeader` · `Section` · `Toolbar` · `Skeleton*` · `EmptyState` · `ErrorBoundary` · `ThemeToggle` · `LangToggle` · `ExportMenu` · `ConfirmDialog`

**`ui/`** — shadcn primitives themed to Coinbase (button=pill, dialog, dropdown, tabs, tooltip, popover, sheet, toast, slider, select, table, badge, skeleton, scroll-area, command…).

---

## 9. Map architecture (deep)

The map is `MapCanvas`, a **client-only** component (`dynamic(() => import('@/components/map/MapCanvas'), { ssr:false })`) — never SSR'd.

- **Renderer bridge:** deck.gl drives the visualization layers; the basemap is **Mappls Web SDK** in production (basemap + traffic + routing). For the **contest/offline** build, **MapLibre GL** with a **light cartographic offline style** (live tiles = disqualification). `MapBasemapSwitch` + `env` flag. Fallback: MapLibre renderer + Mappls **data** APIs (deck.gl-safe).
- **Light cartographic style:** light grey land, white roads, muted labels — Coinbase-clean. Corridors are the colored elements (risk fill + line weight).
- **Layers (deck.gl):**
  - `RiskLayer` — corridors as `PathLayer`/`GeoJsonLayer` colored by the risk ramp (or `H3HexagonLayer` for aggregated heat).
  - `UnitLayer` — `IconLayer` officer pins, sized by count; draggable in `/deploy`.
  - `CoverageRingLayer` — `ScatterplotLayer`/`PolygonLayer` coverage radii (τ).
  - `IncidentLayer` — `ScatterplotLayer`; critical = ring/pulse emphasis.
  - `DiversionArcLayer` — `ArcLayer` primary + alternates.
  - `BarricadeLayer` — `IconLayer` IRC SP:55 points.
- **Performance:** memoize layer instances; update via data props, not re-creation; binary/Arrow geometry; scrubber swaps the precomputed *frame pointer* (no recompute); debounce hover.
- **Interaction:** `onClick`/`onHover` → `map-store` selection → right drawer; `MapTooltip`; viewport in Zustand (shared across pages).

---

## 10. State management

Three tiers, clear owners — never mix.

1. **Server → TanStack Query.** All `/forecast /optimize /staffing /frames /corridors /briefing /divert` reads & mutations. Keys: `['forecast',date,shift]`, `['optimize',params]`, `['frames',date]`. RSC prefetch → hydrate; per-resource `staleTime`; optimistic mutations (accept/override/drag).
2. **Client → Zustand:** `ui-store` (drawer/which, density, lang, **voice input on/off · spokenAlerts off|critical|actionable — persisted**) · `map-store` (viewport, layers, selection, hover) · `scenario-store` (A/B, inject) · `deployment-store` (overrides + dirty diff) · `alert-store` (SSE incidents + unread + spoken-alert dedup).
3. **URL → `nuqs`:** `?date&shift&corridor&layer` — shareable, refresh-safe; global Date+Shift writes here.

**Live → `useSSE`:** one resilient `EventSource` to `/stream/alerts` (reconnect/backoff) → fan out to `alert-store` + invalidate Query keys (`kpi.update` → refetch).

---

## 11. Data layer & API client

- **Contract sync:** `openapi-typescript` over FastAPI `/openapi.json` → `lib/api/schema.d.ts`; `openapi-fetch` typed client. **No drift.**
- **BFF:** Next route handlers (`app/api/*`) for chat streaming, auth token, voice; `next.config.ts` rewrites `/api/py/:path* → http://backend:8000/:path*` (same-origin). Big geo → **Arrow** (`/frames`) via `apache-arrow`.
- **Domain mirror** (`types/domain.ts`, in sync with backend Pydantic + `ml/` contracts):

```ts
export type ShiftId = 1 | 2 | 3;                    // S1 06–14, S2 14–22, S3 22–06
export interface Corridor { id:string; name:string; centroid:[number,number]; zone:string }
export interface ForecastRow { corridor_id:string; lambda_point:number; lambda_upper:number; conf:number }
export interface OptimizeReq { date:string; shift:ShiftId; p:number; tau:number; robust:boolean; vuln?:number }
export interface OptimizeRes { placement:Record<string,number>; coverage_pct:number; exp_resp_min:number; gini:number }
export interface StaffingRow { corridor_id:string; c_required:number; utilization:number; p_wait:number }
export interface DivertReq { closed_corridor:string; src:string; dst:string }
export interface DivertRes { primary:RouteStep[]; alt:RouteStep[][]; barricade:Barricade[]; preempt:string[] }
export interface Barricade { id:string; location:[number,number]; type:string; cones:number; officers:number }
export interface SimRes { coverage:number; exp_resp:number; vs_baselines:{coverage:number; exp_resp:number} }
export interface Incident { id:string; corridor_id:string; type:string; tier:1|2|3; ts:string }
export interface Briefing { summary_text:string; orders:Order[]; grounded:boolean }
export interface Frame { risk:Record<string,number>; placement:Record<string,number>;
  coverage_pct:number; exp_resp_min:number; diversions:DivertRes|null; briefing:Briefing }
```

REST + SSE endpoints = PRODUCTION_STACK.md §10.2. **First pass:** local fixtures behind the same typed client; swap to FastAPI later (one file per resource).

---

## 12. AI-native layer (copilot)

- **Surface:** full page `/copilot` **and** a global right-drawer (same component). Clean Coinbase styling — no glow.
- **Engine:** Vercel AI SDK v6 `useChat`; `app/api/chat/route.ts` streams from **LiteLLM** (Claude Sonnet/Haiku, Gemini Flash) or proxies FastAPI `/chat`. SSE token streaming.
- **Tools (`ToolCallChip`):** `forecast_tool`, `optimize_tool`, `divert_tool`, `rag_tool` — local MCP on the backend. The copilot can **act on the map**: highlight corridors, propose a deployment (into `deployment-store` as a pending override), open a diversion plan — all for human review.
- **Grounding:** numeric answers show `CitationChip`s back to optimizer JSON / forecast rows; `VerifiedBadge`. Ungrounded numbers blocked server-side.
- **Voice:** `VoiceButton` → **Sarvam** STT (Kannada/English); optional TTS read-back. I/O adapters only; never auto-executes.
- **Offline:** no key → **template responses** + a visible "Template (no model)" tag.
- **Example prompts:** *"Where should I deploy 16 units for S2 tonight?"* · *"Why is Silk Board high risk?"* · *"Plan a diversion if KR Puram closes."* · *"Generate the 2 PM briefing in Kannada."*

---

## 13. File structure (complete)

```
frontend/
├── app/
│   ├── (auth)/{layout.tsx, login/page.tsx}
│   ├── (app)/                          # authenticated shell (RBAC-gated)
│   │   ├── layout.tsx                  # <AppShell>
│   │   ├── page.tsx                    # Command Center
│   │   ├── forecast/{page.tsx,loading.tsx}
│   │   ├── deploy/{page.tsx,loading.tsx}
│   │   ├── diversions/page.tsx
│   │   ├── incidents/page.tsx
│   │   ├── simulate/page.tsx
│   │   ├── briefing/page.tsx
│   │   ├── bandobast/page.tsx
│   │   ├── corridors/[id]/page.tsx
│   │   ├── analytics/page.tsx
│   │   ├── copilot/page.tsx
│   │   └── settings/{layout.tsx, users, model, audit, transparency}/page.tsx
│   ├── field/page.tsx                  # PWA officer view
│   ├── api/{chat, voice/stt, voice/tts, auth/[...nextauth], health}/route.ts
│   ├── layout.tsx · error.tsx · not-found.tsx · global-error.tsx · manifest.ts · globals.css
├── components/{ui, layout, coinbase, map, cards, charts, ai, controls, data, common}/
├── lib/
│   ├── api/{client, schema.d.ts, endpoints, queries, mutations, sse, arrow, fixtures}.ts
│   ├── map/{bridge, layers, colors, mappls, maplibre-light-style}.ts
│   ├── ai/{tools, prompts, copilot-actions}.ts
│   ├── voice/{stt-client, tts-client, alert-scripts}.ts
│   ├── auth.ts · rbac.ts · format.ts · risk.ts · constants.ts · env.ts · utils.ts(cn)
├── hooks/{useSSE, useShiftContext, useDebouncedQuery, useMapSelection, useReducedMotion, useVoiceInput, useSpokenAlerts}.ts
├── stores/{ui-store, map-store, scenario-store, deployment-store, alert-store}.ts
├── types/{domain.ts, api.ts}
├── config/{nav.ts, roles.ts, layers.ts, presets.ts}
├── messages/{en.json, kn.json}
├── styles/{tokens.css, globals.css}
├── public/{logo.svg, favicon, icons/, fonts/general-sans, offline-tiles/}
├── tests/{unit/**, e2e/**} · .storybook/
├── next.config.ts · tsconfig.json · biome.json · postcss.config.mjs
└── package.json · pnpm-lock.yaml · .env.example · Dockerfile · README.md
```

---

## 14. Theming & i18n

- **Light theme only** (Coinbase). Tokens drive everything (no hard-coded colors). The whole app is light/white — black appears only as text, pills, and optional accent cards. **No dark mode.**
- **i18n:** `next-intl`, locales `en` + `kn`. Briefing bilingual; `Intl` number/date formatting; Kannada font loaded only for `kn`.

## 15. Accessibility

WCAG 2.2 **AA**. Full keyboard nav + visible `focus-visible` ring (Coinbase blue); command palette for keyboard-first ops. Risk **never color-alone** — pair with label + pattern (colorblind-safe ramp). ARIA live regions for new incidents. Respect `prefers-reduced-motion`. 44px tap targets on Field. Screen-reader-tested critical flows.

## 16. Performance budget

Targets: first dashboard interactive **< 2.5s**; map first paint **< 1.5s**; control → optimistic feedback **< 150ms**, real re-solve **< 800ms**.

Tactics: RSC by default; map + charts are the only big client bundles, `dynamic(ssr:false)`; **precomputed frames** drive replay (no recompute on scrub); TanStack Query cache + prefetch + hydration; **debounce** optimize; **optimistic** accept/drag; deck.gl GPU layers + Arrow geometry; `next/font` self-hosted; route `loading.tsx` skeletons; image/icon optimization; Valkey-cached backend reads; CDN for static + tiles; min-instance backend.

## 17. Auth & RBAC

- **Auth.js v5** + **Keycloak** OIDC. Session in middleware; `(app)` gated; `/login` public.
- **RBAC matrix** (`config/roles.ts`): role → allowed routes + actions (only ACP+ publish bandobast; only DCP/admin see audit). Server-enforced **and** UI-gated. Role badge in top bar. Sub-division scopes a TI to their corridors.
- **Contest:** mock session (single demo role) so the build runs with no Keycloak.

## 18. Animation & micro-interactions (Coinbase-subtle)

Purposeful only. Hover lift on cards/rows; KPI value updates (plain or ≤180ms); new-incident **tint**; map arcs draw-on; panels/drawers spring in (Motion); pill press states; skeleton shimmer; gentle section reveals on the landing. All ≤ 240ms, reduced-motion aware. **No glow, no parallax, no decorative loops.**

## 19. Testing & Storybook

- **Storybook 8** — every component with states (loading/empty/error), the risk ramp, asset rows, map layers in isolation. The living design system.
- **Vitest + RTL** — stores, hooks, formatters, RBAC, contract types.
- **Playwright** — critical flows: scrub replay, run optimize, accept action, inject scenario, copilot stream, sign-in.
- **Contract test** — CI fails if `schema.d.ts` drifts from the backend OpenAPI.

## 20. Build sequence (phases → features)

| Phase | Ship | Features |
|---|---|---|
| **P0 Foundation** | Next 16 scaffold + Coinbase tokens/Tailwind + General Sans + shadcn themed (pills, rounded cards) + Coinbase primitives (`Button`, `AssetRow`, `BalanceHeader`, `SegmentedTabs`, `FeatureCard`, `DarkCard`) + AppShell + typed client (+ fixtures) + Query/Zustand providers | — |
| **P1 Map core** | `MapCanvas` (MapLibre light + deck.gl), RiskLayer + UnitLayer, viewport store, legend/layer control | F10 |
| **P2 Command Center** | BalanceHeader KPIs, replay `TimeScrubber` over `/frames`, ActionCard queue, right drawer | F11, F12, F14 |
| **P3 Forecast + Deploy** | Risk Explorer (asset rows + band + why), Deployment planner (sliders, optimize, staffing, override) | F1–F4, F30–F32 |
| **P4 Diversions + Incidents** | Diversion/barricade planner, live SSE feed, escalation | F5, F6, F15, F22 |
| **P5 Simulate + Briefing** | What-if lab (inject, A/B, presets), briefing (approve/export, bilingual) | F7, F13, F19, F33 |
| **P6 Copilot + Voice** | AI drawer/page (streaming, tools, sources, map-actions), Sarvam voice | F20, F21, F24 |
| **P7 Bandobast + Corridor + Analytics** | Force calculator, corridor drill-down + SOP-RAG, analytics & model performance | F23, F27, model |
| **P8 Auth + Settings + Field + Polish** | Keycloak/RBAC, settings (model/audit/transparency/voice), Field PWA, a11y/perf pass, Storybook | F36, F37, F39 |

Contest demo = **P0–P5** offline/dataset-only. P6–P8 = finale/production.

## 21. Demo "wow" moments (pitch)

1. **Replay the day** — drag the scrubber; risk + units + incidents update; KPIs count. "The whole shift in 5 seconds."
2. **Inject "RCB match-end" surge** — one click; placement + diversions re-solve; BAU 48.9%→90.4% coverage, 12.1→7.9 min, side-by-side.
3. **Ask the copilot** (Kannada, by voice) — *"ಇಂದು ರಾತ್ರಿ ಎಲ್ಲಿ ನಿಯೋಜಿಸಬೇಕು?"* → a deployment proposal rendered on the map, with sources.
4. **Assign an action** → optimistic map update → briefing draft → audit entry. The full human-in-loop loop in 10s.
5. **Transparency page** — "predicts roads, never persons" + beats-baselines metrics. Closes on trust.

## 22. Open decisions

- **Charts:** Recharts + visx (default) vs adding Tremor for KPI blocks. Sparklines = Recharts/visx.
- **Mappls ↔ deck.gl overlay** — verify deck overlays the Mappls renderer; else MapLibre renderer + Mappls data APIs (fallback planned).
- **Auth in contest** — mock session vs throwaway Keycloak; default mock.
- **Dark mode** — not building one. Light theme only.
- **Fonts** — General Sans / Noto = OFL, self-host ✓.

---

## Sources

- Visual reference: **Coinbase** (coinbase.com/en-in) + CDS tokens — [Mobbin palette](https://mobbin.com/colors/brand/coinbase) · [CDS colorsBase](https://docs.cdp.coinbase.com/sdks/cdp-sdks-v2/frontend/@coinbase/cdp-react/Variables/colorsBase) · [cds.coinbase.com](https://cds.coinbase.com/)
- Web Interface Guidelines — vercel-labs/web-interface-guidelines, via the `web-design-guidelines` skill.
- `frontend-design`, `vercel-react-best-practices`, `vercel-composition-patterns` skills (local).
- Fonts: **General Sans** / Satoshi / Mona Sans (free OFL; Coinbase Sans is custom).
```
