"""Frozen, shareable data snapshot and one-command reproduction.

    python -m qmim.reproduce --build-snapshot [--exclude-licensed-raw] [--date YYYY-MM-DD] [--no-zip]
    python -m qmim.reproduce --from-snapshot [PATH]   # offline: verify SHA-256, rebuild tables / charts, compare
    python -m qmim.reproduce --refresh [--public-only] [--lseg]   # re-pull (GS > JPM > LSEG > public), rebuild, snapshot

Snapshot layout (share/qmim_hc_snapshot_<date>/):
    raw/gs, raw/jpm, raw/lseg     vendor series as pulled (licensed; included by default, see --exclude-licensed-raw)
    raw/public                    Yahoo, Ken French, SSGA holdings
    raw/alphasense                AlphaSense A1-A8 pack (third-party research, cited per row)
    derived/processed             analysis-ready panels (returns, universe, benchmarks, residuals, futures, ...)
    derived/results               tables and charts (FF demo, QA, cross-checks, coverage)
    qmim/, scripts/, config.yaml, requirements*.txt, manifest.yaml, REPRODUCE.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from qmim import DATA, ROOT, config

SHARE = ROOT / "share"
VENDOR_PY = Path.home() / "Downloads" / "dash-m15-bond-monitoring" / "_tools" / ".venv_arm64" / "bin" / "python"
CODE = ["qmim", "scripts/ff_demo.py", "scripts/build_data.py", "scripts/integrate_alphasense.py",
        "scripts/fetch_french.py", "tests/test_ff.py", "tests/test_env_smoke.py", "tests/test_no_lookahead.py",
        "config.yaml", "requirements.txt", "requirements-lock.txt", "REPRODUCE.md", "docs"]
LIC = {"gs": "raw-licensed (GS Marquee)", "jpm": "raw-licensed (JPM DataQuery)", "lseg": "raw-licensed (LSEG)",
       "public": "public", "alphasense": "third-party research (AlphaSense; cited per row)"}

# (source glob under DATA, snapshot dir, license tag, vendor, identifiers, description)
RAW_SPEC = [
    ("raw_licensed/marquee/treod_index_levels.parquet", "raw/gs", "gs", "GS Marquee",
     "dataset TREOD, field closePrice; assets MAT1R4S2KK1BBFVT (M1WO0HC), MAS85CFVE1FD1QED (MXWO0HC), "
     "MANW3BN73RX9RYDG (S5HLTH), MA4B66MW5E27U8P32SB (SPX), MA4B66MW5E27U8P32CA (IXV), MA4B66MW5E27U8P32UM (SXDP), "
     "MANG6AYBJKYG5SG6 (SXDR), MA2RSE5TTB285YW3 (SXDGR)", "Daily index closing levels (index points, local ccy)"),
    ("raw_licensed/marquee/treod_msci_world.parquet", "raw/gs", "gs", "GS Marquee",
     "dataset TREOD, field closePrice; assets MA4B66MW5E27U8NN8WK (NDDUWI), MA04XPBZG85HJ40J (M1WO), "
     "MAM996F8PQW4PCXF (GDDUWI), MA4B66MW5E27U8NN8WL (MSDUWI)", "Broad MSCI World net / gross / price levels (USD)"),
    ("raw_licensed/marquee/treod_resolve_*.parquet", "raw/gs", "gs", "GS Marquee",
     "dataset TREOD queried by LSEG RIC root or LSEG CUSIP near each retire date (see qmim/data/gs_equity.py)",
     "LSEG RIC -> GS assetId resolution for delisted US HC names (rows, first / last date in window)"),
    ("raw_licensed/marquee/treod_stocks/*.parquet", "raw/gs/treod_stocks", "gs", "GS Marquee",
     "dataset TREOD by GS assetId (treod_resolve_dead_all.parquet)",
     "Daily close / adjusted close / bid / ask / OHLC / volume for 26 delisted US HC names (no dividends)"),
    ("raw_licensed/marquee/pull_log.jsonl", "raw/gs", "gs", "GS Marquee", "TREOD pull log",
     "Request counts, rows and UTC time per GS TREOD pull step"),
    ("raw_licensed/marquee/edrvol_hc_atm.parquet", "raw/gs", "gs", "GS Marquee",
     "dataset EDRVOL_PERCENT_V1_STANDARD; bbid JNJ UN, LLY UN, PFE UN, TMO UN, UNH UN, AZN LN; tenors 1m/3m; relativeStrike 1.0",
     "Single-name implied volatility (decimal), strike references forward / spot / normalized"),
    ("raw_licensed/dataquery/usd_funding_rates.parquet", "raw/jpm", "jpm", "JPM DataQuery",
     "instruments in usd_funding_rates.prov.json (GC repo O/N, SOFR, EFFR; attribute MMKT_RATE)", "USD funding rates (% p.a.)"),
    ("raw_licensed/dataquery/fx_spot.parquet", "raw/jpm", "jpm", "JPM DataQuery",
     "DB(CFX,EUR,) DB(CFX,CHF,) DB(CFX,DKK,) DB(CFX,GBP,) DB(CFX,JPY,) DB(CFX,AUD,)",
     "FX spot, JPM London close: EURUSD, GBPUSD, AUDUSD (USD per unit); USDCHF, USDDKK, USDJPY (units per USD)"),
    ("raw_licensed/lseg/index_levels.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     ".dMIWO0HC00NUS .dMIWO0HC00GUS .dMIWO0HC00PUS .TRGSPA .NTRGSPA (TRDPRC_1)", "Daily index levels"),
    ("raw_licensed/lseg/futures_hc_continuations.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "XAVc1 XAVc2 FSTHc1 FSTHc2 (TRDPRC_1, SETTLE, OPINT_1, ACVOL_UNS)", "HC sector futures continuations"),
    ("raw_licensed/lseg/dead_daily/*.parquet", "raw/lseg/dead_daily", "lseg", "LSEG Workspace (client qmim-research)",
     "delisted RICs (file names), TR.TotalReturn1D / TR.PriceClose / TR.Volume / TR.CompanyMarketCap",
     "Daily history of delisted US health care names"),
    ("raw_licensed/lseg/mcap_quarterly_part*.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "TR.CompanyMarketCap quarter-end, RICs in security_master", "Quarter-end company market cap (USD)"),
    ("raw_licensed/lseg/dead_mcap_annual_part*.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "TR.CompanyMarketCap annual, delisted RICs", "Annual market cap of delisted names (USD)"),
    ("raw_licensed/lseg/search_*.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "discovery search EQUITY_QUOTES (filters in pull_log.jsonl)", "Universe search results (identifiers, GICS/TRBC)"),
    ("raw_licensed/lseg/gics_*.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "TR.GICSSubIndustryCode etc. (SDate ignored by LSEG)", "GICS classification pulls"),
    ("raw_licensed/lseg/[bdm]*_*.parquet", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "see pull_log.jsonl", "Other LSEG pulls (borrow probe, dead companies, queues, RIC lists)"),
    ("raw_licensed/lseg/_discovery/*", "raw/lseg/_discovery", "lseg", "LSEG Workspace (client qmim-research)",
     "probe pulls (constituent weights - RICs masked, futures search, TR history tests)", "Discovery / probe outputs"),
    ("raw_licensed/lseg/pull_log.jsonl", "raw/lseg", "lseg", "LSEG Workspace (client qmim-research)",
     "every LSEG pull: step, ids, fields, cost, pulled_at", "Pull log (provenance and request cost)"),
    ("raw_licensed/*/*.prov.json", None, None, None, None, "Provenance sidecars"),
    ("raw_licensed/README.md", "raw", "gs", "-", "-", "Licensed-data README"),
    ("raw_public/yahoo/*", "raw/public/yahoo", "public", "Yahoo Finance via yfinance 1.7.0",
     "Yahoo tickers in security_master.yahoo + benchmark ETFs", "Daily close, adjusted close, volume, dividends / splits (US)"),
    ("raw_public/yahoo_intl/*", "raw/public/yahoo_intl", "public", "Yahoo Finance via yfinance 1.7.0",
     "symbols verified by Yahoo search (symbols.parquet)", "Non-US HC large caps, ADRs and XDWH lines; local currency"),
    ("raw_public/holdings/*", "raw/public/holdings", "public", "State Street Global Advisors",
     "https://www.ssga.com/.../holdings-daily-us-en-xlv.xlsx", "XLV holdings snapshot (weights %)"),
    ("raw_public/fred/*", "raw/public/fred", "public", "FRED", "series ids in file names", "FRED cache"),
    ("french/*.parquet", "raw/public/french", "public", "Kenneth R. French Data Library",
     "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html (file ids in .prov.json)",
     "Fama-French factors and industry portfolios (decimal returns)"),
    ("french/*.prov.json", "raw/public/french", "public", "Kenneth R. French Data Library", "-", "Provenance"),
    ("incoming/alphasense/A*.csv", "raw/alphasense", "alphasense", "AlphaSense (run by R. Lin)",
     "healthcare-pairs-csv-pack.zip (A1-A8) and healthcare-pairs-a9-a14-csv-pack.zip (A9-A14), 2026-10-28; "
     "citations per row", "AlphaSense A1-A14 verification tables"),
]
DERIVED_DESC = {
    "ret_daily": ("Daily total returns (decimal), columns = security_master.id", "Yahoo adj close (active) / LSEG TR (delisted); returns < -100% dropped"),
    "price_raw_daily": ("Daily unadjusted close (local ccy)", "Yahoo close un-split / LSEG TR.PriceClose"),
    "dollar_volume_daily": ("Daily dollar volume (USD)", "unadjusted close x volume"),
    "mcap_daily": ("Daily market cap (USD)", "LSEG quarter-end market cap drifted with unadjusted close, <= 120 days old"),
    "universe_monthly": ("Point-in-time month-end universe with GICS industry / sub-industry, hc_group, screens", "config.yaml universe.screens"),
    "security_master": ("Security master (759 US HC names): ids, names, status, GICS / TRBC tags, price source", "LSEG search + GICS pulls"),
    "benchmark_returns_daily": ("Daily returns (decimal) of MSCI World HC NR/GR/PR, S&P 500 HC, STOXX 600 HC, ETFs, FF industries, HC_US_CW", "levels -> returns; GS from 2013 if within 5 bp of LSEG"),
    "benchmark_weights_monthly": ("Month-end cap weights of core-eligible US HC names (benchmark-weight proxy)", "mcap / sum"),
    "rates_daily": ("Risk-free / financing rates (% p.a.) and FF RF (decimal daily)", "DQ > router (FRED/ECB/BoE) > FRED; Ken French RF"),
    "futures_xav_daily": ("E-mini HC Select Sector futures analytics: basis, implied financing, roll, returns", "LSEG futures x GS index x DQ/router rates, ACT/360"),
    "futures_fsth_daily": ("STOXX 600 HC futures analytics (EUR)", "LSEG futures x GS index x router ESTR, ACT/360"),
    "residual_ff5_daily": ("Point-in-time FF5 residual returns (decimal), columns = security_master.id", "config.yaml regression.residuals (t-1 loadings)"),
    "fx_returns_daily": ("Daily return of holding one unit of each currency, in USD (decimal)", "JPM DataQuery FX"),
    "intl_ret_daily_usd": ("Daily USD total returns of non-US HC large caps, ADRs and XDWH lines", "Yahoo adj close x JPM FX; Roche ROG->ROP correction"),
    "intl_dollar_volume_daily": ("Daily dollar volume (USD) of the intl lines", "close x volume x JPM FX"),
    "intl_master": ("Intl symbols verified by Yahoo search, currency, first / last date", "Yahoo search"),
    "event_calendar": ("AlphaSense A4 + A13 primary events with date_status confirmed / estimated / undated",
                       "qmim.data.alphasense.event_calendar / a13_status"),
    "loe_register": ("AlphaSense A13 patent / exclusivity / LOE register (year- or month-precision dates kept as text)",
                     "qmim.data.alphasense.a13_status"),
    "index_additions_alphasense": ("AlphaSense A9 named MSCI World additions mapped to our ids (deletions not available)",
                                   "scripts/integrate_alphasense.py step 6"),
    "pair_candidates_alphasense": ("AlphaSense A3 pair candidates mapped to our ids (not validated)", "alias map in scripts/integrate_alphasense.py"),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _describe(p: Path) -> dict:
    d: dict = {}
    try:
        if p.suffix == ".parquet":
            df = pd.read_parquet(p)
        elif p.suffix == ".csv":
            df = pd.read_csv(p, low_memory=False)
        else:
            return d
    except Exception as exc:  # noqa: BLE001
        return {"read_error": type(exc).__name__}
    d["rows"] = int(len(df))
    cols = [str(c) for c in df.columns]
    d["n_columns"] = len(cols)
    d["columns"] = cols if len(cols) <= 40 else cols[:10] + [f"... {len(cols) - 10} more"]
    idx = None
    try:
        if isinstance(df.index, pd.DatetimeIndex):
            idx = df.index
        elif "date" in df:
            idx = pd.DatetimeIndex(pd.to_datetime(df["date"].astype(str), errors="coerce", utc=True)).tz_localize(None)
    except Exception:  # noqa: BLE001
        idx = None
    if idx is not None and len(idx.dropna()):
        d["date_range"] = [str(idx.min().date()), str(idx.max().date())]
    return d


def _prov_time(p: Path) -> str | None:
    pj = p.with_suffix(".prov.json") if p.suffix != ".json" else None
    if pj is None or not pj.exists():
        return None
    ts = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("pulled_at", "written_at", "updated") and v:
                    try:
                        ts.append(datetime.fromtimestamp(float(v), timezone.utc).isoformat(timespec="seconds"))
                    except (TypeError, ValueError):
                        ts.append(str(v))
                else:
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads(pj.read_text()))
    return max(ts) if ts else None


def _lseg_times() -> dict:
    log = DATA / "raw_licensed" / "lseg" / "pull_log.jsonl"
    if not log.exists():
        return {}
    rows = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    return {"first": min(r["pulled_at"] for r in rows), "last": max(r["pulled_at"] for r in rows),
            "units_logged": int(sum(r.get("cost") or 0 for r in rows))}


def _write_parquet(df: pd.DataFrame, p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p, compression="zstd")


def derived_extras() -> dict[str, pd.DataFrame]:
    """Derived panels not written by build_data: FF5 residuals and FX returns."""
    out = {}
    from qmim.models import ff
    ret = pd.read_parquet(DATA / "processed" / "ret_daily.parquet")
    rc = config.get("regression.residuals")
    out["residual_ff5_daily"] = ff.residual_returns(ret, rc["model"], window=rc["window"], min_periods=rc["min_periods"],
                                                    shrink=rc["shrink"], subtract_alpha=rc["subtract_alpha"])
    fxf = DATA / "raw_licensed" / "dataquery" / "fx_spot.parquet"
    if fxf.exists():
        from qmim.data import intl
        out["fx_returns_daily"] = intl.fx_usd_per_unit().drop(columns=["USD", "GBp"]).pct_change(fill_method=None).iloc[1:]
    return out


def coverage_table(snap_data: Path | None = None) -> pd.DataFrame:
    """Series x source x date range x % non-missing (weekdays between first and last observation)."""
    D = snap_data or DATA
    rows = []

    def add(series, source, s, freq="B", note=""):
        s = pd.to_numeric(s, errors="coerce") if not isinstance(s, pd.Series) or s.dtype == object else s
        s = s.dropna()
        if s.empty:
            rows.append({"series": series, "source": source, "start": None, "end": None, "obs": 0, "pct_non_missing": 0.0, "note": note})
            return
        a, b = s.index.min(), s.index.max()
        exp = len(pd.bdate_range(a, b)) if freq == "B" else len(pd.period_range(a, b, freq="M"))
        n = s.index[s.index.dayofweek < 5].nunique() if freq == "B" else s.index.to_period("M").nunique()
        rows.append({"series": series, "source": source, "start": a.date(), "end": b.date(), "obs": int(n),
                     "pct_non_missing": round(100 * min(n / max(exp, 1), 1.0), 1), "note": note})

    P = D / "processed"
    b = pd.read_parquet(P / "benchmark_returns_daily.parquet")
    src = {"MSCI_World_HC_NR": "GS TREOD (2013+) / LSEG", "MSCI_World_HC_PR": "GS TREOD (2013+) / LSEG", "MSCI_World_HC_GR": "LSEG",
           "SP500_HC_TR": "LSEG", "SP500_HC_NR": "LSEG", "SP500_HC_PR": "GS TREOD", "SP500_PR": "GS TREOD",
           "HC_Select_Sector_PR": "GS TREOD", "STOXX600_HC_PR_EUR": "GS TREOD", "STOXX600_HC_NR_EUR": "GS TREOD",
           "STOXX600_HC_GR_EUR": "GS TREOD", "HC_US_CW": "derived (LSEG mcap x returns)"}
    for c in b.columns:
        add(f"benchmark: {c}", src.get(c, "Ken French" if c.startswith("FF") else "Yahoo"), b[c])
    r = pd.read_parquet(P / "rates_daily.parquet")
    for c in [c for c in r.columns if c != "cash_rate_source"]:
        add(f"rate: {c}", "JPM DataQuery" if c.startswith("dq_") else "Ken French" if c.startswith("rf_ff") else
            "router (FRED/ECB/BoE)" if c.startswith("router") else "composite (DQ GC repo > SOFR)", r[c])
    fxf = D / ("raw_licensed" if snap_data is None else "raw_licensed") / "dataquery" / "fx_spot.parquet"
    if fxf.exists():
        fx = pd.read_parquet(fxf)
        for c in fx:
            add(f"fx: {c}", "JPM DataQuery", fx[c])
    for root in ("xav", "fsth"):
        f = P / f"futures_{root}_daily.parquet"
        if f.exists():
            fu = pd.read_parquet(f)
            for c in ("F_c1", "fin_spread_bp_c1", "roll_spread_bp", "fut_tr"):
                add(f"futures {root.upper()}: {c}", "LSEG futures x GS index x DQ/router rates", fu[c])
    vf = D / "raw_licensed" / "marquee" / "edrvol_hc_atm.parquet"
    if vf.exists():
        v = pd.read_parquet(vf)
        v = v[(v["tenor"] == "3m") & (v["strikeReference"] == "forward")]
        for k, g in v.groupby("bbid"):
            add(f"implied vol 3m ATM: {k}", "GS EDRVOL_PERCENT_V1_STANDARD", g.set_index(pd.DatetimeIndex(g["date"]))["impliedVolatility"])
    ret = pd.read_parquet(P / "ret_daily.parquet")
    m = pd.read_parquet(P / "security_master.parquet").set_index("id")
    for srcname in ("yahoo", "lseg"):
        ids = [i for i in ret.columns if m["price_source"].get(i) == srcname and ret[i].notna().any()]
        if not ids:
            continue
        pct = [(ret[i].loc[ret[i].first_valid_index():ret[i].last_valid_index()].notna().mean()) for i in ids]
        rows.append({"series": f"stock returns ({len(ids)} US names)", "source": "Yahoo" if srcname == "yahoo" else "LSEG (delisted)",
                     "start": min(ret[i].first_valid_index() for i in ids).date(), "end": max(ret[i].last_valid_index() for i in ids).date(),
                     "obs": int(ret[ids].notna().sum().sum()), "pct_non_missing": round(100 * float(np.median(pct)), 1),
                     "note": "median over names, within each name's life"})
    nop = m[~m["price_source"].isin(["yahoo", "lseg"])]
    if len(nop):
        rows.append({"series": f"stock returns: delisted names without prices ({len(nop)})",
                     "source": "none (" + ", ".join(sorted(nop["price_source"].astype(str).unique())) + ")",
                     "start": None, "end": None, "obs": 0, "pct_non_missing": 0.0,
                     "note": "survivorship gap; see outputs/data/delisted_backfill_validation.csv"})
    gsr = D / "raw_licensed" / "marquee" / "treod_resolve_dead_all.parquet"
    if gsr.exists():
        g = pd.read_parquet(gsr)
        rows.append({"series": f"GS TREOD delisted-name closes / bid / ask ({g['our_ric'].nunique()} of {len(m[m['status'] != 'active'])} delisted)",
                     "source": "GS Marquee TREOD", "start": pd.Timestamp(g["first"].min()).date(), "end": pd.Timestamp(g["last"].max()).date(),
                     "obs": int(g["n"].sum()), "pct_non_missing": None,
                     "note": "cross-check of LSEG for the same names; price only (no dividends); see qmim/data/gs_equity.py"})
    for series, source, note in (
            ("stock borrow fees", "GS SLAS", "NOT ENTITLED (HTTP 403 on query); assumption grid kept"),
            ("long / short interest, S3 shares out", "GS S3_PARTNERS_EQ_*", "NOT ENTITLED (HTTP 403 on query)"),
            ("risk-model factor returns / exposures", "GS BARRA_USMEDS, BARRA_GEMLTL, AXIOMA_AXWW4M, WOLFE_QES_US_HC_2",
             "factor lists only; data endpoint HTTP 403"),
            ("GICS point-in-time history", "LSEG (SDate ignored)", "current GICS only; no PIT source")):
        rows.append({"series": series, "source": source, "start": None, "end": None, "obs": 0, "pct_non_missing": 0.0, "note": note})
    ir = P / "intl_ret_daily_usd.parquet"
    if ir.exists():
        x = pd.read_parquet(ir)
        for c in x.columns:
            add(f"intl USD return: {c}", "Yahoo x JPM FX", x[c])
    u = pd.read_parquet(P / "universe_monthly.parquet")
    for c in ("mcap_usd", "adv_usd", "gics_sub_industry"):
        add(f"universe monthly: {c}", "LSEG mcap/GICS, Yahoo/LSEG volume", u.groupby("date")[c].apply(lambda s: s.notna().mean()).where(lambda s: s > 0), "M",
            note="pct = months with any value; see universe_monthly for per-name coverage")
    asd = P / "alphasense"
    if asd.exists():
        for f in sorted(asd.glob("*.parquet")):
            a = pd.read_parquet(f)
            rows.append({"series": f"AlphaSense {f.stem}", "source": "AlphaSense", "start": None, "end": None, "obs": int(len(a)),
                         "pct_non_missing": round(100 * float(a["cited"].mean()), 1) if "cited" in a and len(a) else 0.0,
                         "note": "pct = rows with a cited source"})
    return pd.DataFrame(rows)


def build_snapshot(date: str | None = None, include_licensed_raw: bool = True, make_zip: bool = True) -> Path:
    date = date or datetime.now().strftime("%Y-%m-%d")
    snap = SHARE / f"qmim_hc_snapshot_{date}"
    if snap.exists():
        shutil.rmtree(snap)
    snap.mkdir(parents=True)
    files: list[dict] = []
    lseg_t = _lseg_times()

    def record(p: Path, **meta):
        e = {"path": str(p.relative_to(snap)), "bytes": p.stat().st_size, "sha256": sha256(p), **meta, **_describe(p)}
        files.append(e)

    excluded = []
    for pattern, sub, lic, vendor, ids, desc in RAW_SPEC:
        for src in sorted(DATA.glob(pattern)):
            if src.is_dir() or src.name.endswith(".bak"):
                continue
            if sub is None:  # prov sidecars follow their data file's folder
                lic2 = {"marquee": "gs", "dataquery": "jpm", "lseg": "lseg"}[src.parent.name]
                sub2 = f"raw/{lic2}"
            else:
                lic2, sub2 = lic, sub
            if lic2 in ("gs", "jpm", "lseg") and not include_licensed_raw:
                excluded.append({"path": str(src.relative_to(DATA)), "license": LIC[lic2], "vendor": vendor, "identifiers": ids})
                continue
            dst = snap / sub2 / src.name
            if any(f["path"] == str(dst.relative_to(snap)) for f in files):
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            pulled = _prov_time(src) or (lseg_t.get("last") if lic2 == "lseg" else None)
            record(dst, kind="raw", license=LIC[lic2], vendor=vendor, identifiers=ids, description=desc, pulled_at=pulled,
                   source_path=str(src.relative_to(DATA)), transformations=["none (as pulled)"])

    proc = DATA / "processed"
    extras = derived_extras()
    for name, df in extras.items():
        _write_parquet(df, proc / f"{name}.parquet")
    licensed_inputs = {"ret_daily", "price_raw_daily", "dollar_volume_daily", "mcap_daily", "universe_monthly", "security_master",
                       "benchmark_returns_daily", "benchmark_weights_monthly", "rates_daily", "futures_xav_daily",
                       "futures_fsth_daily", "residual_ff5_daily", "fx_returns_daily", "intl_ret_daily_usd", "intl_dollar_volume_daily"}
    for p in sorted(proc.glob("*.parquet")):
        name = p.stem
        if name.startswith("alphasense_A"):
            continue
        df = pd.read_parquet(p)
        dst = snap / "derived" / "processed" / f"{name}.parquet"
        _write_parquet(df, dst)
        desc, how = DERIVED_DESC.get(name, ("", ""))
        lic = "derived-from-licensed" if name in licensed_inputs else "derived (public / AlphaSense inputs)"
        record(dst, kind="derived", license=lic, vendor="computed (qmim)", description=desc,
               pulled_at=_prov_time(p), transformations=[how] if how else [], source_path=str(p.relative_to(DATA)))
        if df.size <= 250_000 and not isinstance(df.columns, pd.MultiIndex):
            c = dst.with_suffix(".csv")
            df.to_csv(c, index=isinstance(df.index, pd.DatetimeIndex))
            record(c, kind="derived (csv copy)", license=lic, vendor="computed (qmim)", description=desc + " (CSV copy)")
    for p in sorted((proc / "alphasense").glob("*.parquet")):
        dst = snap / "derived" / "processed" / "alphasense" / p.name
        _write_parquet(pd.read_parquet(p), dst)
        record(dst, kind="derived", license=LIC["alphasense"], vendor="AlphaSense (cleaned by qmim.data.alphasense)",
               description="cleaned AlphaSense table: NOT FOUND -> missing, citations in cite_ids, cited_document / cited_date per row",
               transformations=["qmim.data.alphasense.load_table"])
    cov = coverage_table()
    (ROOT / "outputs" / "data").mkdir(parents=True, exist_ok=True)
    cov.to_csv(ROOT / "outputs" / "data" / "coverage_table.csv", index=False)
    demo = sorted((ROOT / "outputs" / "ff_demo").glob("*.csv"))
    newest_in = max(p.stat().st_mtime for p in proc.glob("*.parquet"))
    if not demo or min(p.stat().st_mtime for p in demo) < newest_in:
        print("ff_demo outputs older than processed data: re-running scripts/ff_demo.py")
        subprocess.run([sys.executable, str(ROOT / "scripts" / "ff_demo.py")], cwd=ROOT, check=True,
                       env={**os.environ, "MPLBACKEND": "Agg"})
    for sub in ("ff_demo", "data"):
        for p in sorted((ROOT / "outputs" / sub).glob("*")):
            if p.suffix in (".csv", ".png", ".json") and p.is_file():
                dst = snap / "derived" / "results" / sub / p.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
                record(dst, kind="result", license="derived-from-licensed", vendor="computed (qmim)",
                       description=f"{sub} output", transformations=[f"scripts/{'ff_demo' if sub == 'ff_demo' else 'build_data / integrate_alphasense'}.py"])

    for c in CODE:
        src = ROOT / c
        if not src.exists():
            continue
        dst = snap / c
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    for p in sorted(x for x in snap.rglob("*") if x.is_file() and x.suffix in (".py", ".yaml", ".txt", ".md", ".csv")
                    and (x.parts[len(snap.parts)] in ("qmim", "scripts", "tests", "docs") or x.parent == snap)):
        if not any(f["path"] == str(p.relative_to(snap)) for f in files):
            record(p, kind="code / docs", license="project code (QMIM)", vendor="-")

    py = sys.version.split()[0]
    manifest = {
        "snapshot": snap.name, "created_at": _now(), "python": py, "platform": sys.platform,
        "config_sha256": sha256(ROOT / "config.yaml"),
        "licensed_raw_included": include_licensed_raw,
        "license_tags": {"raw-licensed (...)": "vendor data as pulled; shared for this class project with Ribo's confirmation",
                         "derived-from-licensed": "computed from licensed + public inputs", "public": "public sources",
                         "third-party research (AlphaSense; cited per row)": "AlphaSense output, cite when used"},
        "source_priority": "GS Marquee > JPM DataQuery > LSEG (client qmim-research, 300/day) > public",
        "lseg_pulls": lseg_t,
        "excluded_licensed_raw": excluded,
        "files": files,
    }
    (snap / "manifest.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True, width=140))
    if make_zip:
        z = SHARE / f"{snap.name}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for p in sorted(snap.rglob("*")):
                if p.is_file():
                    zf.write(p, Path(snap.name) / p.relative_to(snap))
        print(f"zip {z} {z.stat().st_size / 1e6:.1f} MB")
    print(f"snapshot {snap} files {len(files)} size {sum(f['bytes'] for f in files) / 1e6:.1f} MB")
    return snap


def verify_hashes(snap: Path, skipped: list[str] | None = None) -> list[dict]:
    """Missing files tagged raw-licensed (GS / JPM / LSEG raw, not redistributed in the shared repository) are
    appended to `skipped` instead of being reported as problems; every derived panel built from them is still
    hash-checked and recomputed."""
    m = yaml.safe_load((snap / "manifest.yaml").read_text())
    bad = []
    for f in m["files"]:
        p = snap / f["path"]
        if not p.exists():
            if skipped is not None and str(f.get("license") or "").startswith("raw-licensed"):
                skipped.append(f["path"])
                continue
            bad.append({"path": f["path"], "problem": "missing"})
        elif sha256(p) != f["sha256"]:
            bad.append({"path": f["path"], "problem": "hash mismatch"})
    return bad


def _compare(a: pd.DataFrame, b: pd.DataFrame, rtol=1e-7, atol=1e-10) -> str | None:
    if list(a.columns) != list(b.columns) or len(a) != len(b):
        return f"shape/columns differ {a.shape} vs {b.shape}"
    for c in a.columns:
        x, y = a[c], b[c]
        xn, yn = pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")
        if xn.notna().sum() == x.notna().sum() and x.notna().any():
            if not np.allclose(xn.to_numpy(float), yn.to_numpy(float), rtol=rtol, atol=atol, equal_nan=True):
                return f"column {c} differs (max abs {np.nanmax(np.abs(xn - yn)):.3g})"
        elif not (x.astype(str).fillna("") == y.astype(str).fillna("")).all():
            return f"column {c} differs (text)"
    return None


def from_snapshot(snap: Path) -> int:
    snap = snap.resolve()
    print("verifying hashes ...")
    skipped: list[str] = []
    bad = verify_hashes(snap, skipped)
    print("hashes:", "all OK" if not bad else bad[:10])
    if skipped:
        print(f"note: {len(skipped)} licensed raw files (raw/gs, raw/jpm, raw/lseg) are not in this copy and were "
              "skipped; the derived panels built from them are checked above")
    tmp = Path(tempfile.mkdtemp(prefix="qmim_repro_"))
    try:
        (tmp / "processed").symlink_to(snap / "derived" / "processed")
        (tmp / "french").symlink_to(snap / "raw" / "public" / "french")
        if (snap / "raw" / "jpm").exists():
            (tmp / "raw_licensed").mkdir()
            for v, d in (("marquee", "gs"), ("dataquery", "jpm"), ("lseg", "lseg")):
                if (snap / "raw" / d).exists():
                    (tmp / "raw_licensed" / v).symlink_to(snap / "raw" / d)
        out = ROOT / "outputs" / "reproduced" / snap.name
        out.mkdir(parents=True, exist_ok=True)
        env = {**os.environ, "QMIM_DATA": str(tmp), "QMIM_OUT": str(out / "ff_demo"), "QMIM_CONFIG": str(snap / "config.yaml"),
               "MPLBACKEND": "Agg"}
        code_root = snap if (snap / "scripts" / "ff_demo.py").exists() else ROOT
        print("running ff_demo on the snapshot ...")
        r = subprocess.run([sys.executable, str(code_root / "scripts" / "ff_demo.py")], env=env, cwd=code_root,
                           capture_output=True, text=True)
        if r.returncode:
            print(r.stderr[-2000:])
            return 1
        res = []
        ref = snap / "derived" / "results" / "ff_demo"
        for p in sorted((out / "ff_demo").glob("*.csv")):
            q = ref / p.name
            res.append({"output": f"ff_demo/{p.name}", "status": "no reference" if not q.exists() else
                        (_compare(pd.read_csv(p), pd.read_csv(q)) or "MATCH")})
        for p in sorted((out / "ff_demo").glob("*.png")):
            res.append({"output": f"ff_demo/{p.name}", "status": "regenerated"})
        # summaries recomputed in this process from the snapshot
        os.environ.update({"QMIM_DATA": str(tmp), "QMIM_CONFIG": str(snap / "config.yaml")})
        sp = subprocess.run([sys.executable, "-c", _RECOMPUTE, str(out), str(snap)], env=env, cwd=code_root,
                            capture_output=True, text=True)
        if sp.returncode:
            print(sp.stderr[-2000:])
        for line in sp.stdout.splitlines():
            if line.startswith("{"):
                res.append(json.loads(line))
        rep = pd.DataFrame(res)
        rep.to_csv(out / "verification_report.csv", index=False)
        print(rep.to_string(index=False))
        ok = not bad and rep["status"].isin(["MATCH", "regenerated", "no reference"]).all()
        print("REPRODUCED OK" if ok else "DIFFERENCES FOUND", "->", out)
        return 0 if ok else 2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


_RECOMPUTE = r'''
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, ".")
from qmim import DATA, config
from qmim.models import ff
from qmim.data import benchmarks as BM, futures as FU
from qmim.universe import build as B
from qmim.reproduce import _compare
out, snap = Path(sys.argv[1]), Path(sys.argv[2])
R = snap / "derived" / "results" / "data"
P = DATA / "processed"
def emit(name, got, ref_file):
    got.to_csv(out / name, index=False)
    q = R / ref_file
    st = "no reference" if not q.exists() else (_compare(pd.read_csv(out / name), pd.read_csv(q)) or "MATCH")
    print(json.dumps({"output": name, "status": st}))
emit("universe_summary_yearend.csv", B.yearend_summary(pd.read_parquet(P / "universe_monthly.parquet")), "universe_summary_yearend.csv")
emit("benchmark_validation_monthly.csv", BM.validation_table(pd.read_parquet(P / "benchmark_returns_daily.parquet")), "benchmark_validation_monthly.csv")
fs = pd.concat([FU.summary(pd.read_parquet(P / f"futures_{r.lower()}_daily.parquet"), r) for r in FU.CONTRACTS])
emit("futures_summary_by_year.csv", fs, "futures_summary_by_year.csv")
rc = config.get("regression.residuals")
ret = pd.read_parquet(P / "ret_daily.parquet")
res = ff.residual_returns(ret, rc["model"], window=rc["window"], min_periods=rc["min_periods"], shrink=rc["shrink"],
                          subtract_alpha=rc["subtract_alpha"])
ref = pd.read_parquet(P / "residual_ff5_daily.parquet")
d = float(np.nanmax(np.abs(res.to_numpy() - ref.reindex_like(res).to_numpy())))
print(json.dumps({"output": "residual_ff5_daily (recomputed)", "status": "MATCH" if d < 1e-10 else f"max abs diff {d:.3g}"}))
'''


def refresh(public_only: bool, lseg: bool, vendor_python: Path) -> int:
    py = str(vendor_python if (vendor_python.exists() and not public_only) else sys.executable)
    steps = [[py, "scripts/build_data.py"] + (["--public-only"] if public_only else
                                              ["--refresh-gs", "--refresh-rates", "--refresh-yahoo"] + (["--lseg"] if lseg else []))]
    if not public_only:
        steps.append([py, "-c", "import sys; sys.path.insert(0,'.'); from qmim.data import rates, marquee; "
                                "rates.pull_fx(); marquee.implied_vol(refresh=True)"])
    steps += [[sys.executable, "scripts/integrate_alphasense.py"], [sys.executable, "scripts/ff_demo.py"]]
    for s in steps:
        print(">>", " ".join(s[:3]))
        if subprocess.run(s, cwd=ROOT).returncode:
            return 1
    build_snapshot()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m qmim.reproduce", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--build-snapshot", action="store_true")
    g.add_argument("--from-snapshot", nargs="?", const="", metavar="PATH")
    g.add_argument("--refresh", action="store_true")
    ap.add_argument("--exclude-licensed-raw", action="store_true", help="leave GS / JPM / LSEG raw files out (listed by identifier)")
    ap.add_argument("--date")
    ap.add_argument("--no-zip", action="store_true")
    ap.add_argument("--public-only", action="store_true")
    ap.add_argument("--lseg", action="store_true")
    ap.add_argument("--vendor-python", type=Path, default=VENDOR_PY)
    a = ap.parse_args(argv)
    if a.build_snapshot:
        build_snapshot(a.date, not a.exclude_licensed_raw, not a.no_zip)
        return 0
    if a.from_snapshot is not None:
        p = Path(a.from_snapshot) if a.from_snapshot else (ROOT if (ROOT / "manifest.yaml").exists() else
                                                          max(SHARE.glob("qmim_hc_snapshot_*/"), default=None))
        if p is None:
            sys.exit("no snapshot found; pass a path")
        return from_snapshot(Path(p))
    return refresh(a.public_only, a.lseg, a.vendor_python)


if __name__ == "__main__":
    raise SystemExit(main())
