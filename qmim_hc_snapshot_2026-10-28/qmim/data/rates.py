"""Risk-free and cash rates: Ken French RF (academic standard, used in all factor regressions), JPM DataQuery
USD funding rates (GC repo overnight, SOFR, EFFR) for the cash / short-rebate leg, the shared source router
(SOFR, EUR STR, SONIA from FRED / ECB / BoE, validated there) and FRED as the public fallback.

Output ``data/processed/rates_daily.parquet``: % p.a. columns as published, plus ``rf_ff_daily`` (decimal per
trading day, Ken French) and ``cash_rate_pa`` (first available of DQ GC repo, router SOFR, FRED EFFR, FRED DTB3).
Source priority: JPM DataQuery (GS Marquee has no entitled USD money-market rate dataset: SWAPRATES_STANDARD
returned no rows, IR datasets 403) > source router (validated public SOFR / EUR STR / SONIA) > FRED (cached; the
fredgraph endpoint was dropping connections on 2026-10-28).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from qmim import DATA
from qmim.data import fred

ROUTER = Path.home() / "Library" / "Application Support" / "market_data" / "source_router"
DQ_FILE = DATA / "raw_licensed" / "dataquery" / "usd_funding_rates.parquet"
DQ_IDS = {  # verified ENTITLED 2026-10-22 and re-pulled 2026-10-28 (FEASIBILITY.md row 7)
    "usd_gc_repo_on": ("1fc547d47e6d9687e7d6e82f89c4ee88-DQGNMTMMTFIM", "MMKT_RATE"),
    "usd_sofr": ("16e21fdc67c1805c528caf96ada02b6e-DQCBNKIRTFIM", "LEVEL"),
    "usd_effr": ("086b77d2c39f4afbe5dc5dc3730e6e20-DQCBNKIRTFIM", "LEVEL"),
}
ROUTER_IDS = ["usd.sofr", "eur.estr", "gbp.sonia"]
FRED_IDS = ["DTB3", "DGS3MO", "EFFR", "SOFR"]


def pull_dataquery(start: str = "2000-01-01") -> dict:
    """Refresh the DataQuery funding rates (licensed; kept under data/raw_licensed/dataquery/)."""
    from qmim.data import alt
    dq = alt.dataquery()
    frames, prov = {}, {}
    for name, (iid, attr) in DQ_IDS.items():
        f, st = dq.instruments([iid], attr, start, by_id=True)
        s = f[iid] if iid in f else pd.Series(dtype=float)
        frames[name] = s
        prov[name] = {"vendor": "JPM DataQuery", "instrument_id": iid, "attribute": attr, "status": st.get(iid),
                      "rows": int(s.notna().sum()), "first": str(s.first_valid_index()),
                      "last": str(s.last_valid_index()), "requests": 1,
                      "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    df = pd.DataFrame(frames)
    df.index.name = "date"
    DQ_FILE.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(DQ_FILE)
    DQ_FILE.with_suffix(".prov.json").write_text(json.dumps(prov, indent=1))
    return prov


FX_FILE = DATA / "raw_licensed" / "dataquery" / "fx_spot.parquet"
FX_EXPR = {"EURUSD": "DB(CFX,EUR,)", "USDCHF": "DB(CFX,CHF,)", "USDDKK": "DB(CFX,DKK,)", "GBPUSD": "DB(CFX,GBP,)",
           "USDJPY": "DB(CFX,JPY,)", "AUDUSD": "DB(CFX,AUD,)"}  # JPM London close; market quoting convention (verified by level, 2026-10-28)


def pull_fx(start: str = "20000101") -> pd.DataFrame:
    """FX spot for converting non-USD health care names / STOXX futures to USD (JPM DataQuery)."""
    from qmim.data import alt
    f, st = alt.dataquery().expressions(list(FX_EXPR.values()), start)
    df = pd.DataFrame({k: f[v] for k, v in FX_EXPR.items() if v in f})
    df.index = pd.DatetimeIndex(df.index).normalize()
    df.index.name = "date"
    FX_FILE.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(FX_FILE)
    FX_FILE.with_suffix(".prov.json").write_text(json.dumps({
        k: {"vendor": "JPM DataQuery", "expression": v, "status": st.get(v), "rows": int(df[k].notna().sum()) if k in df else 0,
            "first": str(df[k].first_valid_index()) if k in df else None, "requests": 1,
            "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")} for k, v in FX_EXPR.items()}, indent=1))
    return df


def pull_router(start: str = "2000-01-01") -> tuple[pd.DataFrame, dict]:
    if str(ROUTER) not in sys.path:
        sys.path.insert(0, str(ROUTER))
    import source_router as sr
    out, meta = {}, {}
    for sid in ROUTER_IDS:
        try:
            s = sr.fetch_series(sid, start, allow_lseg=False, client="qmim-research")
            out[sid] = s
            meta[sid] = {k: str(v) for k, v in s.attrs.items()}
        except Exception as exc:  # noqa: BLE001
            meta[sid] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    df = pd.DataFrame(out)
    df.index = pd.DatetimeIndex(df.index).normalize()
    return df, meta


def build(use_vendor: bool = True, refresh_public: bool = False) -> tuple[pd.DataFrame, dict]:
    prov: dict = {}
    cols = {}
    for sid in FRED_IDS:
        try:
            cols[f"fred_{sid}"] = fred.fetch_cached(sid, refresh=refresh_public)
            prov[f"fred_{sid}"] = {"vendor": "FRED", "id": sid, "desc": fred.SERIES.get(sid, ""),
                                   "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        except Exception as exc:  # noqa: BLE001
            prov[f"fred_{sid}"] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    if use_vendor:
        try:
            r, meta = pull_router()
            for c in r.columns:
                cols[f"router_{c}"] = r[c]
            prov.update({f"router_{k}": {"vendor": "source_router", **v} for k, v in meta.items()})
        except Exception as exc:  # noqa: BLE001
            prov["router"] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}
        if DQ_FILE.exists():
            dq = pd.read_parquet(DQ_FILE)
            for c in dq.columns:
                cols[f"dq_{c}"] = dq[c]
            prov.update({f"dq_{k}": v for k, v in json.loads(DQ_FILE.with_suffix(".prov.json").read_text()).items()})
    ff = pd.read_parquet(DATA / "french" / "us_ff5.parquet")["RF"].rename("rf_ff_daily")
    prov["rf_ff_daily"] = {"vendor": "Kenneth R. French Data Library", "id": "F-F_Research_Data_5_Factors_2x3_daily:RF",
                           "units": "decimal per trading day (1-month T-bill)"}
    df = pd.DataFrame(cols)
    df.index = pd.DatetimeIndex(df.index).normalize()
    df = df.join(ff, how="outer").sort_index()
    df = df[df.index >= "1999-01-01"]
    order = [c for c in ["dq_usd_gc_repo_on", "router_usd.sofr", "fred_EFFR", "fred_DTB3"] if c in df]
    cash = pd.Series(index=df.index, dtype=float)
    src = pd.Series(index=df.index, dtype=object)
    for c in order:
        fill = cash.isna() & df[c].notna()
        cash[fill], src[fill] = df.loc[fill, c], c
    df["cash_rate_pa"], df["cash_rate_source"] = cash.ffill(limit=5), src.ffill(limit=5)
    return df, prov


def cross_check(df: pd.DataFrame) -> dict:
    """Pairwise level agreement (bp) between sources for the same rate."""
    pairs = [("dq_usd_sofr", "router_usd.sofr"), ("dq_usd_sofr", "fred_SOFR"), ("dq_usd_effr", "fred_EFFR"),
             ("dq_usd_gc_repo_on", "router_usd.sofr")]
    out = {}
    for a, b in pairs:
        if a in df and b in df:
            d = (df[a] - df[b]).dropna() * 100
            if len(d):
                out[f"{a} vs {b}"] = {"n": int(len(d)), "mae_bp": round(float(d.abs().mean()), 2),
                                      "p95_bp": round(float(d.abs().quantile(0.95)), 2),
                                      "mean_bp": round(float(d.mean()), 2)}
    return out
