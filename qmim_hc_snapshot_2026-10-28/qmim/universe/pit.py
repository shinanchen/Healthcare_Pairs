"""Point-in-time universe: which names are eligible on each rebalance date, using only data known by then.

Inputs are long frames keyed by (date, id). Membership and classification use the latest record dated on or
before the rebalance date (``merge_asof`` backward), and the size / price screens use trailing values whose
dates are strictly on or before the rebalance date. Nothing dated after the rebalance date can enter.
"""

from __future__ import annotations

import pandas as pd

from qmim import config

MIN_MCAP_USD = float(config.get("universe.screens.core.min_mcap"))
MIN_PRICE = float(config.get("universe.screens.core.min_price"))


def asof(panel: pd.DataFrame, dates: pd.DatetimeIndex, by: str = "id", max_age_days: int | None = None) -> pd.DataFrame:
    """Latest row per ``by`` dated on or before each date in ``dates`` (long frame with a ``date`` column)."""
    panel = panel.sort_values("date")
    out = []
    for d in pd.DatetimeIndex(dates).sort_values():
        past = panel[panel["date"] <= d]
        if max_age_days is not None:
            past = past[past["date"] >= d - pd.Timedelta(days=max_age_days)]
        last = past.groupby(by, sort=True).tail(1).assign(asof_date=d)
        out.append(last)
    return pd.concat(out, ignore_index=True) if out else panel.iloc[0:0].assign(asof_date=pd.NaT)


def eligible(members: pd.DataFrame, market: pd.DataFrame, dates: pd.DatetimeIndex,
             min_mcap: float = MIN_MCAP_USD, min_price: float = MIN_PRICE, stale_days: int = 10,
             min_adv: float | None = None) -> pd.DataFrame:
    """Eligible (asof_date, id, industry) rows.

    members: date, id, industry, in_index (bool) -- index membership / GICS records as of their effective date.
    market:  date, id, mcap_usd, price[, adv_usd] -- daily market data (adv_usd: trailing median dollar volume).
    A name is eligible on d if its latest membership record on or before d has in_index True, and its latest
    market row (no older than ``stale_days``) passes the size, price and (if ``min_adv``) liquidity screens.
    """
    mem = asof(members, dates)
    mem = mem[mem["in_index"].astype(bool)]
    mkt = asof(market, dates, max_age_days=stale_days)
    cols = ["asof_date", "id", "mcap_usd", "price"] + (["adv_usd"] if min_adv is not None else [])
    both = mem.merge(mkt[cols], on=["asof_date", "id"], how="inner")
    ok = (both["mcap_usd"] >= min_mcap) & (both["price"] >= min_price)
    if min_adv is not None:
        ok &= both["adv_usd"] >= min_adv
    return both.loc[ok, ["asof_date", "id", "industry"] + cols[2:]].sort_values(["asof_date", "id"]) \
        .reset_index(drop=True)
