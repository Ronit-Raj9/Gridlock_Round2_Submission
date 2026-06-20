"""Shared metric functions for the forecast layer.

`metric_fn` is THE single source of truth imported by experiment / forecast /
evaluate / dashboard so there is zero metric drift. Pure + importable: no I/O,
no global state, deterministic.

Metrics
-------
poisson_dev      : mean Poisson deviance (PRIMARY) — sklearn, eps-clipped >0 preds
mae, rmse        : standard point-error metrics
precision_at_k   : per-test-shift, fraction of top-k predicted corridors that had >=1 incident
pai              : Prediction Accuracy Index = (hits/N) / (area_frac) for top-k corridors
pei              : Prediction Efficiency Index = PAI / PAI* (PAI of the oracle ranking)
picp             : Prediction Interval Coverage Probability (needs lower/upper)
"""
from __future__ import annotations

import numpy as np
from sklearn.metrics import mean_poisson_deviance

EPS = 1e-6


def _arr(x) -> np.ndarray:
    return np.asarray(x, dtype=float).ravel()


def poisson_deviance(y_true, y_pred) -> float:
    """Mean Poisson deviance with predictions clipped strictly positive."""
    yt = _arr(y_true)
    yp = np.clip(_arr(y_pred), EPS, None)
    return float(mean_poisson_deviance(yt, yp))


def mae(y_true, y_pred) -> float:
    return float(np.mean(np.abs(_arr(y_true) - _arr(y_pred))))


def rmse(y_true, y_pred) -> float:
    d = _arr(y_true) - _arr(y_pred)
    return float(np.sqrt(np.mean(d * d)))


def _group_indices(meta):
    """Yield arrays of row-indices, one per (date, shift_id) test block.

    `meta` is expected to be a DataFrame with columns date, shift_id (the rows
    aligned to y_true/y_pred). If meta is None or lacks those cols, treat the
    whole vector as one block.
    """
    if meta is None or not hasattr(meta, "columns"):
        yield np.arange(_len_hint(meta))
        return
    cols = set(meta.columns)
    if not {"date", "shift_id"}.issubset(cols):
        yield np.arange(len(meta))
        return
    key = meta["date"].astype(str) + "|" + meta["shift_id"].astype(str)
    pos = np.arange(len(meta))
    for _, idx in _groupby_positions(key.to_numpy(), pos):
        yield idx


def _len_hint(meta):
    try:
        return len(meta)
    except TypeError:
        return 0


def _groupby_positions(keys: np.ndarray, pos: np.ndarray):
    order = np.argsort(keys, kind="stable")
    keys_s = keys[order]
    pos_s = pos[order]
    uniq, starts = np.unique(keys_s, return_index=True)
    starts = list(starts) + [len(keys_s)]
    for i, u in enumerate(uniq):
        yield u, pos_s[starts[i]:starts[i + 1]]


def precision_at_k(y_true, y_pred, meta=None, k: int = 5) -> float:
    """Mean over test blocks of (#top-k predicted corridors with >=1 incident)/k.

    Ranks corridors within each (date, shift) by predicted rate; checks how many
    of the top-k actually had an incident. This is the operational hit-rate.
    """
    yt = _arr(y_true)
    yp = _arr(y_pred)
    precisions = []
    for idx in _group_indices(meta):
        if len(idx) == 0:
            continue
        kk = min(k, len(idx))
        order = np.argsort(-yp[idx], kind="stable")[:kk]
        hits = (yt[idx][order] >= 1).sum()
        precisions.append(hits / kk)
    return float(np.mean(precisions)) if precisions else 0.0


def pai(y_true, y_pred, meta=None, k: int = 5) -> float:
    """Prediction Accuracy Index for top-k corridors.

    PAI = (n / N) / (a / A) where n = incidents captured by top-k predicted
    corridors, N = total incidents, a = k corridors, A = all corridors (per
    block). Averaged across blocks. >1 means better than chance.
    """
    yt = _arr(y_true)
    yp = _arr(y_pred)
    vals = []
    for idx in _group_indices(meta):
        if len(idx) == 0:
            continue
        total = yt[idx].sum()
        A = len(idx)
        kk = min(k, A)
        if total <= 0 or A == 0:
            continue
        order = np.argsort(-yp[idx], kind="stable")[:kk]
        n = yt[idx][order].sum()
        vals.append((n / total) / (kk / A))
    return float(np.mean(vals)) if vals else 0.0


def pei(y_true, y_pred, meta=None, k: int = 5) -> float:
    """Prediction Efficiency Index = PAI(model) / PAI(oracle).

    Oracle ranks corridors by the TRUE counts, giving the maximum achievable
    PAI. PEI in [0,1]; 1 = model ranking as good as the oracle.
    """
    model_pai = pai(y_true, y_pred, meta, k)
    star_pai = pai(y_true, y_true, meta, k)
    if star_pai <= 0:
        return 0.0
    return float(model_pai / star_pai)


def picp(y_true, lower, upper) -> float:
    """Prediction Interval Coverage Probability: frac of y in [lower, upper]."""
    yt = _arr(y_true)
    lo = _arr(lower)
    up = _arr(upper)
    return float(np.mean((yt >= lo) & (yt <= up)))


def metric_fn(y_true, y_pred, meta=None, k: int = 5, lower=None, upper=None) -> dict:
    """Compute the full shared scorecard.

    Parameters
    ----------
    y_true, y_pred : array-like counts / predicted rates.
    meta : DataFrame with date, shift_id (for per-block top-k metrics). Optional.
    k : top-k for precision/PAI/PEI.
    lower, upper : optional interval bounds → enables PICP.

    Returns a dict with keys: poisson_dev, mae, rmse, precision_at_k, pai, pei,
    picp (picp = NaN when bounds not supplied).
    """
    out = {
        "poisson_dev": poisson_deviance(y_true, y_pred),
        "mae": mae(y_true, y_pred),
        "rmse": rmse(y_true, y_pred),
        "precision_at_k": precision_at_k(y_true, y_pred, meta, k),
        "pai": pai(y_true, y_pred, meta, k),
        "pei": pei(y_true, y_pred, meta, k),
    }
    out["picp"] = picp(y_true, lower, upper) if (lower is not None and upper is not None) else float("nan")
    return out
