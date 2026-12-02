"""Yahoo Finance via ``yfinance`` (public, unofficial): daily prices, volume, dividends, splits, metadata, screener.

Conventions (yfinance 1.7, ``auto_adjust=False``):
- ``close`` is split-adjusted, not dividend-adjusted; ``adj_close`` is split- and dividend-adjusted (Yahoo rebases it
  whenever a new dividend or split arrives, so it is always re-downloaded in full, never merged incrementally).
- ``volume`` is split-adjusted, so ``close * volume`` is dollar volume on any date.
- Yahoo encodes some spin-offs as fractional "splits" (e.g. ABT 2013-01-02, factor 2.084 for AbbVie), which keeps
  ``adj_close`` returns correct but means a "split" is not always a change in share count (see ``is_true_split``).
- Tickers that no longer trade (acquired / delisted) return no data: the source is survivorship-biased.
Terms: Yahoo data are for personal / research use; do not redistribute raw files (``data/`` is git-ignored).
"""

from __future__ import annotations

import time
import warnings
from fractions import Fraction

import pandas as pd

warnings.filterwarnings("ignore", category=FutureWarning)

FIELDS = {"Close": "close", "Adj Close": "adj_close", "Volume": "volume"}


def _yf():
    import yfinance as yf  # imported lazily so the rest of the package works without it
    return yf


def download(tickers: list[str], start: str = "2000-01-01", end: str | None = None, batch: int = 40,
             pause: float = 1.0) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, list[str]]:
    """Daily history in batches. Returns (wide frames by field, long events [date, ticker, dividend, split], failed)."""
    yf = _yf()
    wide: dict[str, list[pd.DataFrame]] = {v: [] for v in FIELDS.values()}
    events, failed = [], []
    for i in range(0, len(tickers), batch):
        chunk = tickers[i:i + batch]
        df = yf.download(chunk, start=start, end=end, auto_adjust=False, actions=True, group_by="column",
                         progress=False, threads=True)
        if df is None or df.empty:
            failed += chunk
            continue
        for src, dst in FIELDS.items():
            if src in df.columns.get_level_values(0):
                wide[dst].append(df[src].reindex(columns=chunk))
        for col, name in (("Dividends", "dividend"), ("Stock Splits", "split")):
            if col in df.columns.get_level_values(0):
                ev = df[col].stack().rename(name)
                ev = ev[ev != 0]
                if len(ev):
                    events.append(ev.rename_axis(["date", "ticker"]).reset_index())
        got = df["Adj Close"].notna().any() if "Adj Close" in df.columns.get_level_values(0) else pd.Series(dtype=bool)
        failed += [t for t in chunk if not bool(got.get(t, False))]
        time.sleep(pause)
    out = {}
    for k, parts in wide.items():
        w = pd.concat(parts, axis=1) if parts else pd.DataFrame()
        w = w.loc[:, ~w.columns.duplicated()].dropna(axis=1, how="all")
        w.index = pd.DatetimeIndex(w.index).tz_localize(None).normalize()
        w.index.name, w.columns.name = "date", None
        out[k] = w.sort_index()
    ev = pd.concat(events, ignore_index=True) if events else pd.DataFrame(columns=["date", "ticker"])
    if len(ev):
        ev["date"] = pd.DatetimeIndex(ev["date"]).tz_localize(None).normalize()
        ev = ev.groupby(["date", "ticker"], as_index=False).first()
    return out, ev, sorted(set(failed))


def info(tickers: list[str], pause: float = 0.25) -> pd.DataFrame:
    """Per-ticker metadata (sector, industry, exchange, type, country, currency, shares, market cap)."""
    yf = _yf()
    keys = ["longName", "sector", "industry", "industryKey", "exchange", "quoteType", "country", "currency",
            "sharesOutstanding", "marketCap"]
    rows = []
    for t in tickers:
        row = {"ticker": t}
        try:
            i = yf.Ticker(t).info or {}
            row.update({k: i.get(k) for k in keys})
        except Exception as exc:  # noqa: BLE001
            row["error"] = f"{type(exc).__name__}: {str(exc)[:80]}"
        rows.append(row)
        time.sleep(pause)
    return pd.DataFrame(rows)


def screen_us_healthcare(min_mcap: float = 1e9) -> pd.DataFrame:
    """Current US-listed equities Yahoo classifies as sector Healthcare with market cap above ``min_mcap``."""
    yf = _yf()
    from yfinance import EquityQuery as Q
    q = Q("and", [Q("eq", ["sector", "Healthcare"]), Q("eq", ["region", "us"]),
                  Q("gt", ["intradaymarketcap", float(min_mcap)])])
    out, off = [], 0
    while True:
        r = yf.screen(q, size=250, offset=off, sortField="intradaymarketcap", sortAsc=False)
        qs = r.get("quotes", [])
        out += qs
        off += len(qs)
        if len(qs) < 250 or off >= 5000:
            break
    keep = ["symbol", "longName", "fullExchangeName", "exchange", "quoteType", "marketCap", "sharesOutstanding",
            "currency", "firstTradeDateMilliseconds"]
    df = pd.DataFrame([{k: x.get(k) for k in keep} for x in out]).rename(columns={"symbol": "ticker"})
    if "firstTradeDateMilliseconds" in df:
        df["first_trade"] = pd.to_datetime(df.pop("firstTradeDateMilliseconds"), unit="ms").dt.normalize()
    return df


def is_true_split(factor: float, max_den: int = 10, tol: float = 0.005) -> bool:
    """True if a Yahoo split factor is a simple ratio (2:1, 3:2, 1:10 ...); False for spin-off style factors (2.0842)."""
    if not factor or factor <= 0:
        return False
    fr = Fraction(factor).limit_denominator(max_den)
    return fr.numerator <= 100 and abs(float(fr) - factor) / factor < tol
