"""Data quality checks on the daily panels: coverage, missing data, stale prices, outliers, adjustment sanity.

Nothing is changed in the data; every finding is a flag with enough context to review it by hand.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from qmim import config


def coverage(ret: pd.DataFrame, cal: pd.DatetimeIndex) -> pd.DataFrame:
    """Per id: first/last return, share of trading days missing inside its own life, longest gap."""
    rows = []
    for c in ret.columns:
        s = ret[c]
        v = s.dropna()
        if v.empty:
            rows.append({"id": c, "n_obs": 0})
            continue
        life = cal[(cal >= v.index.min()) & (cal <= v.index.max())]
        miss = s.reindex(life).isna()
        runs = miss.astype(int).groupby((~miss).cumsum()).sum()
        rows.append({"id": c, "first": v.index.min().date(), "last": v.index.max().date(), "n_obs": int(len(v)),
                     "pct_missing_in_life": round(100 * float(miss.mean()), 2), "longest_gap_days": int(runs.max())})
    return pd.DataFrame(rows)


def stale(price: pd.DataFrame, min_run: int = config.get("qa.stale_min_run")) -> pd.DataFrame:
    """Runs of >= min_run identical consecutive prices (possible stale quotes / suspended trading)."""
    rows = []
    for c in price.columns:
        p = price[c].dropna()
        if len(p) < min_run:
            continue
        same = p.diff().eq(0)
        grp = (~same).cumsum()
        run = same.groupby(grp).sum()
        for g, n in run[run >= min_run - 1].items():
            idx = p.index[grp == g]
            rows.append({"id": c, "start": idx.min().date(), "end": idx.max().date(), "days": int(n) + 1})
    return pd.DataFrame(rows)


def outliers(ret: pd.DataFrame, abs_thresh: float = config.get("qa.outlier_abs"), z_thresh: float = config.get("qa.outlier_z")) -> pd.DataFrame:
    """Daily returns beyond +-abs_thresh or z_thresh x trailing 63-day vol (biotech readouts are often genuine)."""
    vol = ret.rolling(config.get("qa.outlier_vol_window"), min_periods=40).std().shift(1)
    z = ret / vol
    mask = (ret.abs() > abs_thresh) | (z.abs() > z_thresh)
    s = ret.where(mask).stack()
    out = s.rename("ret").reset_index()
    out.columns = ["date", "id", "ret"]
    out["z"] = [z.at[d, i] for d, i in zip(out["date"], out["id"])]
    return out.sort_values("ret")


def split_sanity(close: pd.DataFrame, events: pd.DataFrame, tol: float = config.get("qa.split_tol")) -> pd.DataFrame:
    """For each Yahoo split, the split-adjusted close should NOT jump by ~the split ratio on the ex-date."""
    rows = []
    sp = events.dropna(subset=["split"]) if "split" in events else pd.DataFrame()
    for _, e in sp.iterrows():
        t, d, k = e["ticker"], e["date"], float(e["split"])
        if t not in close or d not in close.index:
            continue
        s = close[t].dropna()
        pos = s.index.searchsorted(d)
        if pos == 0 or pos >= len(s):
            continue
        jump = s.iloc[pos] / s.iloc[pos - 1]
        unadjusted = abs(np.log(jump) + np.log(k)) < tol and abs(np.log(k)) > tol
        rows.append({"ticker": t, "date": d.date(), "factor": k, "adj_close_jump": round(float(jump), 4),
                     "looks_unadjusted": bool(unadjusted)})
    return pd.DataFrame(rows)


def dividend_sanity(adj: pd.DataFrame, close: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Total-minus-price return on ex-dates should be close to dividend / previous close."""
    rows = []
    dv = events.dropna(subset=["dividend"]) if "dividend" in events else pd.DataFrame()
    tr = adj.pct_change(fill_method=None)
    pr = close.pct_change(fill_method=None)
    prev = close.shift(1)
    for _, e in dv.iterrows():
        t, d = e["ticker"], e["date"]
        if t not in adj or d not in adj.index or pd.isna(prev.at[d, t]):
            continue
        implied = tr.at[d, t] - pr.at[d, t]
        expected = float(e["dividend"]) / prev.at[d, t]
        rows.append({"ticker": t, "date": d, "implied": implied, "expected": expected})
    df = pd.DataFrame(rows)
    if len(df):
        df["abs_err_bp"] = (df["implied"] - df["expected"]).abs() * 1e4
    return df


def cross_source(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Per common id: correlation and mean absolute difference of daily returns between two sources."""
    rows = []
    for c in a.columns.intersection(b.columns):
        x = pd.concat([a[c], b[c]], axis=1).dropna()
        if len(x) < 60:
            continue
        d = (x.iloc[:, 0] - x.iloc[:, 1]).abs()
        rows.append({"id": c, "n": int(len(x)), "corr": round(float(x.corr().iloc[0, 1]), 5),
                     "mad_bp": round(float(d.mean() * 1e4), 2), "p99_bp": round(float(d.quantile(0.99) * 1e4), 1)})
    return pd.DataFrame(rows)
