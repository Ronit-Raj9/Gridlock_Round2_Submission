"""Praharī — Streamlit + pydeck replay dashboard (Theme 2, Bengaluru).

Predictive incident PRE-positioning for Bengaluru traffic police. Incidents are
labelled "Unplanned Micro-Events" throughout (Theme-2 alignment).

OFFLINE-SAFE: everything reads from local artifacts; pydeck uses a token-free
basemap (map_style=None) so it renders with wifi off.

REPLAY: a pre-computed frames.pkl (app.precompute.build_frames) is loaded once with
@st.cache_data; the (date, shift) slider just INDEXES it (swap pointer, no recompute
-> no flicker). The live controls (#units, tau, robust, close-corridor, inject
planned event) call the PURE helpers in app.precompute (unit-tested headlessly).

All Streamlit calls live inside main() so a bare ``import app.dashboard`` never
needs a running server.
"""
from __future__ import annotations

import os
import pickle

import sys

import numpy as np
import pandas as pd

# --- path bootstrap: ml/ on path for `import src.*`, project root for `import app.*` ---
_APP = os.path.dirname(os.path.abspath(__file__))   # .../app
_PROJ = os.path.dirname(_APP)                         # .../Round_2
_ML = os.path.join(_PROJ, "ml")
for _p in (_ML, _PROJ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.config import PATHS, Cfg, SHIFT_LABELS, KNOWN_CHOKEPOINTS
import app.precompute as PC

# Bengaluru map center.
BLR_LAT, BLR_LON = 12.97, 77.59
EVENT_LABEL = "Unplanned Micro-Events"

# Planned-event presets (corridor chosen at runtime; this is just the label menu).
PLANNED_EVENTS = {
    "— none —": None,
    "Cricket match (Chinnaswamy / CBD)": "match",
    "Political rally": "rally",
    "Concert / festival": "concert",
    "VIP convoy": "vip",
}


# ---------------------------------------------------------------------------
# Cached loaders (run once; slider/control changes never re-read disk)
# ---------------------------------------------------------------------------

def _load_frames_uncached() -> dict:
    """Load frames.pkl; build it on the fly if missing (keeps the app runnable)."""
    if not os.path.exists(PATHS["frames"]):
        return PC.build_frames(Cfg())
    with open(PATHS["frames"], "rb") as fh:
        return pickle.load(fh)


def _load_context_uncached() -> dict:
    return PC.load_context(Cfg())


# ---------------------------------------------------------------------------
# pydeck layer builders (pure -> easy to reason about; UI just renders them)
# ---------------------------------------------------------------------------

def _risk_color(v: float, vmax: float):
    """Yellow->red ramp by relative risk (RGBA)."""
    t = 0.0 if vmax <= 0 else float(np.clip(v / vmax, 0.0, 1.0))
    r = int(220 * t + 250 * (1 - t))
    g = int(40 * t + 200 * (1 - t))
    b = 40
    return [r, g, b, 170]


def build_layers(ctx: dict, risk: dict, placement: dict, tau_min: float,
                 diversion: dict | None = None, closed_corridor: int | None = None,
                 injected_corridor: int | None = None):
    """Construct the pydeck layers for one frame. Returns (layers, tooltip)."""
    import pydeck as pdk

    corridors = ctx["corridors"]
    names = ctx["names"]
    vmax = max(risk.values()) if risk else 1.0

    # --- corridor risk points (radius + color by predicted micro-events) ---
    risk_rows = []
    for r in corridors.itertuples():
        cid = int(r.corridor_id)
        rv = float(risk.get(cid, 0.0))
        risk_rows.append({
            "corridor_id": cid, "name": r.name, "lat": r.lat, "lon": r.lon,
            "risk": round(rv, 1), "units": int(placement.get(cid, 0)),
            "radius": 200 + 130 * rv,
            "color": _risk_color(rv, vmax),
        })
    risk_df = pd.DataFrame(risk_rows)

    layers = []
    layers.append(pdk.Layer(
        "ScatterplotLayer", data=risk_df, get_position="[lon, lat]",
        get_radius="radius", get_fill_color="color", pickable=True, opacity=0.55,
        stroked=True, get_line_color=[60, 60, 60], line_width_min_pixels=1,
    ))

    # --- coverage radius (faint ring per staged unit, tau-scaled) ---
    cov_rows = [r for r in risk_rows if r["units"] > 0]
    if cov_rows:
        cov_df = pd.DataFrame(cov_rows)
        # haversine: tau_min * speed/60 km radius -> meters (visual cue only)
        radius_m = float(tau_min) * (ctx["cfg"].speed_kmph / 60.0) * 1000.0
        cov_df = cov_df.assign(cov_radius=radius_m)
        layers.append(pdk.Layer(
            "ScatterplotLayer", data=cov_df, get_position="[lon, lat]",
            get_radius="cov_radius", get_fill_color=[30, 144, 255, 22],
            stroked=True, get_line_color=[30, 144, 255, 90],
            line_width_min_pixels=1, pickable=False,
        ))

    # --- staged units (blue markers) ---
    if cov_rows:
        units_df = pd.DataFrame(cov_rows)
        layers.append(pdk.Layer(
            "ScatterplotLayer", data=units_df, get_position="[lon, lat]",
            get_radius=320, get_fill_color=[20, 90, 235, 230], pickable=True,
            stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2,
        ))

    # --- assignment arcs: each demand corridor -> its nearest staged unit ---
    arc_rows = _assignment_arcs(ctx, risk, placement)
    if arc_rows:
        arc_df = pd.DataFrame(arc_rows)
        layers.append(pdk.Layer(
            "ArcLayer", data=arc_df,
            get_source_position="[from_lon, from_lat]",
            get_target_position="[to_lon, to_lat]",
            get_source_color=[255, 165, 0, 120], get_target_color=[20, 90, 235, 160],
            get_width=2, pickable=False,
        ))

    # --- diversion route (PathLayer from corridor centroids) ---
    if diversion and diversion.get("primary"):
        path_rows = _diversion_paths(ctx, diversion)
        if path_rows:
            path_df = pd.DataFrame(path_rows)
            layers.append(pdk.Layer(
                "PathLayer", data=path_df, get_path="path",
                get_color="color", width_min_pixels=4, pickable=True,
            ))

    # --- highlight closed / injected corridor ---
    hl = []
    if closed_corridor is not None:
        hl.append({"cid": closed_corridor, "color": [200, 0, 0, 230], "tag": "CLOSED"})
    if injected_corridor is not None:
        hl.append({"cid": injected_corridor, "color": [148, 0, 211, 230],
                   "tag": "PLANNED EVENT"})
    if hl:
        rows = []
        for h in hl:
            row = corridors[corridors.corridor_id == h["cid"]]
            if len(row):
                rows.append({"lat": float(row.lat.iloc[0]), "lon": float(row.lon.iloc[0]),
                             "name": str(row.name.iloc[0]), "color": h["color"],
                             "tag": h["tag"]})
        if rows:
            layers.append(pdk.Layer(
                "ScatterplotLayer", data=pd.DataFrame(rows), get_position="[lon, lat]",
                get_radius=520, get_fill_color="color", pickable=True, opacity=0.6,
                stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=3,
            ))

    tooltip = {"html": "<b>{name}</b><br/>Predicted " + EVENT_LABEL
               + ": {risk}<br/>Units staged: {units}",
               "style": {"backgroundColor": "#1c1c1c", "color": "white"}}
    return layers, tooltip


def _centroid(ctx, cid):
    row = ctx["corridors"][ctx["corridors"].corridor_id == int(cid)]
    if not len(row):
        return None
    return float(row.lat.iloc[0]), float(row.lon.iloc[0])


def _assignment_arcs(ctx, risk, placement):
    """Arc each demand corridor to its nearest staged unit (by tt)."""
    tt = ctx["tt"]
    staged = [j for j, u in placement.items() if u > 0]
    if not staged:
        return []
    rows = []
    for cid, rv in risk.items():
        cid = int(cid)
        if rv <= 0 or cid in staged:
            continue
        j = min(staged, key=lambda s: tt[cid, s])
        a, b = _centroid(ctx, cid), _centroid(ctx, j)
        if a and b:
            rows.append({"from_lat": a[0], "from_lon": a[1],
                         "to_lat": b[0], "to_lon": b[1]})
    return rows


def _diversion_paths(ctx, diversion):
    """Turn diversion primary/alt corridor-id sequences into pydeck paths."""
    rows = []
    for key, color in (("primary", [0, 200, 0, 230]), ("alt", [0, 160, 255, 200])):
        seq = diversion.get(key) or []
        path = []
        for cid in seq:
            c = _centroid(ctx, cid)
            if c:
                path.append([c[1], c[0]])  # [lon, lat]
        if len(path) >= 2:
            rows.append({"path": path, "color": color, "kind": key})
    return rows


def _view_state():
    import pydeck as pdk
    return pdk.ViewState(latitude=BLR_LAT, longitude=BLR_LON, zoom=10.4,
                         pitch=35, bearing=0)


def make_deck(layers, tooltip):
    """Assemble an offline-safe pydeck Deck (no map token required)."""
    import pydeck as pdk
    return pdk.Deck(
        layers=layers, initial_view_state=_view_state(), tooltip=tooltip,
        map_style=None,  # token-free -> renders offline
    )


# ---------------------------------------------------------------------------
# KPI helpers
# ---------------------------------------------------------------------------

def kpi_block(coverage_pct, exp_resp_min, total_events, base_resp, base_cov):
    """Return display strings + deltas for the KPI strip."""
    d_resp = None if base_resp is None else round(base_resp - exp_resp_min, 1)
    d_cov = None if base_cov is None else round(coverage_pct - base_cov, 1)
    return {
        "events": int(round(total_events)),
        "coverage": f"{coverage_pct:.1f}%",
        "coverage_delta": (f"+{d_cov} pts vs no-action" if d_cov is not None else None),
        "resp": f"{exp_resp_min:.1f} min",
        "resp_delta": (f"-{d_resp} min vs no-action" if d_resp is not None else None),
    }


# ---------------------------------------------------------------------------
# MAIN UI (all st.* calls live here)
# ---------------------------------------------------------------------------

def main():
    import streamlit as st
    import pydeck as pdk  # noqa: F401 - imported for availability check

    st.set_page_config(page_title="Praharī — Predictive Pre-Positioning",
                       layout="wide", initial_sidebar_state="expanded")

    @st.cache_data(show_spinner=False)
    def load_frames():
        return _load_frames_uncached()

    @st.cache_resource(show_spinner=False)
    def load_context():
        return _load_context_uncached()

    bundle = load_frames()
    ctx = load_context()
    frames = bundle["frames"]
    meta = bundle["meta"]

    demo_dates = meta["demo_dates"]
    shifts = meta["shifts"]
    p_values = meta["p_values"]
    default_p = meta["default_p"]
    names = ctx["names"]

    # ---- HEADER ----
    st.title("Praharī — Predictive Incident Pre-Positioning")
    st.caption("Bengaluru Traffic Police · Theme 2 (Event/Incident-driven congestion) · "
               f"incidents shown as **{EVENT_LABEL}**. "
               "Recommendation for human approval, not a command.")

    # ---- SIDEBAR CONTROLS ----
    st.sidebar.header("Controls")
    st.sidebar.markdown("**Replay**")
    # one slider over (date, shift) demo timeline
    timeline = [(d, s) for d in demo_dates for s in shifts]
    labels = [f"{d} · {SHIFT_LABELS.get(s, s)}" for (d, s) in timeline]
    ti = st.sidebar.select_slider("Shift (replay)", options=list(range(len(timeline))),
                                  format_func=lambda i: labels[i], value=0)
    sel_date, sel_shift = timeline[ti]

    st.sidebar.markdown("**Response model**")
    p = st.sidebar.slider("# response units (budget p)", min_value=min(p_values),
                          max_value=max(p_values), value=int(default_p), step=2)
    tau = st.sidebar.slider("Coverage radius τ (min)", min_value=6.0, max_value=20.0,
                            value=float(meta.get("tau_min", 12.0)), step=2.0)
    robust = st.sidebar.checkbox("Robust demand (conformal upper)", value=True,
                                 help="Use lambda_upper (90th pct) vs lambda_point.")
    backend = st.sidebar.radio("Travel-time backend", ["haversine (offline)", "Mappls"],
                               index=0, help="Mappls = traffic-aware (needs token); "
                               "haversine is offline-safe.")
    if backend.startswith("Mappls") and not ctx["cfg"].USE_MAPPLS:
        st.sidebar.caption("Mappls disabled in config → using haversine (offline).")

    st.sidebar.markdown("**What-if**")
    close_opts = ["— none —"] + [f"{cid}: {names[cid]}" for cid in sorted(names)]
    close_sel = st.sidebar.selectbox("Close a corridor", close_opts, index=0)
    closed_cid = (int(close_sel.split(":")[0]) if close_sel != "— none —" else None)

    event_label_sel = st.sidebar.selectbox(
        "★ Inject Planned Event (rally / concert / VIP)", list(PLANNED_EVENTS.keys()),
        index=0)
    inject_cid = None
    if PLANNED_EVENTS[event_label_sel] is not None:
        inj_corr = st.sidebar.selectbox(
            "  event corridor", [f"{cid}: {names[cid]}" for cid in sorted(names)],
            index=_default_event_corridor(names))
        inject_cid = int(inj_corr.split(":")[0])

    # ---- RESOLVE THE CURRENT FRAME ----
    demand_col = "lambda_upper" if robust else "lambda_point"
    use_cache = (robust and abs(tau - meta.get("tau_min", 12.0)) < 1e-6
                 and (sel_date, sel_shift, p) in frames
                 and closed_cid is None and inject_cid is None
                 and not backend.startswith("Mappls"))

    if use_cache:
        fr = frames[(sel_date, sel_shift, p)]
        risk = fr["risk"]
        placement = fr["placement"]
        coverage_pct = fr["coverage_pct"]
        exp_resp_min = fr["exp_resp_min"]
        base_resp = fr["baseline_exp_resp_min"]
        base_cov = fr["baseline_coverage_pct"]
        briefing = fr["briefing"]
        diversion = None
        mode_note = "cached frame (instant)"
    else:
        demand = PC.demand_vector(ctx["forecast"], sel_date, sel_shift, ctx["n"],
                                  col=demand_col)
        base_na = PC.baseline_no_action(demand, ctx, p, tau_min=tau)
        diversion = None
        if inject_cid is not None:
            sol = PC.inject_planned_event(demand, ctx, inject_cid, p, tau_min=tau)
            diversion = sol.get("diversion")
        elif closed_cid is not None:
            sol = PC.close_corridor(demand, ctx, closed_cid, p, tau_min=tau)
            diversion = sol.get("diversion")
        else:
            sol = PC.solve_placement(demand, ctx, p, tau_min=tau)
        risk = {int(i): float(demand[i]) for i in range(ctx["n"])}
        if inject_cid is not None:
            risk[inject_cid] = float(sol.get("spike_to", risk.get(inject_cid, 0)))
        placement = sol["placement"]
        coverage_pct = sol["coverage_pct"]
        exp_resp_min = sol["exp_resp_min"]
        base_resp = base_na["exp_resp_min"]
        base_cov = base_na["coverage_pct"]
        payload = PC.briefing_payload(demand, sol, ctx, sel_date, sel_shift,
                                      baseline=base_na)
        if inject_cid is not None:
            payload["risk"][inject_cid] = risk[inject_cid]
        from src import briefing as BRIEF
        briefing = BRIEF.make_briefing(payload, use_llm=False)
        mode_note = "live re-solve"

    total_events = sum(risk.values())

    # ---- KPI STRIP ----
    kpis = kpi_block(coverage_pct, exp_resp_min, total_events, base_resp, base_cov)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Predicted {EVENT_LABEL}", kpis["events"])
    c2.metric("Coverage", kpis["coverage"], kpis["coverage_delta"])
    c3.metric("Expected response", kpis["resp"], kpis["resp_delta"],
              delta_color="inverse")
    c4.metric("Units staged", int(sum(placement.values())),
              f"of p={p}")

    # ---- MAP + LEFT RAIL ----
    left, right = st.columns([1, 2], gap="medium")

    with right:
        st.subheader(f"{sel_date} · {SHIFT_LABELS.get(sel_shift, sel_shift)}  "
                     f"· {mode_note}")
        layers, tooltip = build_layers(
            ctx, risk, placement, tau, diversion=diversion,
            closed_corridor=closed_cid, injected_corridor=inject_cid)
        st.pydeck_chart(make_deck(layers, tooltip), width="stretch")
        st.caption("Yellow→red = predicted micro-event intensity · blue = staged units "
                   "· orange arcs = nearest-unit assignment · green/blue path = diversion "
                   "· faint blue ring = coverage radius. Modeled, not measured.")
        if inject_cid is not None:
            st.info(f"★ Planned event injected at **{names[inject_cid]}** → demand spiked, "
                    f"MEXCLP staged a dedicated unit + reallocated the fleet. "
                    f"Barricade/diversion plan shown if available.")
        if closed_cid is not None:
            st.warning(f"Corridor **{names[closed_cid]}** closed → re-solved around it. "
                       + (f"Detour: {' → '.join(names[c] for c in diversion['primary'])}"
                          if diversion and diversion.get('primary') else
                          "No precomputed detour for this corridor."))

    with left:
        st.subheader("Action cards")
        st.markdown("_Ranked recommendations — Approve or Edit per corridor._")
        active = [o for o in briefing["orders"] if o["units_staged"] > 0]
        for o in active[:6]:
            with st.container(border=True):
                tag = ""
                if o["corridor_id"] == inject_cid:
                    tag = " 🟣 PLANNED EVENT"
                elif o["corridor_id"] == closed_cid:
                    tag = " 🔴 CLOSED"
                st.markdown(f"**{o['corridor']}**{tag}")
                st.write(o["text"])
                a, b = st.columns(2)
                a.button("✓ Approve", key=f"appr_{o['corridor_id']}",
                         width="stretch")
                b.button("✎ Edit", key=f"edit_{o['corridor_id']}",
                         width="stretch")
        if not active:
            st.write("No units staged for this frame.")

        with st.expander("Shift briefing (grounded text)", expanded=True):
            st.text(briefing["summary_text"])
            st.caption(f"Grounded check: "
                       f"{'PASS' if briefing['grounded'] else 'FAIL'} "
                       "(every number traced to source data).")

    # ---- FOOTER: model honesty + with/without ----
    with st.expander("Model notes & with-vs-without"):
        summ = meta.get("summary", {})
        st.markdown(
            "- **Learned vs prescribed:** forecast = learned incident intensity; "
            "placement/staffing/diversion = prescribed by optimization + queueing.\n"
            "- **With-vs-without (headline):** optimized vs no pre-positioning — "
            f"coverage {kpis['coverage']} ({kpis['coverage_delta']}), "
            f"response {kpis['resp']} ({kpis['resp_delta']}).\n"
            "- Response times are **modeled** (Larson 2-level approximation), not "
            "measured. Forecast is incident risk, not measured delay.\n"
            f"- Known Bengaluru chokepoints tracked for face-validity: "
            f"{', '.join(KNOWN_CHOKEPOINTS[:6])}…"
        )
        if summ.get("vs_baselines"):
            st.write("Baseline coverage comparison (mean demand):",
                     {k: round(v, 1) for k, v in summ["vs_baselines"].items()})


def _default_event_corridor(names: dict) -> int:
    """Default the planned-event corridor to a CBD-ish entry if present."""
    keys = sorted(names)
    for i, cid in enumerate(keys):
        if "CBD" in names[cid]:
            return i
    return 0


if __name__ == "__main__":
    main()
