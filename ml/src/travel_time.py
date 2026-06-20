"""Travel-time matrix between corridor centroids — dual backend.

``get_tt_matrix`` returns an NxN minutes matrix indexed by ``corridors.csv`` ROW
ORDER (the single source of truth for matrix index order across all agents).

backend='haversine' (default, zero deps, demo-safe): great-circle km / speed * 60.
backend='mappls'    : traffic-aware via ``src.mappls`` (behind cfg.USE_MAPPLS). On
                      ANY Mappls error we fall back to haversine and warn — never
                      block the build.

``coverage_matrix(tt, tau_min)`` -> 0/1 a_ij = 1 if tt_ij <= tau_min (a unit at j
can reach corridor i within the response radius).
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg

_EARTH_RADIUS_KM = 6371.0088
_cfg = Cfg()


def haversine_km(lat1, lon1, lat2, lon2) -> np.ndarray:
    """Vectorized great-circle distance (km). Inputs broadcast as numpy arrays."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2.0) ** 2
    return 2.0 * _EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def _haversine_matrix(corridors: pd.DataFrame, speed_kmph: float) -> np.ndarray:
    """NxN minutes matrix from corridor centroids via haversine / speed."""
    lat = corridors["lat"].to_numpy(dtype=float)
    lon = corridors["lon"].to_numpy(dtype=float)
    # pairwise via broadcasting: rows = origin j, cols = destination i (symmetric)
    km = haversine_km(lat[:, None], lon[:, None], lat[None, :], lon[None, :])
    tt = km / float(speed_kmph) * 60.0  # minutes
    np.fill_diagonal(tt, 0.0)
    return tt


def get_tt_matrix(
    corridors: pd.DataFrame,
    backend: str = "haversine",
    speed_kmph: float = _cfg.speed_kmph,
    token: str | None = None,
    cache: bool = True,
) -> np.ndarray:
    """Return NxN travel-time matrix in minutes, indexed by corridors row order.

    Parameters
    ----------
    corridors : DataFrame with ``lat``/``lon`` columns (corridors.csv order).
    backend   : 'haversine' (default) or 'mappls'.
    speed_kmph: assumed speed for the haversine backend.
    token     : optional pre-fetched Mappls token.
    cache     : if True, overwrite artifacts/tt_matrix.npy with the result.
    """
    n = len(corridors)

    if backend == "mappls":
        try:
            from src import mappls

            coords = list(zip(corridors["lat"].to_numpy(), corridors["lon"].to_numpy()))
            tt = mappls.distance_matrix(coords, token=token)
            if tt.shape != (n, n) or not np.isfinite(tt).all():
                raise mappls.MapplsError("mappls matrix invalid shape/values")
        except Exception as exc:  # noqa: BLE001 - any failure -> haversine
            warnings.warn(f"[travel_time] mappls failed ({exc}); using haversine.")
            tt = _haversine_matrix(corridors, speed_kmph)
    elif backend == "haversine":
        tt = _haversine_matrix(corridors, speed_kmph)
    else:
        raise ValueError(f"unknown backend {backend!r}; use 'haversine' or 'mappls'")

    tt = np.asarray(tt, dtype=float)
    np.fill_diagonal(tt, 0.0)

    if cache:
        np.save(PATHS["tt_matrix"], tt)
    return tt


def coverage_matrix(tt: np.ndarray, tau_min: float = _cfg.tau_min) -> np.ndarray:
    """0/1 coverage matrix: a_ij = 1 if a unit at j reaches corridor i within tau.

    Returned matrix is indexed [destination_i, origin_j]; tt is symmetric so the
    interpretation is direction-agnostic, but we keep [i, j] = tt[i, j] <= tau.
    """
    tt = np.asarray(tt, dtype=float)
    cov = (tt <= float(tau_min)).astype(np.int8)
    np.fill_diagonal(cov, 1)  # a unit always covers its own corridor
    return cov


def load_corridors() -> pd.DataFrame:
    """Convenience loader for corridors.csv in canonical row order."""
    return pd.read_csv(PATHS["corridors"]).sort_values("corridor_id").reset_index(drop=True)
