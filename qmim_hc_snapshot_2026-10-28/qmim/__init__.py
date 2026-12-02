"""QMIM health care factor-residual pairs overlay: data adapters, store and point-in-time universe."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ["QMIM_DATA"]).resolve() if os.environ.get("QMIM_DATA") else ROOT / "data"
