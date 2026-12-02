"""FRED (St. Louis Fed, public): short rates for the risk-free / cash leg. No API key (``fredgraph.csv`` endpoint).

Values are stored as published (percent per annum). ``daily_rate`` converts to a per-trading-day decimal.
"""

from __future__ import annotations

import io

import pandas as pd
import requests

SERIES = {
    "DTB3": "3-month T-bill, secondary market, discount basis (% p.a.)",
    "DGS3MO": "3-month Treasury constant maturity (% p.a.)",
    "SOFR": "Secured Overnight Financing Rate (% p.a.), from 2018-04-02",
    "EFFR": "Effective federal funds rate (% p.a.)",
    "ECBESTRVOLWGTTRMDMNRT": "Euro short-term rate (EUR STR, % p.a.), from 2019-10-01",
}
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"


def fetch(series_id: str, timeout: int = 60) -> pd.Series:
    r = requests.get(URL.format(series_id), timeout=timeout, headers={"User-Agent": "qmim-class-project"})
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    s.index.name = "date"
    return s.rename(series_id).dropna()


def fetch_cached(series_id: str, refresh: bool = False, timeout: int = 15) -> pd.Series:
    """Disk-cached ``fetch`` (data/raw_public/fred/); a failed refresh falls back to the cache."""
    from qmim import DATA
    f = DATA / "raw_public" / "fred" / f"{series_id}.parquet"
    if f.exists() and not refresh:
        return pd.read_parquet(f)[series_id]
    try:
        s = fetch(series_id, timeout=timeout)
    except requests.RequestException:
        if f.exists():
            return pd.read_parquet(f)[series_id]
        raise
    f.parent.mkdir(parents=True, exist_ok=True)
    s.to_frame().to_parquet(f)
    return s


def daily_rate(pct_pa: pd.Series, days: int = 360) -> pd.Series:
    """Simple per-calendar-day accrual (ACT/360) of a % p.a. money-market rate, as a decimal per day."""
    return pct_pa / 100.0 / days
