"""Research parameters from ``config.yaml`` (repo root, or the file named by ``QMIM_CONFIG``)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

from qmim import ROOT


def path() -> Path:
    return Path(os.environ.get("QMIM_CONFIG", ROOT / "config.yaml"))


@lru_cache(maxsize=1)
def load() -> dict:
    return yaml.safe_load(path().read_text())


def get(dotted: str):
    """``get("regression.rolling.window")`` -> 252."""
    v = load()
    for k in dotted.split("."):
        v = v[k]
    return v
