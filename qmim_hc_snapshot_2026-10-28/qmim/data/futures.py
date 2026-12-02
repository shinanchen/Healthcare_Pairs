"""Health care sector index futures: basis, implied financing, roll and tracking vs the net total return benchmark.

Contracts (RICs verified by LSEG search 2026-10-28, ``data/raw_licensed/lseg/_discovery/futures_search.parquet``):
- E-mini Health Care Select Sector (CME), ``XAVc1`` / ``XAVc2``, underlying ``.IXV``; multiplier USD 100.
- STOXX Europe 600 Health Care (Eurex), ``FSTHc1`` / ``FSTHc2``, underlying ``.SXDP``; multiplier EUR 50.
Both expire on the third Friday of Mar / Jun / Sep / Dec (search: XAVZ26 and FSTHZ26 expire 2026-12-18).

Inputs: LSEG continuation settlements (2016-11 onward), GS Marquee TREOD underlyings (IXV, SXDP, SXDR, SXDGR),
financing SOFR (JPM DataQuery; DQ GC repo before 2018-04) and EUR STR (ECB via source router, from 2019-10).
Dividends between today and expiry are the *realised* dividends (perfect foresight) from total-return / price index
pairs: STOXX gross (SXDGR / SXDP); for IXV the S&P 500 Health Care TR (LSEG) / price (GS) pair as a proxy.
Formulas follow the delta-one monitor toolkit (``delta-one-monitor/d1/calc/basis.py``, ``roll.py``), ACT/360.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from qmim import DATA
from qmim import config

LSEG_FILE = DATA / "raw_licensed" / "lseg" / "futures_hc_continuations.parquet"
GS_FILE = DATA / "raw_licensed" / "marquee" / "treod_index_levels.parquet"
DQ_FILE = DATA / "raw_licensed" / "dataquery" / "usd_funding_rates.parquet"
ROUTER = Path.home() / "Library" / "Application Support" / "market_data" / "source_router"
BASIS = config.get("futures.day_count_basis")
CONTRACTS = {
    "XAV": {"name": "E-mini Health Care Select Sector (CME)", "underlying": "HC_Select_Sector_PR", "ccy": "USD",
            "multiplier": 100, "div_pair": ("SP500_HC_TR", "SP500_HC_PR"), "nr": "XLV_TR"},
    "FSTH": {"name": "STOXX Europe 600 Health Care (Eurex)", "underlying": "STOXX600_HC_PR_EUR", "ccy": "EUR",
             "multiplier": 50, "div_pair": ("STOXX600_HC_GR_EUR", "STOXX600_HC_PR_EUR"), "nr": "STOXX600_HC_NR_EUR"},
}

try:  # the desk toolkit, when present on this machine
    sys.path.insert(0, str(Path.home() / "Downloads" / "delta-one-monitor"))
    from d1.calc.basis import basis_metrics  # type: ignore
except Exception:  # noqa: BLE001
    def basis_metrics(F, S, r, days, D, basis, min_dtm=5, suffix=""):
        tau = days / basis
        live = days >= min_dtm
        with np.errstate(divide="ignore", invalid="ignore"):
            r_impl = (F - S + D) / (tau * (S - D / 2))
        fair = S * (1 + r * tau) - D * (1 + r * tau / 2)
        return pd.DataFrame({"F": F, "days": days, "r": r, "div_est": D, "basis_pts": F - S,
                             "basis_bp": (F / S - 1) * 1e4, "fair": fair, "mispricing_bp": (F - fair) / S * 1e4,
                             "impl_fin": r_impl.where(live), "fin_spread_bp": ((r_impl - r) * 1e4).where(live),
                             "carry_ann_pct": ((F / S - 1) / tau * 100).where(live)}).add_suffix(suffix)
finally:
    sys.path.pop(0)


def quarterly_expiries(start="2016-01-01", end="2028-12-31") -> pd.DatetimeIndex:
    """Third Fridays of Mar / Jun / Sep / Dec (exchange holidays not adjusted)."""
    m = pd.date_range(start, end, freq="QS-MAR")
    return pd.DatetimeIndex([d + pd.Timedelta(days=(4 - d.weekday()) % 7 + 14) for d in m])


def expiry_c1_c2(dates: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    ex = quarterly_expiries(dates.min() - pd.Timedelta(days=100), dates.max() + pd.Timedelta(days=400))
    pos = ex.searchsorted(dates)  # first expiry >= date: c1 still trades on its expiry day
    return pd.Series(ex[pos], index=dates), pd.Series(ex[pos + 1], index=dates)


def load_inputs() -> dict:
    f = pd.read_parquet(LSEG_FILE)
    gs = pd.read_parquet(GS_FILE)
    out = {"fut": f, "gs": gs}
    from qmim.data import lseg_hc as L
    ls = L.cached("index_levels")
    if ls is not None:
        out["lseg_idx"] = ls.rename(columns={".TRGSPA": "SP500_HC_TR", ".NTRGSPA": "SP500_HC_NR"})
    yh = DATA / "raw_public" / "yahoo" / "adj_close.parquet"
    if yh.exists():  # XLV tracks IXV (the E-mini's underlying); its adjusted close is the investable TR comparator
        xlv = pd.read_parquet(yh, columns=["XLV"])["XLV"].rename("XLV_TR")
        out["lseg_idx"] = out.get("lseg_idx", pd.DataFrame()).join(xlv, how="outer")
    dq = pd.read_parquet(DQ_FILE) if DQ_FILE.exists() else pd.DataFrame()
    usd = dq.get("usd_sofr", pd.Series(dtype=float)).combine_first(dq.get("usd_gc_repo_on", pd.Series(dtype=float)))
    out["r_USD"] = usd / 100
    try:
        if str(ROUTER) not in sys.path:
            sys.path.insert(0, str(ROUTER))
        import source_router as sr
        out["r_EUR"] = sr.fetch_series("eur.estr", "2016-01-01", allow_lseg=False, client="qmim-research") / 100
    except Exception:  # noqa: BLE001
        out["r_EUR"] = pd.Series(dtype=float)
    return out


def _realised_div_points(S: pd.Series, tr: pd.Series, pr: pd.Series, expiry: pd.Series) -> pd.Series:
    """Dividend points between t and expiry implied by TR / PR index growth; trailing-yield fill past the data."""
    ratio = (tr / pr).dropna()
    ratio = ratio[~ratio.index.duplicated()]
    idx = S.index
    r_t = ratio.reindex(idx).ffill()
    full = ratio.reindex(ratio.index.union(pd.DatetimeIndex(expiry.unique()))).sort_index().ffill()
    r_T = pd.Series(full.reindex(expiry.values).values, index=idx)
    known = expiry <= ratio.index.max()
    D = S * (r_T / r_t - 1)
    ttm = (r_t / ratio.reindex(idx - pd.Timedelta(days=365), method="ffill").values - 1)
    tau = (expiry - pd.Series(idx, index=idx)).dt.days / 365.0
    return D.where(known, S * ttm * tau)


def analytics(root: str, inp: dict | None = None) -> pd.DataFrame:
    """Daily basis / financing / roll / tracking block for one contract root."""
    inp = inp or load_inputs()
    c = CONTRACTS[root]
    f = inp["fut"]
    F1, F2 = f[f"{root}c1|SETTLE"], f[f"{root}c2|SETTLE"]
    idx = F1.dropna().index
    F1, F2 = F1.reindex(idx), F2.reindex(idx)
    levels = inp["gs"].join(inp.get("lseg_idx", pd.DataFrame()), how="outer")
    S = levels[c["underlying"]].reindex(idx)
    e1, e2 = expiry_c1_c2(idx)
    d1 = (e1 - pd.Series(idx, index=idx)).dt.days
    d2 = (e2 - pd.Series(idx, index=idx)).dt.days
    r = inp[f"r_{c['ccy']}"].reindex(idx, method="ffill", tolerance=pd.Timedelta(days=5))
    tr, pr = (levels[k] for k in c["div_pair"])
    D1 = _realised_div_points(S, tr, pr, e1)
    D2 = _realised_div_points(S, tr, pr, e2)
    b1 = basis_metrics(F1.reindex(idx), S, r, d1, D1, BASIS, suffix="_c1")
    b2 = basis_metrics(F2.reindex(idx), S, r, d2, D2, BASIS, suffix="_c2")
    out = pd.concat([b1, b2], axis=1)
    out["S"], out["expiry_c1"], out["expiry_c2"] = S, e1, e2
    tau12 = (d2 - d1) / BASIS
    d12 = D2 - D1
    with np.errstate(divide="ignore", invalid="ignore"):
        r12 = (F2 - F1 + d12) / (tau12 * (F1 - d12 / 2))
    out["roll_impl_fin"] = r12
    out["roll_spread_bp"] = (r12 - r) * 1e4
    out["roll_cost_bp"] = ((F2 / F1 - 1) * 1e4)          # price paid to roll long c1 -> c2, before carry
    rolled = e1.ne(e1.shift())
    fr = F1 / F1.shift() - 1
    fr[rolled] = (F1 / F2.shift() - 1)[rolled]           # c1 on a roll day is yesterday's c2
    days = pd.Series(idx, index=idx).diff().dt.days
    out["fut_ret"] = fr
    out["fut_tr"] = fr + r.shift() * days / BASIS        # fully collateralised long futures
    nr = levels.get(c["nr"])
    if nr is not None:
        out["nr_ret"] = nr.reindex(idx).pct_change(fill_method=None)
    out.attrs = {}
    return out


def summary(a: pd.DataFrame, root: str) -> pd.DataFrame:
    """Per-year: implied financing spread (c1, >= 5 days), year-end spike, roll spread at rolls, tracking vs NR."""
    x = a.copy()
    x["year"] = x.index.year
    rollw = (x["days_c1"] <= 10) & (x["days_c1"] >= 1)
    ye = (x.index.month == 12) & (x.index.day >= 10)
    rows = []
    for y, g in x.groupby("year"):
        both = g[["fut_tr", "nr_ret"]].dropna() if "nr_ret" in g else pd.DataFrame(columns=["fut_tr", "nr_ret"])
        td = both["fut_tr"] - both["nr_ret"]
        rows.append({"root": root, "year": y, "n": len(g), "n_tracking": len(both),
                     "fin_spread_bp_median": g["fin_spread_bp_c1"].median(),
                     "fin_spread_bp_p90": g["fin_spread_bp_c1"].quantile(0.9),
                     "fin_spread_bp_yearend_median": g.loc[ye[x["year"] == y], "fin_spread_bp_c2"].median(),
                     "roll_spread_bp_median": g.loc[rollw[x["year"] == y], "roll_spread_bp"].median(),
                     "tracking_diff_vs_nr_pct": 100 * ((1 + both["fut_tr"]).prod() - (1 + both["nr_ret"]).prod())
                     if len(both) > 100 else np.nan,
                     "tracking_error_vs_nr_pct": 100 * td.std() * np.sqrt(252) if len(td) > 100 else np.nan})
    return pd.DataFrame(rows)
