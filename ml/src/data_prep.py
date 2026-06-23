"""Data pipeline: ASTraM event log -> clean complete corridor x date x shift panel.

`build_panel(cfg)` is decorated with joblib.Memory so it runs once and caches by
the (data-relevant) cfg knobs. Changing a feature/model knob leaves this cached
(instant). Steps (per IMPLEMENTATION_PLAN.md s3):

  1. load CSV
  2. IST parse (format='mixed', UTC->Asia/Kolkata) + drop NaT
  3. timestamp QA: flag/clip midnight-batch pile-ups
  4. dedup: exact (lat,lon,start,corridor) + near-dup within cfg.dedup_min (same
     corridor+event_cause)
  5. keep 21 NAMED corridors (corridor_id 0..20 by sorted name); snap
     'Non-corridor' (+ NaN-corridor) rows to nearest named centroid via
     sklearn.neighbors.BallTree(metric='haversine')
  6. centroids = median(lat), median(lon) per corridor -> write corridors.csv
  7. 3x8h shift bins (cfg.shifts) -> (date, shift_id)
  8. complete panel: 21 x dates x 3, 0-filled
  9. severity aggs: n_road_closure, n_priority_high, breakdown_share,
     dominant_cause
 10. reporting exposure r = robust median(dow,shift)/median(ref) at city level

Output: artifacts/panel.parquet + artifacts/corridors.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from joblib import Memory
from sklearn.neighbors import BallTree

from src.config import PATHS, N_SHIFTS, KNOWN_CHOKEPOINT_COORDS
from src import contracts as C

_EARTH_R_KM = 6371.0088


def _haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Vectorized haversine great-circle distance in km (inputs in degrees)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return _EARTH_R_KM * 2 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def _corridor_criticality(centroids: pd.DataFrame, k: int = 4) -> pd.DataFrame:
    """Add two STATIC criticality columns to the corridor centroids table.

    betweenness        : networkx betweenness_centrality over an undirected k-NN
                         graph (BallTree haversine, k neighbours) of the corridor
                         centroids. High => the corridor is a topological hub whose
                         removal most disconnects the corridor network.
    dist_bottleneck_km : haversine km from each centroid to the NEAREST known
                         Bengaluru bottleneck (config.KNOWN_CHOKEPOINT_COORDS).

    Both are leakage-safe (pure geometry/topology). NaN-guarded with fillna(0.0).
    """
    import networkx as nx

    cents = centroids.reset_index(drop=True).copy()
    n = len(cents)
    ids = cents["corridor_id"].astype(int).to_numpy()

    # --- betweenness over k-NN haversine graph ---
    rad = np.deg2rad(cents[["lat", "lon"]].to_numpy())
    G = nx.Graph()
    G.add_nodes_from([int(c) for c in ids])
    if n >= 2:
        tree = BallTree(rad, metric="haversine")
        kk = min(k + 1, n)
        dist, nn = tree.query(rad, k=kk)  # dist in radians
        for i in range(n):
            for jpos in range(1, kk):     # skip self (col 0)
                j = int(nn[i, jpos])
                if j == i:
                    continue
                w = float(dist[i, jpos]) * _EARTH_R_KM  # edge weight = km
                G.add_edge(int(ids[i]), int(ids[j]), weight=max(w, 1e-6))
        bc = nx.betweenness_centrality(G, weight="weight", normalized=True)
    else:
        bc = {int(c): 0.0 for c in ids}
    cents["betweenness"] = cents["corridor_id"].astype(int).map(bc).fillna(0.0).astype(float)

    # --- distance to nearest known bottleneck ---
    if KNOWN_CHOKEPOINT_COORDS:
        bn = np.array([(la, lo) for _, la, lo in KNOWN_CHOKEPOINT_COORDS], dtype=float)
        clat = cents["lat"].to_numpy()[:, None]
        clon = cents["lon"].to_numpy()[:, None]
        dmat = _haversine_km(clat, clon, bn[:, 0][None, :], bn[:, 1][None, :])
        cents["dist_bottleneck_km"] = dmat.min(axis=1)
    else:
        cents["dist_bottleneck_km"] = 0.0
    cents["dist_bottleneck_km"] = cents["dist_bottleneck_km"].fillna(0.0).round(4).astype(float)
    cents["betweenness"] = cents["betweenness"].round(6)
    return cents

_mem = Memory(PATHS["cache"], verbose=0)

_NON_CORRIDOR = {"Non-corridor"}
# Valid Bengaluru bounding box (drop anything outside).
_LAT_MIN, _LAT_MAX = 12.6, 13.5
_LON_MIN, _LON_MAX = 77.2, 77.9


def _load_raw(cfg) -> pd.DataFrame:
    df = pd.read_csv(PATHS["data_csv"], low_memory=False)
    return df


def _parse_ist(df: pd.DataFrame) -> pd.DataFrame:
    ts = pd.to_datetime(df["start_datetime"], format="mixed", utc=True, errors="coerce")
    df = df.assign(_ts_utc=ts)
    df = df[df["_ts_utc"].notna()].copy()
    df["_ts"] = df["_ts_utc"].dt.tz_convert("Asia/Kolkata")
    return df


def _timestamp_qa(df: pd.DataFrame) -> pd.DataFrame:
    """Flag midnight-batch pile-ups (exact 00:00:00 in UTC or IST).

    These are reporting artifacts (bulk back-entry) that distort shift bins. We
    flag them; if a single (date) has an outsized exact-midnight pile we keep the
    rows (they are real incidents) but the flag is available downstream. No drop
    here beyond NaT — the dataset has ~0 exact-midnight rows in practice, so this
    is defensive.
    """
    sec_zero = (df["_ts"].dt.hour == 0) & (df["_ts"].dt.minute == 0) & (df["_ts"].dt.second == 0)
    df["_midnight_batch"] = sec_zero.to_numpy()
    return df


def _dedup(df: pd.DataFrame, cfg) -> pd.DataFrame:
    n0 = len(df)
    # exact dup
    df = df.drop_duplicates(subset=["latitude", "longitude", "start_datetime", "corridor"]).copy()
    n_exact = n0 - len(df)
    # near-dup: same corridor + event_cause within cfg.dedup_min minutes
    df = df.sort_values(["corridor", "event_cause", "_ts"]).reset_index(drop=True)
    win = pd.Timedelta(minutes=int(cfg.dedup_min))
    grp_key = df["corridor"].astype(str) + "||" + df["event_cause"].astype(str)
    keep = np.ones(len(df), dtype=bool)
    last_key = None
    last_t = None
    for i in range(len(df)):
        k = grp_key.iloc[i]
        t = df["_ts"].iloc[i]
        if k == last_key and last_t is not None and (t - last_t) <= win:
            keep[i] = False
        else:
            last_key = k
            last_t = t
    df = df[keep].copy()
    n_near = (n0 - n_exact) - len(df)
    df.attrs["dedup_exact"] = int(n_exact)
    df.attrs["dedup_near"] = int(n_near)
    return df


def _filter_coords(df: pd.DataFrame) -> pd.DataFrame:
    m = (
        df["latitude"].between(_LAT_MIN, _LAT_MAX)
        & df["longitude"].between(_LON_MIN, _LON_MAX)
    )
    return df[m].copy()


def _named_corridors(df: pd.DataFrame) -> list[str]:
    vals = [c for c in df["corridor"].dropna().unique() if c not in _NON_CORRIDOR]
    return sorted(vals)


def _centroids(df_named: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """Median lat/lon per named corridor + modal zone / police_station."""
    rows = []
    for cid, name in enumerate(names):
        sub = df_named[df_named["corridor"] == name]
        lat = float(sub["latitude"].median())
        lon = float(sub["longitude"].median())
        zone = _mode_or_unknown(sub["zone"])
        ps = _mode_or_unknown(sub["police_station"])
        rows.append({"corridor_id": cid, "name": name, "lat": lat, "lon": lon,
                     "zone": zone, "police_station": ps})
    return pd.DataFrame(rows)


def _mode_or_unknown(s: pd.Series) -> str:
    s = s.dropna()
    if len(s) == 0:
        return "Unknown"
    m = s.mode()
    return str(m.iloc[0]) if len(m) else "Unknown"


def _snap_noncorridor(df: pd.DataFrame, names: list[str], centroids: pd.DataFrame,
                      cfg) -> pd.DataFrame:
    """Assign every row a corridor_id; snap Non-corridor/NaN rows to nearest
    named centroid via BallTree(haversine) on radians. Vectorized.
    """
    name_to_id = {n: i for i, n in enumerate(names)}
    cid = df["corridor"].map(name_to_id)
    is_named = cid.notna()

    if cfg.snap_noncorridor:
        # snap everything not already a named corridor
        snap_mask = ~is_named
    else:
        # only snap explicit Non-corridor; drop NaN-corridor rows
        snap_mask = df["corridor"].isin(_NON_CORRIDOR)
        df = df[is_named | snap_mask].copy()
        cid = df["corridor"].map(name_to_id)
        is_named = cid.notna()
        snap_mask = (~is_named)

    df = df.copy()
    df["corridor_id"] = cid

    if snap_mask.any():
        cent_rad = np.deg2rad(centroids[["lat", "lon"]].to_numpy())
        tree = BallTree(cent_rad, metric="haversine")
        pts = np.deg2rad(df.loc[snap_mask, ["latitude", "longitude"]].to_numpy())
        _, nn = tree.query(pts, k=1)
        df.loc[snap_mask, "corridor_id"] = nn[:, 0]

    df["corridor_id"] = df["corridor_id"].astype(int)
    return df


def _shift_id(ts: pd.Series, shifts: tuple) -> pd.Series:
    """Map IST hour to shift_id 0..N-1 given shift start hours.

    Default shifts=(6,14,22): S0 06-14, S1 14-22, S2 22-06 (wraps midnight).
    Generic: for sorted starts, hour belongs to the latest start <= hour, with
    the wrap segment (after last start, before first start) = the last shift.
    """
    hours = ts.dt.hour.to_numpy()
    starts = np.array(sorted(shifts))
    n = len(starts)
    sid = np.full(len(hours), n - 1, dtype=int)  # default = wrap shift (last)
    for i, h in enumerate(hours):
        assigned = n - 1
        for s_idx in range(n):
            lo = starts[s_idx]
            hi = starts[s_idx + 1] if s_idx + 1 < n else 24
            if lo <= h < hi:
                assigned = s_idx
                break
        # wrap: hour before first start belongs to last shift
        if h < starts[0]:
            assigned = n - 1
        sid[i] = assigned
    # the date a shift belongs to: the wrap shift spanning [last_start,24)+[0,first_start)
    # we anchor each incident to the calendar date of its IST timestamp's "shift day".
    return pd.Series(sid, index=ts.index)


def _shift_day(ts: pd.Series, shifts: tuple, sid: pd.Series) -> pd.Series:
    """Assign the calendar date a shift belongs to.

    For the wrap (last) shift that starts at e.g. 22:00 and runs to 06:00, hours
    00:00-06:00 of calendar day D belong to the shift that *started* on day D-1.
    We anchor the panel date to the shift's START day so a night shift is one
    contiguous (date, shift) cell.
    """
    starts = sorted(shifts)
    first = starts[0]
    last = starts[-1]
    dates = ts.dt.normalize()
    hours = ts.dt.hour.to_numpy()
    is_wrap = (sid.to_numpy() == (len(starts) - 1))
    pre_dawn = hours < first
    # rows in the wrap shift AND before the first start belong to previous day
    shift_back = is_wrap & pre_dawn
    out = dates.copy()
    out[shift_back] = out[shift_back] - pd.Timedelta(days=1)
    return out.dt.tz_localize(None).dt.normalize()


def _text_cell_aggs(df: pd.DataFrame) -> pd.DataFrame:
    """Per-event BILINGUAL (English + Kannada-script + Kanglish) concept flags from
    description+address. Summed per cell downstream so the FORECAST model sees the
    SAME multilingual free-text signal the severity/clearance models do. Single
    source of truth for the lexicon = severity._TXT_KEYWORDS (no drift).
    """
    from src.severity import _TXT_KEYWORDS, _has_kannada

    desc = df["description"].fillna("").astype(str)
    low = (desc + " " + df["address"].fillna("").astype(str)).str.lower()
    out = pd.DataFrame(index=df.index)
    for concept, kws in _TXT_KEYWORDS.items():           # kw_closure -> n_txt_closure
        out["n_txt_" + concept[3:]] = low.apply(
            lambda t, kws=kws: int(any(k in t for k in kws))
        )
    out["n_kannada"] = desc.apply(_has_kannada)
    return out[C.TEXT_PANEL_COLS]                          # fixed contract order


def _build_complete_panel(df: pd.DataFrame, names: list[str], cfg) -> pd.DataFrame:
    sid = _shift_id(df["_ts"], cfg.shifts)
    df = df.assign(shift_id=sid.to_numpy())
    df["date"] = _shift_day(df["_ts"], cfg.shifts, sid)

    # per-cell aggregations
    df["_is_closure"] = df["requires_road_closure"].astype(bool).astype(int)
    df["_is_high"] = (df["priority"].astype(str) == "High").astype(int)
    df["_is_breakdown"] = (df["event_cause"].astype(str) == "vehicle_breakdown").astype(int)
    df = pd.concat([df, _text_cell_aggs(df)], axis=1)     # bilingual text flags

    g = df.groupby(["corridor_id", "date", "shift_id"], observed=True)
    base = g.agg(
        n_incidents=("id", "size"),
        n_road_closure=("_is_closure", "sum"),
        n_priority_high=("_is_high", "sum"),
        n_breakdown=("_is_breakdown", "sum"),
    )
    agg = base.join(g[C.TEXT_PANEL_COLS].sum()).reset_index()
    # dominant cause per cell
    dom = (
        df.groupby(["corridor_id", "date", "shift_id"], observed=True)["event_cause"]
        .agg(lambda s: s.dropna().mode().iloc[0] if len(s.dropna().mode()) else "unknown")
        .reset_index()
        .rename(columns={"event_cause": "dominant_cause"})
    )
    agg = agg.merge(dom, on=["corridor_id", "date", "shift_id"], how="left")

    # complete grid: 21 corridors x all dates x N shifts
    all_dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    grid = pd.MultiIndex.from_product(
        [range(len(names)), all_dates, range(N_SHIFTS)],
        names=["corridor_id", "date", "shift_id"],
    ).to_frame(index=False)
    panel = grid.merge(agg, on=["corridor_id", "date", "shift_id"], how="left")

    for col in ["n_incidents", "n_road_closure", "n_priority_high", "n_breakdown",
                *C.TEXT_PANEL_COLS]:
        panel[col] = panel[col].fillna(0).astype(int)
    panel["dominant_cause"] = panel["dominant_cause"].fillna("none")
    panel["breakdown_share"] = np.where(
        panel["n_incidents"] > 0, panel["n_breakdown"] / panel["n_incidents"], 0.0
    )
    return panel


def _reporting_exposure(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    """City-level robust reporting exposure r_{dow,shift}.

    r = median city count for (dow, shift) / median city count over a reference
    (the global median of the per-(dow,shift) medians). Captures the Monday
    reporting dip as an OFFSET, not a feature. Attached per row by (dow, shift).
    """
    p = panel.copy()
    p["dow"] = pd.to_datetime(p["date"]).dt.dayofweek
    city = (
        p.groupby(["date", "shift_id", "dow"], observed=True)["n_incidents"]
        .sum()
        .reset_index()
    )
    med = (
        city.groupby(["dow", "shift_id"], observed=True)["n_incidents"]
        .median()
        .reset_index()
        .rename(columns={"n_incidents": "_med"})
    )
    ref = med["_med"].median()
    ref = ref if ref and ref > 0 else 1.0
    med["exposure"] = (med["_med"] / ref).clip(lower=0.1)  # floor avoids /0 in offset
    p = p.merge(med[["dow", "shift_id", "exposure"]], on=["dow", "shift_id"], how="left")
    p["exposure"] = p["exposure"].fillna(1.0)
    return p.drop(columns=["dow"])


@_mem.cache
def _build_panel_cached(dedup_min: int, snap_noncorridor: bool, shifts: tuple,
                        offset: bool, anomaly_k: float) -> pd.DataFrame:
    """Cached core keyed ONLY by data-relevant knobs (so feature/model knobs
    don't invalidate the panel cache). Mirrors Cfg data fields.
    """
    from src.config import Cfg
    cfg = Cfg(dedup_min=dedup_min, snap_noncorridor=snap_noncorridor, shifts=shifts,
              offset=offset, anomaly_k=anomaly_k)

    df = _load_raw(cfg)
    df = _parse_ist(df)
    df = _timestamp_qa(df)
    df = _filter_coords(df)
    df = _dedup(df, cfg)

    names = _named_corridors(df)
    df_named = df[df["corridor"].isin(names)]
    centroids = _centroids(df_named, names)
    # static criticality: network betweenness + distance-to-nearest-bottleneck
    centroids = _corridor_criticality(centroids, k=4)
    C.check_cols(centroids, C.CORRIDORS_COLS, "corridors.csv")
    centroids.to_csv(PATHS["corridors"], index=False)

    df = _snap_noncorridor(df, names, centroids, cfg)
    panel = _build_complete_panel(df, names, cfg)
    panel = _reporting_exposure(panel, cfg)

    # final column order per contract (+ keep severity extras)
    panel = panel[[
        "corridor_id", "date", "shift_id", "n_incidents", "exposure",
        "n_road_closure", "n_priority_high", "breakdown_share", "dominant_cause",
        *C.TEXT_PANEL_COLS,
    ]].sort_values(["corridor_id", "date", "shift_id"]).reset_index(drop=True)

    panel.attrs["n_corridors"] = len(names)
    return panel


def build_panel(cfg) -> pd.DataFrame:
    """Public entry. Builds (or loads cached) the complete panel and persists it.

    Cached by the data-relevant cfg knobs only.
    """
    panel = _build_panel_cached(
        cfg.dedup_min, cfg.snap_noncorridor, tuple(cfg.shifts), cfg.offset, cfg.anomaly_k
    )
    C.check_cols(panel, C.PANEL_COLS, "panel.parquet")
    panel.to_parquet(PATHS["panel"], index=False)
    return panel


if __name__ == "__main__":
    from src.config import Cfg
    p = build_panel(Cfg())
    print("panel rows", len(p), "corridors", p["corridor_id"].nunique(),
          "dates", p["date"].nunique(), "shifts", p["shift_id"].nunique())
    print("total incidents", int(p["n_incidents"].sum()))
    print("nulls", int(p.isna().sum().sum()))
