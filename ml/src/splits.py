"""Deterministic expanding-window walk-forward splits over dates.

`make_splits(dates, cfg)` returns a frozen list of (train_idx, test_idx) numpy
arrays. Splits are by *date block*: the timeline of unique dates is divided into
`cfg.horizon_blocks` contiguous test blocks at the tail; each fold trains on
everything strictly before its test block (expanding window) and tests on that
block. No leakage (train dates < test dates). Fully deterministic given the same
date vector + cfg.

Row indices in the returned arrays index into the ORIGINAL `dates` array order
(i.e. they align with X / y / meta rows).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _unique_sorted_dates(dates) -> np.ndarray:
    """Return sorted unique dates as datetime64[ns] (consistent dtype)."""
    s = pd.Series(pd.to_datetime(np.asarray(dates))).dt.normalize()
    return np.sort(s.unique().astype("datetime64[ns]"))


def make_splits(dates, cfg) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window walk-forward folds.

    Parameters
    ----------
    dates : array-like of per-row dates (length == n_rows). May repeat (panel has
            many corridors/shifts per date).
    cfg   : Cfg with `horizon_blocks` (number of tail test blocks).

    Returns
    -------
    list of (train_idx, test_idx) numpy int arrays. Folds with empty train OR
    test are skipped. At least one fold is always returned when feasible.
    """
    # Work in int64 nanoseconds so membership tests are dtype-safe.
    row_ns = pd.Series(pd.to_datetime(np.asarray(dates))).dt.normalize().astype("int64").to_numpy()
    uniq_ns = _unique_sorted_dates(dates).astype("int64")
    n_dates = len(uniq_ns)
    n_blocks = max(1, int(cfg.horizon_blocks))

    def _rows_in(lo: int, hi: int) -> np.ndarray:
        if hi <= lo:
            return np.array([], dtype=int)
        sel = uniq_ns[lo:hi]
        return np.where(np.isin(row_ns, sel))[0]

    if n_dates < n_blocks + 1:
        # Not enough dates for the requested blocks: single ~70% split.
        cut = max(1, int(n_dates * 0.7))
        tr = _rows_in(0, cut)
        te = _rows_in(cut, n_dates)
        return [(tr, te)] if len(tr) and len(te) else []

    # Reserve the first block purely for training; tail `n_blocks-... ` are tests.
    block_edges = np.linspace(0, n_dates, n_blocks + 1, dtype=int)
    folds = []
    for b in range(1, n_blocks + 1):
        lo = int(block_edges[b - 1])
        hi = int(block_edges[b])
        if lo == 0:
            # first block has no preceding training window -> skip as a test fold
            continue
        tr = _rows_in(0, lo)        # expanding training window
        te = _rows_in(lo, hi)       # this test block
        if len(tr) and len(te):
            folds.append((tr, te))

    if not folds:
        cut = max(1, int(n_dates * 0.7))
        tr = _rows_in(0, cut)
        te = _rows_in(cut, n_dates)
        if len(tr) and len(te):
            folds.append((tr, te))
    return folds
