"""GS Marquee pulls (priority 1). Licensed: raw data stays in data/raw_licensed/marquee/.

Verified on 2026-10-28 (scripts/probe_vendor_hc.py, probe_marquee_hc2.py, probe_marquee_hc3.py):
- ``TREOD`` (LSEG DataScope equity / index closes, served by GS) is entitled for the index assets below, from 2002.
  The two MSCI series go through the source router (``eq.msci_world_hc_nr`` / ``eq.msci_world_hc_pr``, validated
  PASS vs LSEG: MAE 0.07 / 0.09 bp since 2015); S&P 500 HC and SPX are pulled here directly.
- Single stocks / ETFs do not resolve to Marquee assets (ticker lookup returns Company / CDS assets only), so
  stock prices cannot come from GS. FactSet ETF holdings / NAV / reference, SLAS, S3 short interest, PBFA / PBFF,
  single-stock market impact, FactSet capital structure, risk-model numbers: HTTP 403 (see FEASIBILITY.md).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from qmim import DATA

RAW = DATA / "raw_licensed" / "marquee"
ROUTER = Path.home() / "Library" / "Application Support" / "market_data" / "source_router"
ASSETS = {  # GS asset id -> (bbid, name), resolved via /assets/data/query on bbid
    "MAT1R4S2KK1BBFVT": ("M1WO0HC", "MSCI_World_HC_NR"),
    "MAS85CFVE1FD1QED": ("MXWO0HC", "MSCI_World_HC_PR"),
    "MANW3BN73RX9RYDG": ("S5HLTH", "SP500_HC_PR"),
    "MA4B66MW5E27U8P32SB": ("SPX", "SP500_PR"),
    "MA4B66MW5E27U8P32CA": ("IXV", "HC_Select_Sector_PR"),      # E-mini Health Care Select Sector underlying
    "MA4B66MW5E27U8P32UM": ("SXDP", "STOXX600_HC_PR_EUR"),      # STOXX Europe 600 Health Care futures underlying
    "MANG6AYBJKYG5SG6": ("SXDR", "STOXX600_HC_NR_EUR"),
    "MA2RSE5TTB285YW3": ("SXDGR", "STOXX600_HC_GR_EUR"),
}
ROUTER_IDS = {"eq.msci_world_hc_nr": "MSCI_World_HC_NR", "eq.msci_world_hc_pr": "MSCI_World_HC_PR"}
DIRECT = ["MANW3BN73RX9RYDG", "MA4B66MW5E27U8P32SB", "MA4B66MW5E27U8P32CA", "MA4B66MW5E27U8P32UM",
          "MANG6AYBJKYG5SG6", "MA2RSE5TTB285YW3"]


def _router():
    if str(ROUTER) not in sys.path:
        sys.path.insert(0, str(ROUTER))
    import source_router as sr
    return sr


VOL_DS = "EDRVOL_PERCENT_V1_STANDARD"
VOL_BBIDS = ["JNJ UN", "LLY UN", "PFE UN", "TMO UN", "UNH UN", "AZN LN"]  # the HC names in its coverage (2026-10-28)


def implied_vol(start: str = "2015-01-01", tenors=("1m", "3m"), refresh: bool = False) -> pd.DataFrame:
    """Forward-ATM implied vol (relativeStrike 1.0) for the covered HC names; long frame, cached."""
    out = RAW / "edrvol_hc_atm.parquet"
    if out.exists() and not refresh:
        return pd.read_parquet(out)
    from qmim.data import alt
    df = alt.marquee().query(VOL_DS, {"bbid": VOL_BBIDS, "tenor": list(tenors), "relativeStrike": [1.0]}, start)
    df = df[["date", "bbid", "tenor", "impliedVolatility", "absoluteStrike", "strikeReference"]].sort_values(["bbid", "date"])
    RAW.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    out.with_suffix(".prov.json").write_text(json.dumps({
        "vendor": "GS Marquee", "dataset": VOL_DS, "where": {"bbid": VOL_BBIDS, "tenor": list(tenors), "relativeStrike": 1.0},
        "rows": int(len(df)), "first": str(df["date"].min().date()) if len(df) else None,
        "requests": len(pd.date_range(start, pd.Timestamp.today(), freq="365D")),
        "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1))
    return df


WORLD = {  # broad MSCI World, verified by bbid lookup + TREOD closes (scripts/probe_msci_world.py, 2026-10-28)
    "MA4B66MW5E27U8NN8WK": ("NDDUWI", "MSCI_World_NR"),
    "MA04XPBZG85HJ40J": ("M1WO", "MSCI_World_NR_M1WO"),
    "MAM996F8PQW4PCXF": ("GDDUWI", "MSCI_World_GR"),
    "MA4B66MW5E27U8NN8WL": ("MSDUWI", "MSCI_World_PR"),
}


def msci_world_levels(start: str = "2001-01-01", refresh: bool = False) -> pd.DataFrame:
    """Daily TREOD closes of the broad MSCI World (net / gross / price, USD); comparator for the A10 factsheet check."""
    out = RAW / "treod_msci_world.parquet"
    if out.exists() and not refresh:
        return pd.read_parquet(out)
    from qmim.data import alt
    df = alt.marquee().query("TREOD", {"assetId": list(WORLD)}, start)
    cols, prov = {}, {}
    nreq = len(pd.date_range(start, pd.Timestamp.today(), freq="365D"))
    for aid, (bbid, name) in WORLD.items():
        s = df[df["assetId"] == aid].set_index("date")["closePrice"].astype(float).sort_index()
        cols[name] = s[~s.index.duplicated(keep="last")]
        prov[name] = {"vendor": "GS Marquee", "dataset": "TREOD", "assetId": aid, "bbid": bbid, "field": "closePrice",
                      "requests": nreq, "rows": int(s.notna().sum()),
                      "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lv = pd.DataFrame(cols)
    lv.index = pd.DatetimeIndex(lv.index).normalize()
    lv.index.name = "date"
    RAW.mkdir(parents=True, exist_ok=True)
    lv.to_parquet(out)
    out.with_suffix(".prov.json").write_text(json.dumps(prov, indent=1))
    return lv


def index_levels(start: str = "2001-01-01", refresh: bool = False) -> pd.DataFrame:
    """Daily closes of the benchmark indices from GS (router for MSCI, direct TREOD for S&P); cached parquet."""
    out = RAW / "treod_index_levels.parquet"
    if out.exists() and not refresh:
        return pd.read_parquet(out)
    from qmim.data import alt
    cols, prov = {}, {}
    sr = _router()
    for sid, name in ROUTER_IDS.items():
        s = sr.fetch_series(sid, start, allow_lseg=False, client="qmim-research")
        cols[name] = s
        prov[name] = {"vendor": "GS Marquee via source_router", "series_id": sid, "dataset": "TREOD",
                      "field": "closePrice", **{k: str(v) for k, v in s.attrs.items()}}
    gs = alt.marquee()
    df = gs.query("TREOD", {"assetId": DIRECT}, start)
    nreq = len(pd.date_range(start, pd.Timestamp.today(), freq="365D"))
    for aid in DIRECT:
        name = ASSETS[aid][1]
        s = df[df["assetId"] == aid].set_index("date")["closePrice"].astype(float).sort_index()
        cols[name] = s[~s.index.duplicated(keep="last")]
        prov[name] = {"vendor": "GS Marquee", "dataset": "TREOD", "assetId": aid, "bbid": ASSETS[aid][0],
                      "field": "closePrice", "requests": nreq, "rows": int(s.notna().sum()),
                      "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lv = pd.DataFrame(cols)
    lv.index = pd.DatetimeIndex(lv.index).normalize()
    lv.index.name = "date"
    RAW.mkdir(parents=True, exist_ok=True)
    lv.to_parquet(out)
    out.with_suffix(".prov.json").write_text(json.dumps(prov, indent=1))
    return lv
