"""Feature engineering: FEATURE_GROUPS registry + build_features(panel, cfg).

Each group is a PURE function panel -> DataFrame(feature cols, same row order as
the input panel). `build_features` composes only `cfg.groups`, so flipping a
group is instant ablation (and cached by the group-list, so the panel is NOT
recomputed). LEAKAGE-SAFE: every temporal feature is computed per corridor with
`groupby(corridor_id).shift(1)` BEFORE any rolling window, so a row never sees
its own or future shifts.

Returns (X, y, exposure, meta):
  X        : DataFrame of feature columns (corridor/zone/police_station as
             pandas category for native LightGBM categorical handling)
  y        : Series int incident count
  exposure : Series float reporting exposure (used as log offset, NOT a feature)
  meta     : DataFrame[corridor_id, date, shift_id]
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd
from joblib import Memory
from sklearn.neighbors import BallTree

from src.config import PATHS, N_SHIFTS
from src import contracts as C

_mem = Memory(PATHS["cache"], verbose=0)

# ordering key used everywhere for leakage-safe shifting
_ORDER = ["corridor_id", "date", "shift_id"]


def _ordered(panel: pd.DataFrame) -> pd.DataFrame:
    return panel.sort_values(_ORDER).reset_index(drop=True)


def _time_index(panel: pd.DataFrame) -> pd.Series:
    """Global monotonic time index per (date, shift_id) for cyclical/lag math."""
    d = pd.to_datetime(panel["date"])
    return d


# --------------------------------------------------------------------------- #
# GROUP: cyclical
# --------------------------------------------------------------------------- #
def f_cyclical(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    d = pd.to_datetime(panel["date"])
    shift = panel["shift_id"].astype(float)
    dow = d.dt.dayofweek.astype(float)
    month = d.dt.month.astype(float)
    doy = d.dt.dayofyear.astype(float)
    out = pd.DataFrame(index=panel.index)
    out["sin_shift"] = np.sin(2 * np.pi * shift / N_SHIFTS)
    out["cos_shift"] = np.cos(2 * np.pi * shift / N_SHIFTS)
    out["sin_dow"] = np.sin(2 * np.pi * dow / 7)
    out["cos_dow"] = np.cos(2 * np.pi * dow / 7)
    out["sin_month"] = np.sin(2 * np.pi * month / 12)
    out["cos_month"] = np.cos(2 * np.pi * month / 12)
    out["sin_doy"] = np.sin(2 * np.pi * doy / 366)
    out["cos_doy"] = np.cos(2 * np.pi * doy / 366)
    return out


# --------------------------------------------------------------------------- #
# GROUP: calendar (holidays + endogenous anomaly day)
# --------------------------------------------------------------------------- #
def _india_ka_holidays(years):
    import holidays as _h
    return _h.India(subdiv="KA", years=years, categories=("public", "optional"))


def f_calendar(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    d = pd.to_datetime(panel["date"])
    years = sorted(d.dt.year.unique().tolist())
    hol = _india_ka_holidays(years)
    hol_dates = set(pd.to_datetime(list(hol.keys())).normalize())

    out = pd.DataFrame(index=panel.index)
    dn = d.dt.normalize()
    out["is_weekend"] = (d.dt.dayofweek >= 5).astype(int)
    out["is_holiday"] = dn.isin(hol_dates).astype(int)

    # days to next holiday (look forward up to 30d)
    sorted_hol = np.array(sorted(hol_dates))
    if len(sorted_hol):
        dvals = dn.to_numpy().astype("datetime64[D]")
        hvals = sorted_hol.astype("datetime64[D]")
        idx = np.searchsorted(hvals, dvals, side="left")
        idx = np.clip(idx, 0, len(hvals) - 1)
        days_to = (hvals[idx] - dvals) / np.timedelta64(1, "D")
        days_to = np.where(days_to < 0, 30, days_to)
        out["days_to_holiday"] = np.clip(days_to, 0, 30).astype(float)
    else:
        out["days_to_holiday"] = 30.0

    # is_long_weekend: holiday adjacent to weekend
    out["is_long_weekend"] = (
        (out["is_holiday"] == 1) & (d.dt.dayofweek.isin([0, 4, 5, 6]))
    ).astype(int)

    # endogenous anomaly_day: city total for the date > median(dow) + k*MAD(dow)
    # computed leakage-safely is unnecessary here (it's a same-day exogenous-style
    # flag derived from the panel target). To stay strictly causal we use the
    # PREVIOUS day's anomaly status as the feature.
    city = (
        panel.assign(_d=dn)
        .groupby("_d", observed=True)["n_incidents"].sum()
        .rename("city_count")
    )
    cdf = city.reset_index()
    cdf["dow"] = pd.to_datetime(cdf["_d"]).dt.dayofweek
    med = cdf.groupby("dow")["city_count"].transform("median")
    mad = cdf.groupby("dow")["city_count"].transform(
        lambda s: (s - s.median()).abs().median()
    )
    mad = mad.replace(0, np.nan).fillna(cdf["city_count"].std() or 1.0)
    cdf["anomaly_day"] = (cdf["city_count"] > med + cfg.anomaly_k * 1.4826 * mad).astype(int)
    # shift by one day -> only PAST anomaly visible
    cdf = cdf.sort_values("_d")
    cdf["anomaly_day_prev"] = cdf["anomaly_day"].shift(1).fillna(0).astype(int)
    amap = dict(zip(cdf["_d"], cdf["anomaly_day_prev"]))
    out["anomaly_day"] = dn.map(amap).fillna(0).astype(int)
    return out


# --------------------------------------------------------------------------- #
# GROUP: lags
# --------------------------------------------------------------------------- #
def f_lags(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    p = panel.copy()
    g = p.groupby("corridor_id", observed=True)["n_incidents"]
    out = pd.DataFrame(index=panel.index)
    out["lag_1"] = g.shift(1)                 # previous shift
    out["lag_3"] = g.shift(N_SHIFTS)          # previous day, same shift
    out["lag_21"] = g.shift(N_SHIFTS * 7)     # previous week, same shift
    return out.fillna(0.0)


# --------------------------------------------------------------------------- #
# GROUP: rolling (mean/std 3/9/21 + EWMA hl=9) — leakage-safe shift(1) first
# --------------------------------------------------------------------------- #
def f_rolling(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    p = panel.copy()
    g = p.groupby("corridor_id", observed=True)["n_incidents"]
    past = g.shift(1)  # strictly past
    out = pd.DataFrame(index=panel.index)
    grp = past.groupby(p["corridor_id"], observed=True)
    for w in (3, 9, 21):
        out[f"roll_mean_{w}"] = grp.transform(lambda s, w=w: s.rolling(w, min_periods=1).mean())
        out[f"roll_std_{w}"] = grp.transform(lambda s, w=w: s.rolling(w, min_periods=1).std())
    out[f"ewma_9"] = grp.transform(lambda s: s.ewm(halflife=9, min_periods=1).mean())

    # Leakage-safe expanding mean per (corridor, shift_id) = the stationary base
    # rate the historical-mean baseline exploits, computed causally (past only).
    past_cs = p.groupby(["corridor_id", "shift_id"], observed=True)["n_incidents"].shift(1)
    out["roll_cshift_mean"] = (
        past_cs.groupby([p["corridor_id"], p["shift_id"]], observed=True)
        .transform(lambda s: s.expanding(min_periods=1).mean())
    )
    return out.fillna(0.0)


# --------------------------------------------------------------------------- #
# GROUP: spatial (neighbor prev-shift counts via BallTree k=3 + zone + city mean)
# --------------------------------------------------------------------------- #
def _neighbor_ids(k: int = 3) -> dict[int, list[int]]:
    corr = pd.read_csv(PATHS["corridors"])
    rad = np.deg2rad(corr[["lat", "lon"]].to_numpy())
    tree = BallTree(rad, metric="haversine")
    kk = min(k + 1, len(corr))
    _, nn = tree.query(rad, k=kk)
    out = {}
    for i in range(len(corr)):
        neigh = [int(j) for j in nn[i] if int(j) != i][:k]
        out[int(corr["corridor_id"].iloc[i])] = neigh
    return out


def f_spatial(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    p = panel.copy()
    # previous-shift count per corridor, aligned per (date, shift) cell
    p["_prev"] = p.groupby("corridor_id", observed=True)["n_incidents"].shift(1).fillna(0.0)

    # pivot prev counts by (date, shift) x corridor for vectorized neighbor sums
    key = list(zip(p["date"], p["shift_id"]))
    p["_cell"] = pd.factorize(pd.Series(key, index=p.index))[0]
    wide = p.pivot_table(index="_cell", columns="corridor_id", values="_prev",
                         aggfunc="first", observed=True).fillna(0.0)

    neigh = _neighbor_ids(k=3)
    corr_ids = list(wide.columns)
    neigh_sum = pd.DataFrame(0.0, index=wide.index, columns=corr_ids)
    for cid in corr_ids:
        ns = [n for n in neigh.get(cid, []) if n in wide.columns]
        if ns:
            neigh_sum[cid] = wide[ns].sum(axis=1)
    # melt back to row order
    cell_to_neigh = neigh_sum.stack().rename("spatial_neighbor_prev")
    cell_to_neigh.index = cell_to_neigh.index.set_names(["_cell", "corridor_id"])
    nb = cell_to_neigh.reset_index()
    p = p.merge(nb, on=["_cell", "corridor_id"], how="left")

    # zone-mean prev (hierarchical pooling) + city-mean prev, per cell
    corr = pd.read_csv(PATHS["corridors"])[["corridor_id", "zone"]]
    p = p.merge(corr, on="corridor_id", how="left")
    p["spatial_zone_prev"] = p.groupby(["_cell", "zone"], observed=True)["_prev"].transform("mean")
    p["spatial_city_prev"] = p.groupby("_cell", observed=True)["_prev"].transform("mean")

    out = p[["spatial_neighbor_prev", "spatial_zone_prev", "spatial_city_prev"]].copy()
    out = out.fillna(0.0)
    out.index = panel.index
    return out


# --------------------------------------------------------------------------- #
# GROUP: severity (rolling closure-rate, priority-high share, breakdown_share,
#                  time_since_last) — all from PAST shifts only
# --------------------------------------------------------------------------- #
def f_severity(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    p = panel.copy()
    out = pd.DataFrame(index=panel.index)

    def _roll_past(col, w=9):
        s = p.groupby("corridor_id", observed=True)[col].shift(1)
        return s.groupby(p["corridor_id"], observed=True).transform(
            lambda x: x.rolling(w, min_periods=1).mean()
        ).fillna(0.0)

    out["sev_closure_rate"] = _roll_past("n_road_closure")
    out["sev_priority_high"] = _roll_past("n_priority_high")
    out["sev_breakdown_share"] = _roll_past("breakdown_share")

    # time since last incident (in shifts), per corridor, strictly past
    had = (p["n_incidents"] > 0).astype(int)
    p["_had_prev"] = p.groupby("corridor_id", observed=True).apply(
        lambda d: had.loc[d.index].shift(1), include_groups=False
    ).reset_index(level=0, drop=True).fillna(0)

    tsl = np.zeros(len(p), dtype=float)
    last_seen = {}
    counter = {}
    for pos, (cid, hp) in enumerate(zip(p["corridor_id"].to_numpy(), p["_had_prev"].to_numpy())):
        c = counter.get(cid, 0)
        if hp >= 1:
            c = 0
        else:
            c = c + 1
        tsl[pos] = c
        counter[cid] = c
    out["sev_time_since_last"] = tsl
    return out


# --------------------------------------------------------------------------- #
# GROUP: text (BILINGUAL free-text concept signal -> forecast model)
# --------------------------------------------------------------------------- #
def f_text(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    """Lagged, leakage-safe rolling means of the per-cell bilingual text-concept
    counts (closure/accident/breakdown/slow/water/work/vip/tree/event + the
    kannada-reported share). This is HOW the forecast model ingests the multilingual
    description signal: a corridor that has lately logged closures/accidents/
    breakdowns (in English OR Kannada) carries that recent-disruption context
    forward. Strictly past (shift(1) before rolling), so no leakage.
    """
    p = panel.copy()
    out = pd.DataFrame(index=panel.index)
    for col in C.TEXT_PANEL_COLS:
        if col not in p.columns:           # tolerate an old panel without text cols
            continue
        s = p.groupby("corridor_id", observed=True)[col].shift(1)
        out[f"{col}_roll9"] = (
            s.groupby(p["corridor_id"], observed=True)
            .transform(lambda x: x.rolling(9, min_periods=1).mean())
            .fillna(0.0)
        )
    return out


# --------------------------------------------------------------------------- #
# GROUP: static (per-corridor topology/geography — NUMERIC, leakage-safe)
# --------------------------------------------------------------------------- #
def f_static(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    """Static per-corridor NUMERIC features merged from corridors.csv:
      betweenness        : corridor's network betweenness centrality (criticality
                           as a hub in the k-NN corridor graph).
      dist_bottleneck_km : haversine km to the nearest known Bengaluru bottleneck.
    Both are constant per corridor (no temporal/target info) => leakage-safe.
    Tolerates an older corridors.csv lacking the columns (fills 0.0).
    """
    corr = pd.read_csv(PATHS["corridors"])
    cols = [c for c in ("betweenness", "dist_bottleneck_km") if c in corr.columns]
    keep = ["corridor_id"] + cols
    p = panel[["corridor_id"]].merge(corr[keep], on="corridor_id", how="left")
    out = pd.DataFrame(index=panel.index)
    for c in ("betweenness", "dist_bottleneck_km"):
        out[c] = (pd.to_numeric(p[c], errors="coerce").fillna(0.0).to_numpy()
                  if c in p.columns else 0.0)
    return out


# --------------------------------------------------------------------------- #
# GROUP: categorical (native LightGBM) — always appended
# --------------------------------------------------------------------------- #
def f_categorical(panel: pd.DataFrame, cfg) -> pd.DataFrame:
    corr = pd.read_csv(PATHS["corridors"])[["corridor_id", "zone", "police_station"]]
    p = panel[["corridor_id"]].merge(corr, on="corridor_id", how="left")
    out = pd.DataFrame(index=panel.index)
    out["corridor"] = p["corridor_id"].astype("category")
    out["zone"] = p["zone"].astype("category")
    out["police_station"] = p["police_station"].astype("category")
    return out


FEATURE_GROUPS: dict[str, Callable] = {
    "cyclical": f_cyclical,
    "calendar": f_calendar,
    "lags": f_lags,
    "rolling": f_rolling,
    "spatial": f_spatial,
    "severity": f_severity,
    "text": f_text,
    "static": f_static,
}

CATEGORICAL_COLS = ["corridor", "zone", "police_station"]


@_mem.cache
def _build_features_cached(panel: pd.DataFrame, groups: tuple, anomaly_k: float):
    from src.config import Cfg
    cfg = Cfg(groups=groups, anomaly_k=anomaly_k)
    panel = _ordered(panel)
    parts = [panel[_ORDER].copy()]
    for g in groups:
        fn = FEATURE_GROUPS[g]
        parts.append(fn(panel, cfg))
    # categorical native cols always on (leak-free)
    parts.append(f_categorical(panel, cfg))
    X = pd.concat(parts, axis=1)

    meta = X[_ORDER].copy()
    y = panel["n_incidents"].astype(int).copy()
    exposure = panel["exposure"].astype(float).copy()
    feat_cols = [c for c in X.columns if c not in _ORDER]
    X = X[feat_cols]
    # final NaN guard (cold-start)
    for c in X.columns:
        if str(X[c].dtype) == "category":
            continue
        X[c] = pd.to_numeric(X[c], errors="coerce").fillna(0.0)
    return X, y, exposure, meta


def build_features(panel: pd.DataFrame, cfg, persist: bool = True):
    """Public entry. Composes cfg.groups (+ native categoricals), cached by the
    group-list. Returns (X, y, exposure, meta).

    persist=True writes the CANONICAL features.parquet (full deployed feature set).
    Ablation / walk-forward callers (experiment.py, retrain.py) MUST pass
    persist=False so a reduced group-set never clobbers the canonical artifact that
    must stay consistent with the shipped model.pkl.
    """
    X, y, exposure, meta = _build_features_cached(panel, tuple(cfg.groups), cfg.anomaly_k)
    out = pd.concat([X.reset_index(drop=True),
                     y.rename("y").reset_index(drop=True),
                     exposure.rename("exposure").reset_index(drop=True),
                     meta.reset_index(drop=True)], axis=1)
    C.check_cols(out, C.FEATURES_META_COLS + C.FEATURES_TARGET_COLS, "features.parquet")
    if persist:
        out.to_parquet(PATHS["features"], index=False)
    return X, y, exposure, meta


if __name__ == "__main__":
    from src.config import Cfg
    from src.data_prep import build_panel
    cfg = Cfg()
    panel = build_panel(cfg)
    X, y, exposure, meta = build_features(panel, cfg)
    print("X shape", X.shape, "y", y.shape, "exposure", exposure.shape)
    print("nan in X", int(X.select_dtypes(exclude=["category"]).isna().sum().sum()))
    print("cols", list(X.columns))
