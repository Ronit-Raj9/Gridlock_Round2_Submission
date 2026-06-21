"""Praharī backend package.

sys.path bootstrap so ``import src.*`` (the ml/ core) works app-wide — same
pattern as ``backend/precompute.py``. Idempotent: safe to import many times.

Layout (paths derived from this file's location so the project can be moved):
    <ROOT>/backend/__init__.py   <- this file
    <ROOT>/ml                    <- source root for ``import src.*``
    <ROOT>                       <- project root for ``import backend.*``
"""
from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))   # .../backend
_ROOT = os.path.dirname(_HERE)                         # .../Round_2
_ML = os.path.join(_ROOT, "ml")

for _p in (_ML, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

__all__ = ["_ROOT", "_ML"]
