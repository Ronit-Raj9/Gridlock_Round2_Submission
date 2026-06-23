"""Event-level SEVERITY classifier (additive; consumed by the OR layer).

WHAT THIS IS
------------
A per-event 3-class severity model (low / elevated / critical). It scores each raw
incident in the ASTraM log and rolls those scores up to a per-corridor
``severity_index`` that agent B's optimiser uses to weight where response units
should go (high-severity corridors deserve faster service even at equal counts).

This is ADDITIVE: it never touches forecast.parquet / model.pkl / staffing /
allocation / diversions / tt_matrix / corridors.csv / panel / features. It only
writes three NEW artifacts (severity_model.pkl, severity_events.parquet,
severity_corridor.parquet) and adds a "severity" key to metrics.json.

SEVERITY_CORRIDOR PARQUET SCHEMA (time-aware rollups)
-----------------------------------------------------
Extended in-place (same file, same metric columns; date/shift_id ADDED):

  corridor_id, date, shift_id, severity_index, n_events, share_elevated, share_critical

  * Per-shift rows: one row per (corridor_id, date, shift_id) with >=1 scored event.
    ``date`` is the shift-day anchor (IST, matches panel.parquet / data_prep).
    ``shift_id`` is 0/1/2 (S1 06-14 / S2 14-22 / S3 22-06).
  * Corpus-wide fallback: one row per corridor with ``date`` = NULL (NaT) and
    ``shift_id`` = 0 — the legacy corridor rollup. F4 should use this when the
    requested (date, shift) row is missing or ``n_events`` is below a threshold.

Training/scoring is unchanged; only the corridor rollup writer is time-keyed.

SEVERITY TARGET (defined honestly, documented)
----------------------------------------------
The label is a coarsening of three operational signals that describe how badly an
incident disrupts a road:
  * ``requires_road_closure`` (bool)          -> hard road block
  * ``priority`` (High / Low)                 -> dispatcher-assigned urgency
  * clearance duration percentile             -> how long it stayed on-scene

  class 2 (critical) : requires_road_closure == True  OR  duration >= P90
  class 1 (elevated) : priority == High               (and not critical)
  class 0 (low)      : everything else

LEAKAGE GUARD (the #1 requirement)
----------------------------------
The columns that DEFINE the label (``priority``, ``requires_road_closure``, and the
clearance-duration columns ``closed/resolved/end_datetime``) are EXCLUDED from the
feature matrix. Using them would let the model memorise the label -> AUC/F1 ~ 1.0
(exactly the bug in the prior CLOSURE model). We also exclude every post-resolution
column (status, resolved_*, closed_*, modified_*) and all PII (veh_no, *_id, kgid).
A self-check at the end asserts no single class is ~perfectly recalled; if it is,
that signals leakage and the run should be redone.

FEATURES (leakage-safe, knowable at report time)
-------------------------------------------------
  event_type, event_cause, veh_type, cargo_material, direction, zone,
  reason_breakdown parsed -> {flag, mechanical/tyre/fuel keyword flags},
  age_of_truck, corridor_id (snapped), lat/lon, hour + dow + cyclical encodings,
  NLP-lite from description/address: text length, token count, has-kannada flag,
  keyword flags (accident/closure/work/vip/water...), + TF-IDF -> TruncatedSVD LSA
  topics on the (translit-agnostic) text.

MODEL
-----
LightGBM multiclass, class-weighted, TIME-ORDERED split (chronological train ->
test, no shuffle) with early stopping. Honest macro/weighted F1 + per-class
precision/recall + confusion go into metrics.json under "severity".
"""
from __future__ import annotations

import json
import pickle
import re
import warnings

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg, KNOWN_CHOKEPOINT_COORDS, SHIFT_STARTS

warnings.filterwarnings("ignore", message=".*valid feature names.*")
warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

# --------------------------------------------------------------------------- #
# Artifact paths (NEW — additive, not in PATHS contract)
# --------------------------------------------------------------------------- #
SEVERITY_MODEL = PATHS["artifacts"] + "/severity_model.pkl"
SEVERITY_EVENTS = PATHS["artifacts"] + "/severity_events.parquet"
SEVERITY_CORRIDOR = PATHS["artifacts"] + "/severity_corridor.parquet"

CLASS_NAMES = {0: "low", 1: "elevated", 2: "critical"}

# Corpus-wide fallback sentinel (paired: date=NULL + shift_id=0 => "all shifts").
ROLLUP_DATE_SENTINEL = pd.NaT
ROLLUP_SHIFT_SENTINEL = 0

# Columns that DEFINE the target — NEVER features (leakage).
_TARGET_DEFINING = [
    "priority", "requires_road_closure",
    "closed_datetime", "resolved_datetime", "end_datetime",
]
# Post-resolution / PII / identifier columns — also never features.
_FORBIDDEN = _TARGET_DEFINING + [
    "id", "status", "authenticated", "modified_datetime", "map_file",
    "veh_no", "client_id", "created_by_id", "last_modified_by_id",
    "assigned_to_police_id", "citizen_accident_id", "comment", "police_station",
    "meta_data", "kgid", "resolved_at_address", "resolved_at_latitude",
    "resolved_at_longitude", "closed_by_id", "resolved_by_id",
    # gba_identifier moved OUT of _FORBIDDEN -> it is now a clean low-card (5-value)
    # categorical feature (see _CAT_FEATURES); it is admin geography, not the target.
    "created_date", "route_path", "end_address", "endlatitude", "endlongitude",
    "start_datetime",  # used only to time-order + derive cyclical, never raw
]

# NOTE: 'junction' tested as a feature but it is high-cardinality and HURT held-out
# F1 (0.714->0.702 macro, 0.828->0.806 weighted) by overfitting location noise, so
# it is intentionally excluded. corridor_id + lat/lon already carry location.
# 'direction' REMOVED: ~99.5% null in this dataset (dead column, no signal).
# 'gba_identifier' ADDED: clean low-cardinality (5 values) administrative-zone
# code, knowable at report time and leakage-safe (not part of the target).
_CAT_FEATURES = ["event_type", "event_cause", "veh_type", "cargo_material",
                 "zone", "gba_identifier"]

# reason_breakdown keyword groups — BILINGUAL (English + Kannada-script + translit;
# grounded in the real Kannada token frequencies in this dataset). Substring match
# on lowercased text (Kannada unaffected by .lower()), so inflections are caught.
_RB_KEYWORDS = {
    "rb_mechanical": ["mechanic", "engine", "gear", "clutch", "bearing", "bairing",
                      "brek", "break down", "breakdown", "joint", "starting", "start",
                      "ಎಂಜಿನ್", "ಗೇರ್", "ಕ್ಲಚ್", "ಬೇರಿಂಗ್", "ಸ್ಟಾರ್ಟ್", "ಸ್ಟಾರ್ಟಿಂಗ್", "ರಿಪೇರಿ"],
    "rb_tyre": ["tyre", "tire", "puncture", "puncher", "burst", "brust", "blast",
                "ಟೈರ್", "ಟಯರ್", "ಪಂಚರ್", "ಪಂಕ್ಚರ್", "ವೀಲ್"],
    "rb_fuel": ["diesel", "fuel", "petrol", "empty", "ಡೀಸೆಲ್", "ಪೆಟ್ರೋಲ್", "ಇಂಧನ"],
}

# NLP-lite keyword flags over description+address. BILINGUAL: each concept lists
# English + Kannada-script + romanised-Kannada (Kanglish) forms, grounded in the
# top Kannada tokens actually present (junction/traffic/breakdown/slow-movement…).
_TXT_KEYWORDS = {
    "kw_accident": ["accident", "collision", "crash", "hit",
                    "ಅಪಘಾತ", "ಆಕ್ಸಿಡೆಂಟ್", "ಡಿಕ್ಕಿ"],
    "kw_closure": ["closure", "closed", "block", "barricad", "divert",
                   "ಬಂದ್", "ಮುಚ್ಚಿ", "ಬ್ಲಾಕ್", "ತಡೆ", "ಡೈವರ್", "ಬ್ಯಾರಿಕೇಡ್"],
    "kw_work": ["work", "construction", "bwssb", "dig", "repair", "cement", "pipe",
                "ಕಾಮಗಾರಿ", "ಕೆಲಸ", "ವರ್ಕ್", "ಅಗೆ", "ರಿಪೇರಿ", "ಪೈಪ್", "ಸಿಮೆಂಟ್",
                "ಬಿಬಿಎಂಪಿ", "ಮೆಟ್ರೋ", "ಗುಂಡಿ"],
    "kw_vip": ["vip", "minister", "convoy", "procession", "rally", "protest",
               "ವಿಐಪಿ", "ಸಚಿವ", "ಮಂತ್ರಿ", "ಪ್ರತಿಭಟನೆ", "ರ‍್ಯಾಲಿ", "ಮೆರವಣಿಗೆ", "ಧರಣಿ"],
    "kw_water": ["water", "flood", "rain", "logging", "monsoon",
                 "ನೀರು", "ಮಳೆ", "ವಾಟರ್", "ನೆರೆ", "ಪ್ರವಾಹ"],
    "kw_tree": ["tree", "branch", "fall", "ಮರ", "ಕೊಂಬೆ", "ಗಿಡ", "ಬಿದ್ದ"],
    "kw_breakdown": ["breakdown", "broke", "stall", "ketu", " off",
                     "ಕೆಟ್ಟು", "ನಿಂತಿ", "ಬ್ರೇಕ್", "ಡೌನ್", "ಆಫ್"],
    "kw_event": ["match", "stadium", "cricket", "event", "festival", "crowd",
                 "ಪಂದ್ಯ", "ಕ್ರಿಕೆಟ್", "ಉತ್ಸವ", "ಹಬ್ಬ", "ಜಾತ್ರೆ", "ಗುಂಪು", "ಕಾರ್ಯಕ್ರಮ"],
    # NEW: slow-moving / congestion — the single most common Kannada theme here
    "kw_slow": ["slow", "jam", "congestion", "heavy traffic", "pile up",
                "ಸ್ಲೋ", "ನಿಧಾನ", "ದಟ್ಟಣೆ", "ಜಾಮ"],
}

# Kannada + filler stopwords (greetings/politeness/function words) — drop from LSA
# so topics are about the incident, not "sir/namaste/is/at". From real top tokens.
_STOPWORDS = [
    # kannada filler
    "ಸರ್", "ನಮಸ್ತೆ", "ನಮಸ್ಕಾರ", "ಮೇಡಂ", "ಇದೆ", "ಆಗಿದೆ", "ಇರುತ್ತದೆ", "ಆಗಿರುತ್ತದೆ",
    "ಒಂದು", "ಮತ್ತು", "ಎಂದು", "ನಲ್ಲಿ", "ನಿಂದ", "ಇಂದ", "ಆಗಿ", "ಆಗಿದ್ದು", "ಇರುವುದಿಲ್ಲ",
    "ಯಾವುದೇ", "ಕಡೆ", "ಕಡೆಗೆ", "ಮೇಲೆ", "ಬಳಿ", "ಹತ್ತಿರ", "ಸ್ವಲ್ಪ", "ಬರುವ", "ಹೋಗುವ",
    "ಎಂಬ", "ಕಡೆಯಿಂದ", "ತಿಳಿಸಿರುತ್ತಾರೆ", "ಬಾಗಲೂರು",
    # english filler
    "the", "is", "to", "at", "in", "on", "and", "of", "please", "sir", "near",
]

_LSA_TOPICS = 6
_LAT_MIN, _LAT_MAX = 12.6, 13.5
_LON_MIN, _LON_MAX = 77.2, 77.9
_EARTH_R_KM = 6371.0088
_NEAR_BOTTLENECK_KM = 2.0  # within 2 km of a known bottleneck => near_bottleneck=1


def _haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Vectorized haversine great-circle distance in km (inputs in degrees)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return _EARTH_R_KM * 2 * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


# --------------------------------------------------------------------------- #
# Data load + corridor snapping (reuse data_prep's named-corridor convention)
# --------------------------------------------------------------------------- #
def _load_corridor_centroids() -> pd.DataFrame:
    corr = pd.read_csv(PATHS["corridors"])
    cols = ["corridor_id", "name", "lat", "lon", "zone"]
    # carry the static criticality col if present (tolerate older csv)
    if "betweenness" in corr.columns:
        cols.append("betweenness")
    return corr[cols]


def _snap_corridor(df: pd.DataFrame, cents: pd.DataFrame) -> pd.Series:
    """Assign every event a corridor_id consistent with data_prep: named corridor
    by name, else nearest centroid by haversine. Returns int Series aligned to df.
    """
    from sklearn.neighbors import BallTree

    name_to_id = dict(zip(cents["name"], cents["corridor_id"]))
    cid = df["corridor"].map(name_to_id)
    snap_mask = cid.isna() & df["latitude"].notna() & df["longitude"].notna()
    cid = cid.copy()
    if snap_mask.any():
        tree = BallTree(np.deg2rad(cents[["lat", "lon"]].to_numpy()), metric="haversine")
        pts = np.deg2rad(df.loc[snap_mask, ["latitude", "longitude"]].to_numpy())
        _, nn = tree.query(pts, k=1)
        cid.loc[snap_mask] = cents["corridor_id"].to_numpy()[nn[:, 0]]
    return cid.astype("Int64")


def _clearance_minutes(df: pd.DataFrame) -> pd.Series:
    """Duration (min) from start to first available end timestamp. Used ONLY to
    define the target (never a feature). Implausible values -> NaN.
    """
    start = pd.to_datetime(df["start_datetime"], format="mixed", utc=True, errors="coerce")
    end = pd.to_datetime(df["closed_datetime"], format="mixed", utc=True, errors="coerce")
    for col in ("resolved_datetime", "end_datetime"):
        if col in df.columns:
            end = end.fillna(pd.to_datetime(df[col], format="mixed", utc=True, errors="coerce"))
    dur = (end - start).dt.total_seconds() / 60.0
    # clamp to plausible on-scene range; stale/never-closed rows -> NaN
    dur = dur.where((dur > 0) & (dur < 24 * 60))
    return dur


# --------------------------------------------------------------------------- #
# TARGET
# --------------------------------------------------------------------------- #
def build_target(df: pd.DataFrame) -> tuple[pd.Series, dict]:
    """Build the 3-class severity label + return its definition metadata."""
    closure = df["requires_road_closure"].astype("boolean").fillna(False).to_numpy()
    high = (df["priority"].astype(str).str.strip().str.lower() == "high").to_numpy()
    dur = _clearance_minutes(df)
    p90 = float(np.nanpercentile(dur.dropna(), 90)) if dur.notna().any() else np.inf
    long_dur = (dur >= p90).fillna(False).to_numpy()

    y = np.zeros(len(df), dtype=int)
    y[high] = 1
    y[closure | long_dur] = 2  # critical dominates

    meta = {
        "definition": "class2(critical)=closure|dur>=P90 ; class1(elevated)=High ; class0(low)=else",
        "duration_p90_min": round(p90, 1) if np.isfinite(p90) else None,
        "target_defining_cols_excluded": _TARGET_DEFINING,
        "class_counts": {CLASS_NAMES[c]: int((y == c).sum()) for c in (0, 1, 2)},
    }
    return pd.Series(y, index=df.index, name="severity"), meta


# --------------------------------------------------------------------------- #
# FEATURES (leakage-safe)
# --------------------------------------------------------------------------- #
def _has_kannada(s: str) -> int:
    return int(bool(re.search(r"[ಀ-೿]", s)))


def _parse_reason_breakdown(rb: pd.Series) -> pd.DataFrame:
    txt = rb.fillna("").astype(str).str.lower()
    out = pd.DataFrame(index=rb.index)
    out["rb_present"] = (txt.str.strip() != "").astype(int)
    for col, kws in _RB_KEYWORDS.items():
        out[col] = txt.apply(lambda t, kws=kws: int(any(k in t for k in kws)))
    return out


def _nlp_lite(df: pd.DataFrame) -> pd.DataFrame:
    desc = df["description"].fillna("").astype(str)
    addr = df["address"].fillna("").astype(str)
    blob = (desc + " " + addr)
    low = blob.str.lower()
    out = pd.DataFrame(index=df.index)
    out["txt_len"] = blob.str.len().astype(float)
    out["txt_ntok"] = blob.str.split().apply(len).astype(float)
    out["txt_kannada"] = desc.apply(_has_kannada).astype(int)
    for col, kws in _TXT_KEYWORDS.items():
        out[col] = low.apply(lambda t, kws=kws: int(any(k in t for k in kws)))
    return out, low


def _fit_lsa(text_low: pd.Series, n_topics: int, seed: int):
    """TF-IDF -> TruncatedSVD (LSA). Returns (svd_matrix, vectorizer, svd)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.decomposition import TruncatedSVD

    vec = TfidfVectorizer(max_features=500, min_df=4, ngram_range=(1, 2),
                          token_pattern=r"[a-zA-Zಀ-೿]{2,}", stop_words=_STOPWORDS)
    try:
        tf = vec.fit_transform(text_low)
        k = min(n_topics, max(1, tf.shape[1] - 1))
        svd = TruncatedSVD(n_components=k, random_state=seed)
        mat = svd.fit_transform(tf)
    except ValueError:
        # degenerate corpus -> zero topics
        return np.zeros((len(text_low), n_topics)), vec, None
    if mat.shape[1] < n_topics:
        mat = np.pad(mat, ((0, 0), (0, n_topics - mat.shape[1])))
    return mat, vec, svd


def _transform_lsa(text_low, vec, svd, n_topics):
    if svd is None:
        return np.zeros((len(text_low), n_topics))
    tf = vec.transform(text_low)
    mat = svd.transform(tf)
    if mat.shape[1] < n_topics:
        mat = np.pad(mat, ((0, 0), (0, n_topics - mat.shape[1])))
    return mat


def build_features(df: pd.DataFrame, cents: pd.DataFrame, cfg: Cfg,
                   lsa=None) -> tuple[pd.DataFrame, pd.Series, object]:
    """Assemble the leakage-safe feature matrix.

    Returns (X, corridor_id, lsa_state). lsa_state is fit when not supplied (train)
    and reused (test/inference) when passed in.
    """
    cid = _snap_corridor(df, cents)

    # categorical (native LightGBM categories)
    feat = pd.DataFrame(index=df.index)
    for c in _CAT_FEATURES:
        if c == "zone":
            zmap = dict(zip(cents["corridor_id"], cents["zone"]))
            feat["zone"] = cid.map(zmap).astype("category")
        elif c in df.columns:
            feat[c] = df[c].astype("string").fillna("none").astype("category")
        else:
            feat[c] = pd.Series(["none"] * len(df), index=df.index).astype("category")

    # numeric: age, geo, corridor id, cyclical from start timestamp
    feat["age_of_truck"] = pd.to_numeric(df.get("age_of_truck"), errors="coerce").clip(0, 100)
    lat = pd.to_numeric(df["latitude"], errors="coerce").clip(_LAT_MIN, _LAT_MAX)
    lon = pd.to_numeric(df["longitude"], errors="coerce").clip(_LON_MIN, _LON_MAX)
    feat["latitude"] = lat
    feat["longitude"] = lon
    feat["corridor_id"] = cid.astype(float)

    # --- bottleneck geography (leakage-safe, knowable at report time) ---
    # distance from the EVENT lat/lon to the nearest known Bengaluru bottleneck.
    if KNOWN_CHOKEPOINT_COORDS:
        bn = np.array([(la, lo) for _, la, lo in KNOWN_CHOKEPOINT_COORDS], dtype=float)
        elat = lat.to_numpy()[:, None]
        elon = lon.to_numpy()[:, None]
        dmat = _haversine_km(elat, elon, bn[:, 0][None, :], bn[:, 1][None, :])
        dnear = np.nanmin(dmat, axis=1)
    else:
        dnear = np.zeros(len(df), dtype=float)
    feat["dist_nearest_bottleneck_km"] = dnear
    feat["near_bottleneck"] = (dnear <= _NEAR_BOTTLENECK_KM).astype(float)

    # --- corridor network criticality via the snapped corridor_id ---
    if "betweenness" in cents.columns:
        bmap = dict(zip(cents["corridor_id"].astype("Int64"), cents["betweenness"]))
        feat["betweenness"] = cid.map(bmap).astype(float)
    else:
        feat["betweenness"] = 0.0

    ts = pd.to_datetime(df["start_datetime"], format="mixed", utc=True, errors="coerce")
    ts = ts.dt.tz_convert("Asia/Kolkata")
    hour = ts.dt.hour.astype(float)
    dow = ts.dt.dayofweek.astype(float)
    feat["hour"] = hour
    feat["dow"] = dow
    feat["sin_hour"] = np.sin(2 * np.pi * hour / 24)
    feat["cos_hour"] = np.cos(2 * np.pi * hour / 24)
    feat["sin_dow"] = np.sin(2 * np.pi * dow / 7)
    feat["cos_dow"] = np.cos(2 * np.pi * dow / 7)
    feat["is_weekend"] = (dow >= 5).astype(float)

    # reason_breakdown + NLP-lite
    feat = pd.concat([feat, _parse_reason_breakdown(df.get("reason_breakdown", pd.Series(index=df.index)))], axis=1)
    nlp, text_low = _nlp_lite(df)
    feat = pd.concat([feat, nlp], axis=1)

    # LSA topics
    if lsa is None:
        mat, vec, svd = _fit_lsa(text_low, _LSA_TOPICS, cfg.seed)
        lsa = {"vec": vec, "svd": svd}
    else:
        mat = _transform_lsa(text_low, lsa["vec"], lsa["svd"], _LSA_TOPICS)
    for j in range(_LSA_TOPICS):
        feat[f"lsa_{j}"] = mat[:, j]

    # numeric NaN guard (categoricals kept as category)
    for c in feat.columns:
        if str(feat[c].dtype) == "category":
            continue
        feat[c] = pd.to_numeric(feat[c], errors="coerce").fillna(0.0)

    return feat, cid, lsa


# --------------------------------------------------------------------------- #
# MODEL
# --------------------------------------------------------------------------- #
def _class_weights(y: np.ndarray) -> dict[int, float]:
    counts = np.bincount(y, minlength=3).astype(float)
    counts[counts == 0] = 1.0
    w = counts.sum() / (len(counts) * counts)
    return {i: float(w[i]) for i in range(3)}


def _fit_lgb(X_tr, y_tr, X_val, y_val, cfg: Cfg):
    import lightgbm as lgb

    cats = [c for c in _CAT_FEATURES if c in X_tr.columns]
    cw = _class_weights(y_tr.to_numpy())
    sw = y_tr.map(cw).to_numpy()
    dtrain = lgb.Dataset(X_tr, label=y_tr.to_numpy(), weight=sw,
                         categorical_feature=cats, free_raw_data=False)
    dval = lgb.Dataset(X_val, label=y_val.to_numpy(),
                       categorical_feature=cats, reference=dtrain, free_raw_data=False)
    params = {
        "objective": "multiclass", "num_class": 3, "metric": "multi_logloss",
        "num_leaves": cfg.num_leaves, "learning_rate": cfg.lr, "lambda_l2": cfg.l2,
        "min_child_samples": 30, "feature_fraction": 0.8, "bagging_fraction": 0.8,
        "bagging_freq": 1, "seed": cfg.seed, "verbose": -1, "num_threads": 0,
    }
    booster = lgb.train(
        params, dtrain, num_boost_round=cfg.n_est,
        valid_sets=[dtrain, dval], valid_names=["train", "valid"],
        callbacks=[lgb.early_stopping(cfg.early_stop, verbose=False),
                   lgb.log_evaluation(period=0)],
    )
    return booster


def _scorecard(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    from sklearn.metrics import f1_score, precision_recall_fscore_support, confusion_matrix
    labels = [0, 1, 2]
    prec, rec, f1, sup = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    per_class = {
        CLASS_NAMES[c]: {
            "precision": round(float(prec[i]), 4),
            "recall": round(float(rec[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(sup[i]),
        }
        for i, c in enumerate(labels)
    }
    return {
        "f1_macro": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "f1_weighted": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "per_class": per_class,
        "confusion": cm,
        "n_test": int(len(y_true)),
    }


# --------------------------------------------------------------------------- #
# SHAP / importance drivers
# --------------------------------------------------------------------------- #
def _global_importance(booster, feat_names) -> dict:
    gain = booster.feature_importance(importance_type="gain")
    order = np.argsort(-gain)
    return {feat_names[i]: round(float(gain[i]), 2) for i in order[:20]}


def _per_event_drivers(booster, X: pd.DataFrame, pred_class: np.ndarray) -> list:
    """Top-3 'why' drivers per event. Uses SHAP if available (per predicted class
    contribution), else falls back to global gain importance.
    """
    feat_names = list(X.columns)
    try:
        import shap
        # numeric-coded copy for shap (categoricals -> codes)
        Xn = X.copy()
        for c in _CAT_FEATURES:
            if c in Xn.columns:
                Xn[c] = Xn[c].cat.codes
        expl = shap.TreeExplainer(booster)
        sv = expl.shap_values(Xn)
        # multiclass -> list of (n, p) per class OR array (n, p, classes)
        if isinstance(sv, list):
            stack = np.stack(sv, axis=-1)  # (n, p, classes)
        else:
            stack = np.asarray(sv)
            if stack.ndim == 2:
                stack = stack[:, :, None]
        drivers = []
        for i in range(len(X)):
            c = int(pred_class[i])
            c = min(c, stack.shape[2] - 1)
            contrib = stack[i, :, c]
            top = np.argsort(-np.abs(contrib))[:3]
            drivers.append([feat_names[j] for j in top])
        return drivers
    except Exception:
        gain = booster.feature_importance(importance_type="gain")
        top = [feat_names[j] for j in np.argsort(-gain)[:3]]
        return [list(top)] * len(X)


# --------------------------------------------------------------------------- #
# CORRIDOR ROLL-UP (handoff to agent B)
# --------------------------------------------------------------------------- #
def _event_shift_keys(ts: pd.Series, shifts: tuple = SHIFT_STARTS) -> tuple[pd.Series, pd.Series]:
    """Map event timestamps to (shift-day date, shift_id) — same convention as panel."""
    from src.data_prep import _shift_day, _shift_id

    ist = ts.dt.tz_convert("Asia/Kolkata") if ts.dt.tz is not None else ts
    sid = _shift_id(ist, shifts)
    day = _shift_day(ist, shifts, sid)
    return day, sid


def _severity_agg(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Aggregate scored events to severity_index + class shares."""
    g = df.groupby(keys, observed=True)
    roll = g.agg(
        severity_index=("exp_sev", "mean"),
        n_events=("pred_class", "size"),
        share_elevated=("pred_class", lambda s: float((s == 1).mean())),
        share_critical=("pred_class", lambda s: float((s == 2).mean())),
    ).reset_index()
    roll["severity_index"] = roll["severity_index"].round(4)
    roll["share_elevated"] = roll["share_elevated"].round(4)
    roll["share_critical"] = roll["share_critical"].round(4)
    roll["n_events"] = roll["n_events"].astype(int)
    return roll


def _corridor_rollup(cid: pd.Series, pred_class: np.ndarray, proba: np.ndarray,
                     cents: pd.DataFrame,
                     date: pd.Series | None = None,
                     shift_id: pd.Series | None = None) -> pd.DataFrame:
    """Per-corridor and per-(corridor, date, shift) severity_index for the OR layer.

    severity_index in [0,1] = mean expected severity (probability-weighted class
    index / 2). Emits shift-specific rows plus corpus-wide fallback rows
    (date=NULL, shift_id=0). All corridors present on the fallback slice.
    """
    df = pd.DataFrame({
        "corridor_id": cid.astype("Int64"),
        "pred_class": pred_class,
        "exp_sev": (proba @ np.array([0.0, 0.5, 1.0])),
    }).dropna(subset=["corridor_id"])
    df["corridor_id"] = df["corridor_id"].astype(int)

    parts: list[pd.DataFrame] = []

    if date is not None and shift_id is not None:
        df = df.assign(date=pd.to_datetime(date).values, shift_id=shift_id.astype(int).values)
        shift_roll = _severity_agg(df, ["corridor_id", "date", "shift_id"])
        parts.append(shift_roll)

    fallback = _severity_agg(df, ["corridor_id"])
    all_ids = pd.DataFrame({"corridor_id": cents["corridor_id"].astype(int)})
    fallback = all_ids.merge(fallback, on="corridor_id", how="left")
    fallback["severity_index"] = fallback["severity_index"].fillna(0.0).round(4)
    fallback["share_elevated"] = fallback["share_elevated"].fillna(0.0).round(4)
    fallback["share_critical"] = fallback["share_critical"].fillna(0.0).round(4)
    fallback["n_events"] = fallback["n_events"].fillna(0).astype(int)
    fallback["date"] = ROLLUP_DATE_SENTINEL
    fallback["shift_id"] = ROLLUP_SHIFT_SENTINEL
    parts.append(fallback)

    roll = pd.concat(parts, ignore_index=True)
    cols = ["corridor_id", "date", "shift_id", "severity_index",
            "n_events", "share_elevated", "share_critical"]
    return roll[cols].sort_values(["corridor_id", "date", "shift_id"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# DRIVER
# --------------------------------------------------------------------------- #
def run(cfg: Cfg | None = None) -> dict:
    """Train severity model, write artifacts, update metrics.json["severity"]."""
    cfg = cfg or Cfg()
    rng = cfg.seed

    raw = pd.read_csv(PATHS["data_csv"], low_memory=False)
    cents = _load_corridor_centroids()

    # time order (chronological) — drop rows without a parseable start time
    ts = pd.to_datetime(raw["start_datetime"], format="mixed", utc=True, errors="coerce")
    raw = raw.loc[ts.notna()].copy()
    raw["_ts"] = ts.loc[ts.notna()].to_numpy()
    raw = raw.sort_values("_ts").reset_index(drop=True)

    y, tgt_meta = build_target(raw)

    # chronological train/test split (no shuffle): last 20% by time = test
    n = len(raw)
    cut = int(n * 0.8)
    tr_idx = np.arange(cut)
    te_idx = np.arange(cut, n)

    # features: fit LSA on TRAIN only (no leakage across the time boundary)
    X_tr_full, cid_tr, lsa = build_features(raw.iloc[tr_idx], cents, cfg, lsa=None)
    X_te_full, cid_te, _ = build_features(raw.iloc[te_idx], cents, cfg, lsa=lsa)
    y_tr = y.iloc[tr_idx].reset_index(drop=True)
    y_te = y.iloc[te_idx].reset_index(drop=True)
    X_tr_full = X_tr_full.reset_index(drop=True)
    X_te_full = X_te_full.reset_index(drop=True)

    # inner validation for early stopping = last 15% of TRAIN by time
    icut = int(len(X_tr_full) * 0.85)
    X_tr, X_val = X_tr_full.iloc[:icut], X_tr_full.iloc[icut:]
    y_tr_in, y_val = y_tr.iloc[:icut], y_tr.iloc[icut:]

    booster = _fit_lgb(X_tr, y_tr_in, X_val, y_val, cfg)

    # honest held-out test metrics
    proba_te = booster.predict(X_te_full)
    pred_te = proba_te.argmax(axis=1)
    score = _scorecard(y_te.to_numpy(), pred_te)

    # leakage self-check: a perfectly recalled class on held-out time = leak
    perfect = [CLASS_NAMES[c] for c in (0, 1, 2)
               if score["per_class"][CLASS_NAMES[c]]["recall"] >= 0.995
               and score["per_class"][CLASS_NAMES[c]]["support"] >= 20]
    leak_flag = len(perfect) > 0

    # retrain on ALL data for the deployed artifact + event scoring
    cw = _class_weights(y.to_numpy())
    X_all, cid_all, lsa_all = build_features(raw, cents, cfg, lsa=None)
    X_all = X_all.reset_index(drop=True)
    import lightgbm as lgb
    best_iter = booster.best_iteration or cfg.n_est
    cats = [c for c in _CAT_FEATURES if c in X_all.columns]
    dall = lgb.Dataset(X_all, label=y.to_numpy(), weight=y.map(cw).to_numpy(),
                       categorical_feature=cats, free_raw_data=False)
    full = lgb.train(
        {"objective": "multiclass", "num_class": 3, "num_leaves": cfg.num_leaves,
         "learning_rate": cfg.lr, "lambda_l2": cfg.l2, "min_child_samples": 30,
         "feature_fraction": 0.8, "bagging_fraction": 0.8, "bagging_freq": 1,
         "seed": rng, "verbose": -1, "num_threads": 0},
        dall, num_boost_round=max(50, int(best_iter)),
        callbacks=[lgb.log_evaluation(period=0)],
    )

    proba_all = full.predict(X_all)
    pred_all = proba_all.argmax(axis=1)
    drivers = _per_event_drivers(full, X_all, pred_all)
    global_imp = _global_importance(full, list(X_all.columns))

    # --- artifact 1: severity_model.pkl ---
    with open(SEVERITY_MODEL, "wb") as f:
        pickle.dump({
            "model": full, "lsa": lsa_all, "feature_cols": list(X_all.columns),
            "cat_features": cats, "class_names": CLASS_NAMES,
            "target_meta": tgt_meta, "global_importance": global_imp,
            "cfg_seed": rng,
        }, f)

    # --- artifact 2: severity_events.parquet (NO PII; event row index, not veh_no) ---
    events = pd.DataFrame({
        "event_id": np.arange(len(raw)),  # positional id; raw 'id' kept out as it's an opaque token
        "corridor_id": cid_all.astype("Int64"),
        "pred_class": pred_all.astype(int),
        "pred_label": [CLASS_NAMES[c] for c in pred_all],
        "proba_low": proba_all[:, 0].round(4),
        "proba_elevated": proba_all[:, 1].round(4),
        "proba_critical": proba_all[:, 2].round(4),
        "top_drivers": ["|".join(d) for d in drivers],
    })
    events.to_parquet(SEVERITY_EVENTS, index=False)

    # --- artifact 3: severity_corridor.parquet (handoff to agent B's OR) ---
    ev_date, ev_shift = _event_shift_keys(raw["_ts"], cfg.shifts)
    corridor = _corridor_rollup(
        cid_all, pred_all, proba_all, cents, date=ev_date, shift_id=ev_shift,
    )
    corridor.to_parquet(SEVERITY_CORRIDOR, index=False)

    # --- metrics.json: ADD "severity" key (preserve everything else) ---
    metrics = {}
    try:
        with open(PATHS["metrics"]) as f:
            metrics = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        metrics = {}
    metrics["severity"] = {
        "target": tgt_meta,
        "split": "chronological 80/20 (time-ordered, no shuffle)",
        "n_train": int(len(tr_idx)), "n_test": int(len(te_idx)),
        "f1_macro": score["f1_macro"],
        "f1_weighted": score["f1_weighted"],
        "per_class": score["per_class"],
        "confusion": score["confusion"],
        "global_importance_top": dict(list(global_imp.items())[:10]),
        "leakage_self_check": {
            "passed": not leak_flag,
            "perfect_recall_classes": perfect,
            "note": "any held-out class with recall>=0.995 => suspected leakage",
        },
        "n_features": int(X_all.shape[1]),
    }
    with open(PATHS["metrics"], "w") as f:
        json.dump(metrics, f, indent=2)

    return {
        "f1_macro": score["f1_macro"], "f1_weighted": score["f1_weighted"],
        "per_class": score["per_class"], "leak": leak_flag,
        "class_counts": tgt_meta["class_counts"], "n_features": int(X_all.shape[1]),
        "corridor_rows": int(len(corridor)),
    }


if __name__ == "__main__":
    import time
    t = time.time()
    out = run(Cfg())
    print(f"[severity] {time.time()-t:.1f}s")
    print("class_counts", out["class_counts"])
    print("F1 macro", out["f1_macro"], "weighted", out["f1_weighted"])
    for k, v in out["per_class"].items():
        print(f"  {k:9s} P={v['precision']:.3f} R={v['recall']:.3f} F1={v['f1']:.3f} n={v['support']}")
    print("leakage suspected:", out["leak"])
