"""US health care universe: security master, daily returns / prices / dollar volume, point-in-time month-end panel.

Primary sources (licensed, LSEG, cached by ``qmim.data.lseg_hc``):
- active US primary listings classified GICS sector 35 with market cap >= $300m today (LSEG search, GICS 8-digit);
- retired US ordinary shares classified TRBC Healthcare (LSEG search) whose year-end market cap ever reached $2bn;
- point-in-time company market cap at calendar-quarter ends (``TR.CompanyMarketCap``, USD);
- daily total return / close / volume / market cap for retired names (LSEG; partial until the backfill finishes).
Public fill / fallback: Yahoo Finance daily prices for active names (validated against LSEG on a sample).

Point-in-time rules: market cap on date t = shares implied by the latest LSEG quarter-end market cap dated <= t
times the unadjusted close on t; classification is today's GICS (history checked on 2008 / 2016 snapshots) or,
for retired names without GICS, LSEG TRBC mapped to the GICS industry; eligibility uses ``pit.eligible``.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from qmim import DATA
from qmim import config
from qmim.data import lseg_hc as L
from qmim.data import yahoo
from qmim.universe.pit import eligible

PROC = DATA / "processed"
PUB = DATA / "raw_public" / "yahoo"
GROUP = {"Pharmaceuticals": "pharma", "Biotechnology": "biotech", "Health Care Equipment & Supplies": "medtech",
         "Health Care Providers & Services": "services", "Life Sciences Tools & Services": "tools",
         "Health Care Technology": "hctech"}
TRBC_TO_GICS_INDUSTRY = {
    "Pharmaceuticals": "Pharmaceuticals",
    "Biotechnology & Medical Research": "Biotechnology",
    "Medical Equipment, Supplies & Distribution": "Health Care Equipment & Supplies",
    "Healthcare Facilities & Services": "Health Care Providers & Services",
    "Healthcare Providers & Services": "Health Care Providers & Services",
}
SCREENS = {k: {f: float(x) for f, x in v.items()} for k, v in config.get("universe.screens").items()}
BENCH_ETFS = {
    "XLV": "SPDR Health Care Select Sector (S&P 500 HC), USD, from 1998",
    "IXJ": "iShares Global Healthcare (S&P Global 1200 HC), USD, from 2001",
    "IYH": "iShares US Healthcare, USD, from 2000",
    "VHT": "Vanguard Health Care (MSCI US IMI HC 25/50), USD, from 2004",
    "XDWH.L": "Xtrackers MSCI World Health Care UCITS 1C, LSE, USD (fund launched 2016; earlier Yahoo history unverified)",
    "HLTW.L": "Amundi MSCI World Health Care UCITS USD Acc, LSE, USD",
    "WHEA.L": "SPDR MSCI World Health Care UCITS, LSE, USD",
    "IBB": "iShares Biotechnology", "XBI": "SPDR S&P Biotech (equal weight)", "PPH": "VanEck Pharmaceutical",
    "IHI": "iShares US Medical Devices", "IHF": "iShares US Healthcare Providers",
    "SPY": "SPDR S&P 500", "URTH": "iShares MSCI World",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _concat_parts(prefix: str) -> pd.DataFrame:
    parts = sorted(L.RAW.glob(f"{prefix}_part*.parquet"))
    return pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True) if parts else pd.DataFrame()


def yahoo_symbol(ticker: str) -> str:
    return str(ticker).strip().replace(".", "-").replace("/", "-")


def security_master() -> pd.DataFrame:
    """One row per security id (LSEG RIC) with identifiers, classification and status."""
    act = L.cached("search_us_hc_active")
    act = act[act["GicsCode"].map(L.gics_code) != ""].copy()
    act["gics8"] = act["GicsCode"].map(L.gics_code)
    act = act.assign(status="active", class_source="LSEG GICS (current)", retire_date=pd.NaT,
                     yahoo=act["TickerSymbol"].map(yahoo_symbol))
    uni = set(pd.read_parquet(L.RAW / "mcap_universe_rics.parquet")["ric"])
    dc = L.cached("dead_companies")
    dc = dc[dc["RIC"].isin(uni)].copy()
    g = L.cached("gics_dead")
    g = g.rename(columns={g.columns[0]: "RIC"}).set_index("RIC") if g is not None else pd.DataFrame()
    gcode = g.iloc[:, 1].astype("string").fillna("") if len(g) else pd.Series(dtype="string")
    trbc = g.iloc[:, 3].astype("string") if len(g) else pd.Series(dtype="string")
    dc["gics8"] = dc["RIC"].map(gcode).fillna("").astype(str).str.extract(r"(35\d{6})", expand=False).fillna("")
    dc["trbc_industry"] = dc["RIC"].map(trbc)
    dc["class_source"] = np.where(dc["gics8"] != "", "LSEG GICS (last known)", "LSEG TRBC mapped to GICS industry")
    dc = dc.assign(status="delisted", retire_date=dc["RetireDate"], yahoo=None)
    cols = ["RIC", "DTSubjectName", "status", "gics8", "class_source", "retire_date", "CUSIP", "ISIN", "yahoo",
            "ExchangeName"]
    m = pd.concat([act[[c for c in cols if c in act]], dc[[c for c in cols + ["trbc_industry"] if c in dc]]],
                  ignore_index=True)
    m["gics_industry"] = m["gics8"].map(lambda c: L.GICS35.get(c, (None, None))[0])
    m["gics_sub_industry"] = m["gics8"].map(lambda c: L.GICS35.get(c, (None, None))[1])
    miss = m["gics_industry"].isna()
    m.loc[miss, "gics_industry"] = m.loc[miss, "trbc_industry"].map(TRBC_TO_GICS_INDUSTRY).fillna("Unclassified")
    m["hc_group"] = m["gics_industry"].map(GROUP).fillna("unclassified")
    m = m.rename(columns={"RIC": "id", "DTSubjectName": "name", "CUSIP": "cusip", "ISIN": "isin",
                          "ExchangeName": "exchange"})
    for y in ("2008", "2016"):
        h = L.cached(f"gics_active_{y}")
        if h is not None:
            h = h.rename(columns={h.columns[0]: "id"}).set_index("id").iloc[:, 0].astype("string")
            m[f"gics8_{y}"] = m["id"].map(h).str.extract(r"(\d{8})", expand=False)
    return m.drop_duplicates("id").reset_index(drop=True)


def pull_yahoo(tickers: list[str], start: str = config.get("dates.pull_start"), force: bool = False) -> dict:
    """Yahoo daily history for actives + benchmark ETFs (public; cached under data/raw_public/yahoo/)."""
    PUB.mkdir(parents=True, exist_ok=True)
    if not force and (PUB / "adj_close.parquet").exists():
        return json.loads((PUB / "pull.prov.json").read_text())
    wide, ev, failed = yahoo.download(sorted(set(tickers)), start=start)
    for k, df in wide.items():
        df.to_parquet(PUB / f"{k}.parquet")
    ev.to_parquet(PUB / "events.parquet")
    prov = {"vendor": "Yahoo Finance via yfinance", "version": __import__("yfinance").__version__,
            "pulled_at": _now(), "start": start, "requested": len(set(tickers)),
            "returned": int(wide["adj_close"].shape[1]), "failed": failed,
            "fields": ["Close (split-adj)", "Adj Close (split+div adj)", "Volume (split-adj)", "Dividends",
                       "Stock Splits"]}
    (PUB / "pull.prov.json").write_text(json.dumps(prov, indent=1))
    return prov


def _raw_close(close: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Undo Yahoo's split (and spin-off-as-split) adjustment: raw_t = close_t * prod(factors after t)."""
    raw = close.copy()
    sp = events.dropna(subset=["split"]) if "split" in events else pd.DataFrame()
    for t, grp in sp.groupby("ticker"):
        if t not in raw:
            continue
        f = pd.Series(1.0, index=raw.index)
        for d, k in zip(grp["date"], grp["split"]):
            if k and k > 0:
                f[f.index < d] *= float(k)
        raw[t] = raw[t] * f
    return raw


def daily_panels(master: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Wide daily frames keyed by security id: ret (total return), price_raw, dollar_volume, source flags."""
    adj = pd.read_parquet(PUB / "adj_close.parquet")
    close = pd.read_parquet(PUB / "close.parquet")
    vol = pd.read_parquet(PUB / "volume.parquet")
    ev = pd.read_parquet(PUB / "events.parquet")
    act = master[master["status"] == "active"].set_index("yahoo")["id"]
    act = act[act.index.isin(adj.columns)]
    ret_y = adj[act.index].pct_change(fill_method=None).rename(columns=act)
    raw_y = _raw_close(close[act.index], ev).rename(columns=act)
    dv_y = (close[act.index] * vol[act.index]).rename(columns=act)
    dead_files = sorted((L.RAW / "dead_daily").glob("*.parquet"))
    if dead_files:
        d = pd.concat([pd.read_parquet(p) for p in dead_files], ignore_index=True)
        d["date"] = pd.to_datetime(d["date"])
        d = d.drop_duplicates(["date", "ric"]).set_index(["date", "ric"])
        ret_l = (d["tr_1d_pct"] / 100.0).unstack("ric")
        raw_l = d["close"].unstack("ric")
        dv_l = (d["close"] * d["volume"]).unstack("ric")
    else:
        ret_l = raw_l = dv_l = pd.DataFrame()
    cal = adj.index[adj.notna().sum(axis=1) > 10]
    out = {}
    for k, (a, b) in {"ret": (ret_y, ret_l), "price_raw": (raw_y, raw_l), "dollar_volume": (dv_y, dv_l)}.items():
        w = pd.concat([a, b], axis=1).reindex(cal)
        out[k] = w.loc[:, ~w.columns.duplicated()].astype("float64")
    out["ret"] = out["ret"].where(out["ret"] >= config.get("universe.min_valid_return"))  # Yahoo adj-close artefacts (e.g. CBIO.O 2022-09-21: -182%)
    src = pd.Series({c: "yahoo" for c in ret_y.columns} | {c: "lseg" for c in ret_l.columns}, name="price_source")
    out["price_source"] = src.to_frame()
    return out


def mcap_daily(price_raw: pd.DataFrame) -> pd.DataFrame:
    """Daily market cap: LSEG quarter-end market cap carried forward as implied shares x unadjusted close."""
    q = _concat_parts("mcap_quarterly").dropna(subset=["mcap_usd"])
    q["date"] = pd.to_datetime(q["date"])
    q = q[q["ric"].isin(price_raw.columns)]
    qw = q.pivot_table(index="date", columns="ric", values="mcap_usd", aggfunc="last")
    px_q = price_raw.reindex(columns=qw.columns).reindex(qw.index, method="ffill")
    shares = (qw / px_q).replace([np.inf, -np.inf], np.nan)
    full = price_raw.index.union(shares.index)
    shares_d = shares.reindex(full).ffill().reindex(price_raw.index)
    obs = pd.DataFrame(np.where(shares.notna(), shares.index.values.astype("int64")[:, None], np.nan),
                       index=shares.index, columns=shares.columns)
    last = obs.reindex(full).ffill().reindex(price_raw.index)
    age_days = (price_raw.index.values.astype("int64")[:, None] - last.to_numpy()) / 8.64e13
    mc = shares_d * price_raw.reindex(columns=shares_d.columns)
    return mc.where(age_days <= config.get("universe.mcap_max_age_days"))


def month_end_panel(panels: dict, mcap: pd.DataFrame, master: pd.DataFrame, adv_window: int = config.get("universe.adv_window_days")) -> pd.DataFrame:
    """Long month-end panel (date, id, mcap_usd, price, adv_usd, ret_obs_252, industry, flags)."""
    idx = panels["ret"].index
    me = pd.DatetimeIndex(idx.to_series().groupby(idx.to_period("M")).max().values)
    adv = panels["dollar_volume"].rolling(adv_window, min_periods=int(adv_window * 0.8)).median()
    nobs = panels["ret"].notna().rolling(252, min_periods=1).sum()
    px = panels["price_raw"].ffill(limit=5)
    parts = {"price": px.reindex(me), "adv_usd": adv.reindex(me), "mcap_usd": mcap.reindex(me),
             "ret_obs_252": nobs.reindex(me)}
    long = pd.concat({k: v.stack() for k, v in parts.items()}, axis=1).rename_axis(["date", "id"]).reset_index()
    info = master.set_index("id")[["gics_industry", "gics_sub_industry", "hc_group", "status"]]
    long = long.join(info, on="id")
    return long


def eligibility(panel: pd.DataFrame, master: pd.DataFrame) -> pd.DataFrame:
    """Apply the core / wide screens through ``pit.eligible`` (membership = listed and classified HC)."""
    members = master[["id", "gics_industry"]].rename(columns={"gics_industry": "industry"})
    members = members.assign(date=pd.Timestamp("1990-01-01"), in_index=True)
    market = panel[["date", "id", "mcap_usd", "price", "adv_usd"]].dropna(subset=["mcap_usd", "price"])
    dates = pd.DatetimeIndex(sorted(panel["date"].unique()))
    out = panel.copy()
    for name, s in SCREENS.items():
        e = eligible(members, market, dates, min_mcap=s["min_mcap"], min_price=s["min_price"],
                     min_adv=s["min_adv"], stale_days=0)
        key = set(zip(e["asof_date"], e["id"]))
        out[f"elig_{name}"] = [(d, i) in key for d, i in zip(out["date"], out["id"])]
    return out


def write(name: str, df: pd.DataFrame, prov: dict) -> None:
    PROC.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PROC / f"{name}.parquet")
    (PROC / f"{name}.prov.json").write_text(json.dumps({"dataset": name, "written_at": _now(), "rows": int(len(df)),
                                                       **prov}, indent=1, default=str))


def safe_id(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", s)


def yearend_summary(panel: pd.DataFrame) -> pd.DataFrame:
    """Eligible names, group counts, within-group pairs and liquidity per screen at each year end."""
    ye = panel[panel["date"].dt.month == 12]
    rows = []
    for d, g in ye.groupby("date"):
        for scr in SCREENS:
            e = g[g[f"elig_{scr}"]]
            n_by = e["hc_group"].value_counts()
            rows.append({"date": d.date(), "screen": scr, "n_eligible": len(e),
                         "n_delisted_later": int((e["status"] == "delisted").sum()),
                         **{f"n_{k}": int(n_by.get(k, 0)) for k in ["pharma", "biotech", "medtech", "services", "tools", "hctech", "unclassified"]},
                         "within_group_pairs": int(sum(n * (n - 1) / 2 for n in n_by.values)),
                         "median_mcap_bn": round(e["mcap_usd"].median() / 1e9, 2) if len(e) else np.nan,
                         "adv_p10_mm": round(e["adv_usd"].quantile(0.1) / 1e6, 1) if len(e) else np.nan,
                         "adv_median_mm": round(e["adv_usd"].median() / 1e6, 1) if len(e) else np.nan,
                         "adv_sum_bn": round(e["adv_usd"].sum() / 1e9, 2) if len(e) else np.nan})
    return pd.DataFrame(rows)
