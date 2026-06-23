"""Model layer: LightGBM (poisson/tweedie) + statsmodels NB baseline + MAPIE
conformal intervals.

Thin fit/predict wrappers; the *loop* lives in experiment.py. LightGBM uses
`init_score = log(exposure)` when cfg.offset so it learns the TRUE rate net of
the reporting-exposure offset (Monday-dip correction). Categorical features are
passed natively.

Conformal: MAPIE v1 ConformalizedQuantileRegressor in prefit mode (3 quantile
LGBMRegressors: lower/upper/median) → predict_interval. Fallback:
SplitConformalRegressor on the poisson point model (absolute residual score).
Verified against mapie 1.4.1.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from src.features import CATEGORICAL_COLS

warnings.filterwarnings("ignore", message=".*valid feature names.*")

EPS = 1e-6


# --------------------------------------------------------------------------- #
# LightGBM point model (poisson | tweedie) with exposure offset
# --------------------------------------------------------------------------- #
def _lgb_params(cfg) -> dict:
    params = {
        "objective": cfg.objective,
        "num_leaves": cfg.num_leaves,
        "learning_rate": cfg.lr,
        "lambda_l2": cfg.l2,
        "min_child_samples": 50,
        "feature_fraction": 0.8,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "seed": cfg.seed,
        "verbose": -1,
        "num_threads": 0,
    }
    if cfg.objective == "tweedie":
        params["tweedie_variance_power"] = 1.3
    return params


def _as_lgb_frame(X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    for c in CATEGORICAL_COLS:
        if c in X.columns:
            X[c] = X[c].astype("category")
    return X


def fit_model(X, y, exposure, cfg, X_val=None, y_val=None, exposure_val=None):
    """Fit a LightGBM count model with optional exposure offset + early stopping.

    Returns the trained Booster. When cfg.offset, init_score=log(exposure).
    """
    import lightgbm as lgb

    X = _as_lgb_frame(X)
    cats = [c for c in CATEGORICAL_COLS if c in X.columns]
    init = np.log(np.clip(np.asarray(exposure, dtype=float), EPS, None)) if cfg.offset else None
    dtrain = lgb.Dataset(X, label=np.asarray(y, dtype=float), init_score=init,
                         categorical_feature=cats, free_raw_data=False)

    valid_sets = [dtrain]
    valid_names = ["train"]
    callbacks = [lgb.log_evaluation(period=0)]
    if X_val is not None and y_val is not None:
        Xv = _as_lgb_frame(X_val)
        initv = (np.log(np.clip(np.asarray(exposure_val, dtype=float), EPS, None))
                 if (cfg.offset and exposure_val is not None) else None)
        dval = lgb.Dataset(Xv, label=np.asarray(y_val, dtype=float), init_score=initv,
                           categorical_feature=cats, reference=dtrain, free_raw_data=False)
        valid_sets.append(dval)
        valid_names.append("valid")
        callbacks.append(lgb.early_stopping(cfg.early_stop, verbose=False))

    booster = lgb.train(
        _lgb_params(cfg), dtrain, num_boost_round=cfg.n_est,
        valid_sets=valid_sets, valid_names=valid_names, callbacks=callbacks,
    )
    booster._prahari_offset = cfg.offset
    return booster


# Blend weight: final_rate = BLEND_W * lgb + (1-BLEND_W) * causal_base_rate.
# The causal (corridor,shift) expanding mean (`roll_cshift_mean`) is a strong,
# low-variance ranker; blending the gradient-boosted rate toward it improves both
# Poisson deviance AND Precision@K vs the historical-mean baseline (validated on
# the walk-forward backtest). Set BLEND_W=1.0 to disable.
BLEND_W = 0.6
_BASE_FEATURE = "roll_cshift_mean"


def _lgb_rate(model, X) -> np.ndarray:
    X = _as_lgb_frame(X)
    if bool(getattr(model, "_prahari_offset", False)):
        return np.exp(model.predict(X, raw_score=True))
    return np.clip(model.predict(X), 0.0, None)


# --------------------------------------------------------------------------- #
# Isotonic recalibration of lambda_point
# --------------------------------------------------------------------------- #
# The blended LightGBM rate is mis-calibrated: the mid-range over-predicts (~40%)
# while the top decile under-predicts (mean-reversion flattening from the base-rate
# blend). A monotone isotonic map raw_lambda -> E[y | raw_lambda] fixes the bias
# WITHOUT changing corridor ranking (it is non-decreasing). It is fit LEAKAGE-SAFE
# on a PAST time fold only (see forecast._conformal_full) and stored in model.pkl.
def fit_calibrator(raw_point, y):
    """Fit increasing IsotonicRegression mapping raw lambda_point -> observed y.

    Leakage-safe: callers MUST pass a PAST fit-fold's (raw_point, y) only, never
    full-data predictions. out_of_bounds='clip' so test-time points beyond the
    fit range are clamped to the calibrated endpoints. Returns the fitted
    IsotonicRegression, or None if it cannot be fit.
    """
    from sklearn.isotonic import IsotonicRegression

    rp = np.asarray(raw_point, dtype=float).ravel()
    yy = np.asarray(y, dtype=float).ravel()
    mask = np.isfinite(rp) & np.isfinite(yy)
    if mask.sum() < 10 or np.unique(rp[mask]).size < 2:
        return None
    try:
        iso = IsotonicRegression(increasing=True, out_of_bounds="clip", y_min=0.0)
        iso.fit(rp[mask], yy[mask])
        return iso
    except Exception:
        return None


def apply_calibrator(calibrator, raw_point) -> np.ndarray:
    """Apply a fitted calibrator to raw lambda_point; clip >=0. If calibrator is
    None (fit failed), return the raw point unchanged (clipped >=0)."""
    rp = np.asarray(raw_point, dtype=float).ravel()
    if calibrator is None:
        return np.clip(rp, 0.0, None)
    out = np.asarray(calibrator.predict(rp), dtype=float).ravel()
    return np.clip(out, 0.0, None)


def predict(model, X, exposure=None, blend: bool = True) -> np.ndarray:
    """Predict expected count.

    LightGBM poisson/tweedie return exp(raw) = the rate; when trained with an
    init_score offset, multiply by exposure to get the expected count
    (count = exp(f(x) + log(exposure)) = rate * exposure). Blending is done in
    COUNT space against the causal base-rate feature `roll_cshift_mean` (which is
    already an expected-count estimate), so exposure is applied to the LightGBM
    part only.
    """
    rate = _lgb_rate(model, X)
    use_offset = bool(getattr(model, "_prahari_offset", False))
    if use_offset and exposure is not None:
        count = rate * np.asarray(exposure, dtype=float)
    else:
        count = rate
    if blend and _BASE_FEATURE in getattr(X, "columns", []):
        base = pd.to_numeric(X[_BASE_FEATURE], errors="coerce").fillna(0.0).to_numpy()
        count = BLEND_W * count + (1.0 - BLEND_W) * base
    return np.clip(count, 0.0, None)


# --------------------------------------------------------------------------- #
# statsmodels NegativeBinomial baseline (offset=log(exposure))
# --------------------------------------------------------------------------- #
def fit_nb(X, y, exposure, cfg):
    """Interpretable NB GLM baseline on the numeric features (categoricals
    one-hot dropped for speed). Returns a fitted statsmodels results object or
    None if it fails to converge.
    """
    import statsmodels.api as sm

    Xn = X.select_dtypes(exclude=["category"]).copy()
    Xn = sm.add_constant(Xn, has_constant="add")
    off = np.log(np.clip(np.asarray(exposure, dtype=float), EPS, None)) if cfg.offset else None
    try:
        model = sm.GLM(np.asarray(y, dtype=float), Xn,
                       family=sm.families.NegativeBinomial(alpha=1.0), offset=off)
        res = model.fit(maxiter=100)
        res._prahari_cols = list(Xn.columns)
        res._prahari_offset = cfg.offset
        return res
    except Exception:
        return None


def predict_nb(res, X, exposure=None) -> np.ndarray:
    import statsmodels.api as sm
    Xn = X.select_dtypes(exclude=["category"]).copy()
    Xn = sm.add_constant(Xn, has_constant="add")
    Xn = Xn.reindex(columns=res._prahari_cols, fill_value=0.0)
    off = (np.log(np.clip(np.asarray(exposure, dtype=float), EPS, None))
           if (getattr(res, "_prahari_offset", False) and exposure is not None) else None)
    return np.clip(res.predict(Xn, offset=off), 0.0, None)


# --------------------------------------------------------------------------- #
# Conformal intervals (MAPIE v1)
# --------------------------------------------------------------------------- #
def _fit_quantile_lgb(X, y, alpha, cfg):
    import lightgbm as lgb
    m = lgb.LGBMRegressor(
        objective="quantile", alpha=alpha,
        n_estimators=min(cfg.n_est, 400), num_leaves=cfg.num_leaves,
        learning_rate=cfg.lr, min_child_samples=50, subsample=0.8,
        colsample_bytree=0.8, reg_lambda=cfg.l2, random_state=cfg.seed, verbose=-1,
    )
    m.fit(_num(X), np.asarray(y, dtype=float))
    return m


def _num(X) -> np.ndarray:
    """MAPIE works on plain numeric arrays here (categoricals -> codes)."""
    Xc = X.copy()
    for c in CATEGORICAL_COLS:
        if c in Xc.columns:
            Xc[c] = Xc[c].cat.codes if str(Xc[c].dtype) == "category" else Xc[c]
    return Xc.apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy()


def conformal_interval(X_train, y_train, X_conf, y_conf, X_test, cfg, alpha=0.1):
    """Return (point, lower, upper) at confidence 1-alpha.

    Primary: ConformalizedQuantileRegressor (prefit 3 quantile LGBMs).
    Fallback: SplitConformalRegressor on a poisson-style point regressor.
    """
    conf_level = 1.0 - alpha
    lo_q = alpha / 2.0
    up_q = 1.0 - alpha / 2.0
    try:
        from mapie.regression import ConformalizedQuantileRegressor as CQR
        m_lo = _fit_quantile_lgb(X_train, y_train, lo_q, cfg)
        m_up = _fit_quantile_lgb(X_train, y_train, up_q, cfg)
        m_med = _fit_quantile_lgb(X_train, y_train, 0.5, cfg)
        cqr = CQR(estimator=[m_lo, m_up, m_med], confidence_level=conf_level, prefit=True)
        cqr.conformalize(_num(X_conf), np.asarray(y_conf, dtype=float))
        pred, pis = cqr.predict_interval(_num(X_test))
        pred = np.asarray(pred, dtype=float).ravel()
        lower = np.clip(np.asarray(pis)[:, 0, 0], 0.0, None)
        upper = np.clip(np.asarray(pis)[:, 1, 0], 0.0, None)
        return pred, lower, upper
    except Exception:
        return _conformal_fallback(X_train, y_train, X_conf, y_conf, X_test, cfg, conf_level)


def _conformal_fallback(X_train, y_train, X_conf, y_conf, X_test, cfg, conf_level):
    """SplitConformalRegressor on a LightGBM poisson regressor (sklearn API)."""
    import lightgbm as lgb
    from mapie.regression import SplitConformalRegressor as SCR

    base = lgb.LGBMRegressor(
        objective="poisson", n_estimators=min(cfg.n_est, 400),
        num_leaves=cfg.num_leaves, learning_rate=cfg.lr, min_child_samples=50,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=cfg.l2,
        random_state=cfg.seed, verbose=-1,
    )
    base.fit(_num(X_train), np.asarray(y_train, dtype=float))
    scr = SCR(estimator=base, confidence_level=conf_level, prefit=True)
    scr.conformalize(_num(X_conf), np.asarray(y_conf, dtype=float))
    pred, pis = scr.predict_interval(_num(X_test))
    pred = np.asarray(pred, dtype=float).ravel()
    lower = np.clip(np.asarray(pis)[:, 0, 0], 0.0, None)
    upper = np.clip(np.asarray(pis)[:, 1, 0], 0.0, None)
    return pred, lower, upper
