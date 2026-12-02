"""LSEG Workspace access, only through the shared governor (client ``qmim-research``).

The desktop session is opened by the monitor hub's ``alt_sources.lseg()`` (which installs the governor), with
the governor client renamed to ``qmim-research``. Bulk pulls run at ``background`` priority, so interactive
monitors always win. A project-level daily cap (``LSEG_PROJECT_CAP``, same as the governor's ``qmim-research``
budget) is enforced from the governor ledger for the current quota day before every call, using the governor's
own cost model (search / get_data = 1, pricing history = 1 per RIC per window).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd

CLIENT = "qmim-research"
HUB = Path.home() / "Downloads" / "pamp-tech-explore" / "_monitor_hub"
GOV = Path.home() / "Library" / "Application Support" / "market_data" / "lseg_governor"
LSEG_PROJECT_CAP = int(os.environ.get("QMIM_LSEG_CAP", "300"))


class BudgetExceeded(RuntimeError):
    """The project-level LSEG request cap would be exceeded."""


def _import_path(p: Path) -> None:
    if str(p) not in sys.path:
        sys.path.append(str(p))


def governor():
    _import_path(GOV)
    import lseg_governor as lg
    return lg


def hub():
    """The monitor hub's shared source client (credential_status, DataQuery, Marquee, lseg)."""
    _import_path(HUB)
    import alt_sources
    return alt_sources


def used(client: str = CLIENT, today: bool = True) -> int:
    """Requests charged to ``client`` in the governor ledger: current quota day (default) or all ~30 days kept."""
    rows = governor().ledger(today=today, limit=1_000_000, client=client)
    return int(sum(r.get("cost") or 0 for r in rows))


def check_budget(cost: int, cap: int = LSEG_PROJECT_CAP) -> int:
    u = used()
    if u + cost > cap:
        raise BudgetExceeded(f"{CLIENT}: {u} used + {cost} > cap {cap}")
    return u


def session(priority: str = "background"):
    """lseg.data module with an open desktop session, governed as ``qmim-research``."""
    a = hub()
    a.GOV_CLIENT = CLIENT
    os.environ["LSEG_GOV_PRIORITY"] = priority
    return a.lseg()


def search(priority: str = "background", **kwargs) -> pd.DataFrame:
    check_budget(1)
    lg = governor()
    return lg.discovery_search(ld=session(priority), client=CLIENT, priority=priority, **kwargs)


def get_data(universe, fields, parameters: dict | None = None, priority: str = "background") -> pd.DataFrame:
    rics = [universe] if isinstance(universe, str) else list(universe)
    check_budget(max(1, -(-len(rics) * len(fields) // 5000)))
    lg = governor()
    kw = {"parameters": parameters} if parameters else {}
    return lg.get_data(rics, fields, ld=session(priority), client=CLIENT, priority=priority, **kw)


def get_history(universe, fields, start: str, end: str, interval: str = "daily", priority: str = "background",
                max_cost: int | None = None):
    """Governed, truncation-checked history. Returns ``(data, coverage)``.

    ``max_cost`` bounds the expected cost: instruments x ceil(rows / 2,700) windows for pricing fields.
    """
    rics = [universe] if isinstance(universe, str) else list(universe)
    years = max(1.0, (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25)
    windows = int(-(-years * 260 // 2700))
    hp = any(not str(f).upper().startswith("TR.") for f in fields)
    est = len(rics) * windows if hp else 1
    if max_cost is not None and est > max_cost:
        raise BudgetExceeded(f"estimated {est} requests > max_cost {max_cost}")
    check_budget(est)
    lg = governor()
    res = lg.get_history(rics, fields, interval, start, end, ld=session(priority), client=CLIENT, priority=priority)
    return res.data, res.coverage
