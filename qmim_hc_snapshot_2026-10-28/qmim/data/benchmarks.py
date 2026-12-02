"""Benchmark series: MSCI World Health Care (GS Marquee TREOD from 2013, LSEG before / as fallback), S&P 500 Health
Care TR (LSEG; price index from GS), investable trackers and
sector ETFs (Yahoo), Ken French industry portfolios, and our own cap-weighted US HC universe; plus cross-validation.

All outputs are daily total returns (decimal). LSEG index levels are licensed (raw under data/raw_licensed/lseg/);
derived returns are written to data/processed/ (local only) and summary statistics to outputs/.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from qmim import DATA
from qmim import config
from qmim.data import lseg_hc as L

PUB = DATA / "raw_public" / "yahoo"
LSEG_NAMES = {".dMIWO0HC00NUS": "MSCI_World_HC_NR", ".dMIWO0HC00GUS": "MSCI_World_HC_GR",
              ".dMIWO0HC00PUS": "MSCI_World_HC_PR", ".TRGSPA": "SP500_HC_TR", ".NTRGSPA": "SP500_HC_NR"}


GS_FROM = config.get("benchmark.gs_from")  # GS TREOD history before 2013 has gaps (NR 2003-2010) and stray prints vs LSEG
GS_TOL_BP = float(config.get("benchmark.gs_tolerance_bp"))


def index_levels() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Benchmark index levels by source priority: GS Marquee TREOD (from GS_FROM, and only where it agrees with
    LSEG within GS_TOL_BP when both exist), else LSEG. Returns (levels, source per date and column)."""
    ls = L.cached("index_levels")
    ls = ls.rename(columns=LSEG_NAMES) if ls is not None else pd.DataFrame()
    gs_file = DATA / "raw_licensed" / "marquee" / "treod_index_levels.parquet"
    gs = pd.read_parquet(gs_file) if gs_file.exists() else pd.DataFrame()
    ls, gs = ls.apply(pd.to_numeric, errors="coerce").astype(float), gs.astype(float)
    ls = ls[ls.index.dayofweek < 5]  # LSEG .TRGSPA carries a bad Sunday print (2012-02-12)
    gs = gs[gs.index.dayofweek < 5]
    cols = list(dict.fromkeys(list(ls.columns) + list(gs.columns)))
    idx = ls.index.union(gs.index)
    lv = pd.DataFrame(index=idx, columns=cols, dtype=float)
    src = pd.DataFrame("", index=idx, columns=cols)
    for c in cols:
        g = gs[c].reindex(idx) if c in gs else pd.Series(np.nan, index=idx)
        l_ = ls[c].reindex(idx) if c in ls else pd.Series(np.nan, index=idx)
        rel = (g / l_ - 1).abs() * 1e4
        use_g = g.notna() & (idx >= pd.Timestamp(GS_FROM)) & ~(rel > GS_TOL_BP)
        if c not in ls:
            use_g = g.notna()
        use_g = use_g.fillna(False).astype(bool)
        lv[c] = g.where(use_g, l_)
        src[c] = np.where(use_g, "gs_treod", np.where(l_.notna().to_numpy(), "lseg", ""))
    return lv, src


def lseg_index_returns() -> pd.DataFrame:
    """Daily index returns (GS-first levels; name kept for backward compatibility)."""
    lv, _ = index_levels()
    if lv.empty:
        return pd.DataFrame()
    return lv.pct_change(fill_method=None).dropna(how="all")


def etf_returns(tickers: list[str]) -> pd.DataFrame:
    adj = pd.read_parquet(PUB / "adj_close.parquet")
    cols = [t for t in tickers if t in adj]
    return adj[cols].pct_change(fill_method=None)


def french_industry(freq: str = "D") -> pd.DataFrame:
    sfx = "" if freq == "D" else "_m"
    i12 = pd.read_parquet(DATA / "french" / f"us_ind12{sfx}.parquet")[["Hlth"]].rename(columns={"Hlth": "FF12_Hlth"})
    i49 = pd.read_parquet(DATA / "french" / f"us_ind49{sfx}.parquet")[["Hlth", "MedEq", "Drugs"]]
    i49.columns = ["FF49_Hlth", "FF49_MedEq", "FF49_Drugs"]
    return i12.join(i49, how="outer")


def cap_weighted(ret: pd.DataFrame, mcap: pd.DataFrame, member: pd.DataFrame | None = None) -> pd.Series:
    """Daily cap-weighted return using the previous day's market cap (buy-and-hold within the day)."""
    w = mcap.shift(1).reindex(columns=ret.columns)
    if member is not None:
        w = w.where(member.reindex_like(w).fillna(False).astype(bool))
    r = ret.where(w.notna())
    num = (w * r).sum(axis=1, min_count=1)
    den = w.where(r.notna()).sum(axis=1, min_count=1)
    return (num / den).rename("HC_US_CW")


def to_monthly(r: pd.DataFrame | pd.Series, min_obs: int = 15):
    g = (1 + r).groupby(r.index.to_period("M"))
    out = g.prod(min_count=min_obs) - 1
    out.index = out.index.to_timestamp("M")
    return out


def compare(a: pd.Series, b: pd.Series, freq: str = "M") -> dict:
    """Agreement of two return series: correlation, annualised tracking difference and tracking error."""
    x = pd.concat([a, b], axis=1).dropna()
    if len(x) < 12:
        return {"n": int(len(x))}
    ann = 12 if freq == "M" else 252
    d = x.iloc[:, 0] - x.iloc[:, 1]
    return {"n": int(len(x)), "start": str(x.index.min().date()), "end": str(x.index.max().date()),
            "corr": round(float(x.corr().iloc[0, 1]), 4), "mean_diff_ann_pct": round(float(d.mean() * ann * 100), 3),
            "te_ann_pct": round(float(d.std() * np.sqrt(ann) * 100), 3)}


def validation_table(bench: pd.DataFrame, ref: str = "MSCI_World_HC_NR") -> pd.DataFrame:
    """Monthly correlation / tracking error of proxies against the benchmark and of US series against each other."""
    bm = to_monthly(bench)
    val = []
    for c in ["XDWH.L", "HLTW.L", "WHEA.L", "IXJ", "MSCI_World_HC_GR", "XLV", "SP500_HC_TR", "HC_US_CW", "FF12_Hlth"]:
        if c in bm and ref in bm:
            val.append({"series": c, "vs": ref, **compare(bm[c], bm[ref])})
    for a, b in [("XLV", "SP500_HC_TR"), ("HC_US_CW", "SP500_HC_TR"), ("HC_US_CW", "FF12_Hlth"), ("FF12_Hlth", "SP500_HC_TR")]:
        if a in bm and b in bm:
            val.append({"series": a, "vs": b, **compare(bm[a], bm[b])})
    return pd.DataFrame(val)
