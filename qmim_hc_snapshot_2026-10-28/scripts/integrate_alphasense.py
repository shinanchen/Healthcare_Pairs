"""Fold the AlphaSense A1-A8 pack into the data layer (run after build_data.py; public pulls only, no LSEG).

1. ingest the pack (data/incoming/alphasense/ -> data/processed/alphasense/), event calendar split by date status,
   A3 pair candidates mapped to our ids (candidates only, not validated);
2. non-US HC large caps + XDWH lines: Yahoo symbols verified by Yahoo search, prices, USD returns (JPM FX),
   Roche ROG -> ROP correction;
3. benchmark proxy: XDWH.L tracking vs MSCI World HC NR, dollar ADV, comparators XLV / IXJ;
4. survivorship: A2 corporate actions vs the security master, delisted + spin-off register, constituent-history
   approximation diagnostics;
5. A5 fill (dollar ADV, market cap, float, short interest: public snapshot) and A8 vendor-vs-vendor cross-checks.

Outputs: data/processed/{intl_*, event_calendar, pair_candidates_alphasense}.parquet, outputs/data/*.csv.
"""

from __future__ import annotations

import io
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from qmim import DATA, ROOT, config  # noqa: E402
from qmim.data import alphasense as AS  # noqa: E402
from qmim.data import intl  # noqa: E402
from qmim.models import ff  # noqa: E402

OUT = ROOT / "outputs" / "data"
PROC = DATA / "processed"
A8_DATES = ["2020-03-23", "2022-12-30", "2024-06-28", "2025-12-31", "2026-09-30"]
A8_STOCKS = {"LLY": "LLY", "NVO": "NVO", "UNH": "UNH", "JNJ": "JNJ", "MRK": "MRK", "ABBV": "ABBV", "AZN": "AZN",
             "Roche (ROP.SW)": "ROP.SW", "NOVN.SW": "NOVN.SW", "TMO": "TMO"}
ALIASES = {"NOVO B.DK": "NOVO-B.CO", "NOVOb.CO": "NOVO-B.CO", "NOVOb.CO/NVO": "NOVO-B.CO", "ROP.CH": "ROP.SW",
           "ROG.S": "ROP.SW", "NOVN.CH": "NOVN.SW", "NOVN.S": "NOVN.SW", "GSK.GB": "GSK.L", "AZN.GB": "AZN.L",
           "FME.DE": "FME.DE", "SHL.DE": "SHL.DE"}


def say(*a):
    print(*a, flush=True)


master = pd.read_parquet(PROC / "security_master.parquet")
ret = pd.read_parquet(PROC / "ret_daily.parquet")
bench = pd.read_parquet(PROC / "benchmark_returns_daily.parquet")
OUT.mkdir(parents=True, exist_ok=True)

# 1. AlphaSense pack
status = AS.ingest(master)
(OUT / "alphasense_ingest_status.json").write_text(json.dumps(status, indent=1, default=str))
ASP = PROC / "alphasense"
a4 = pd.read_parquet(ASP / "A4_event_calendar.parquet")
cal = AS.event_calendar(a4)
evc = pd.concat(cal.values(), ignore_index=True).assign(pack_part="A4")
a13f = ASP / "A13_primary_event_calendar.parquet"
if a13f.exists():
    a13 = pd.read_parquet(a13f)
    a13 = a13.assign(date_status=AS.a13_status(a13), pack_part="A13",
                     expected_or_actual=a13["confirmed_or_estimated"]).drop(columns=["confirmed_or_estimated"])
    evc = pd.concat([evc, a13], ignore_index=True)
    loe = pd.read_parquet(ASP / "A13_patent_exclusivity_register.parquet")
    loe = loe.assign(date_status=AS.a13_status(loe),
                     ticker_norm=loe["ticker"].map(lambda t: ALIASES.get(t, t) if isinstance(t, str) else t))
    loe.to_parquet(PROC / "loe_register.parquet")
evc["ticker_norm"] = evc["ticker"].map(lambda t: ALIASES.get(t, t) if isinstance(t, str) else t)
evc.to_parquet(PROC / "event_calendar.parquet")
say("events", evc.groupby(["pack_part", "date_status"]).size().to_dict())

ymap = master.dropna(subset=["yahoo"]).drop_duplicates("yahoo").set_index("yahoo")["id"]
a3 = pd.read_parquet(ASP / "A3_pair_candidates.parquet")
for leg in ("leg_a", "leg_b"):
    a3[f"{leg}_symbol"] = a3[leg].map(lambda t: ALIASES.get(t, t) if isinstance(t, str) else t)
    a3[f"{leg}_id"] = a3[f"{leg}_symbol"].map(ymap)
a3["status"] = "candidate (AlphaSense economic link; not statistically validated)"
a3.to_parquet(PROC / "pair_candidates_alphasense.parquet")
a3[["leg_a", "leg_b", "leg_a_id", "leg_b_id", "leg_a_symbol", "leg_b_symbol", "structural_break", "break_date",
    "break_date_raw", "still_valid_pair", "confidence", "status", "cited_document"]].to_csv(
    OUT / "pair_candidates_alphasense.csv", index=False)

# 2. non-US names and ETF lines (public, verified symbols)
sym = intl.verify_symbols()
intl.RAW.mkdir(parents=True, exist_ok=True)
sym.to_parquet(intl.RAW / "symbols.parquet")
symbols = sorted(set(sym["symbol"].dropna()) | {"ROG.SW"})  # ROG.SW: legacy symbol of the Roche correction
prov = intl.pull(symbols)
adj = pd.read_parquet(intl.RAW / "adj_close.parquet")
adj, checks = intl.apply_corrections(adj)
pd.DataFrame(intl.CORRECTIONS).to_csv(ROOT / "docs" / "security_history_corrections.csv", index=False)
pd.DataFrame(checks).to_csv(OUT / "security_history_corrections_check.csv", index=False)
say("roche", checks)
if {"ROP.SW", "RO.SW"} <= set(adj.columns):  # is the provider's ROP history the non-voting class, not the bearer?
    pre = adj.loc[:"2026-03-16", ["ROP.SW", "RO.SW"]].dropna()
    cls = {"check": "ROP.SW pre-2026-03-17 history vs RO.SW (bearer)", "days": len(pre),
           "median_ratio_ROP_over_RO": float((pre["ROP.SW"] / pre["RO.SW"]).median()),
           "share_days_identical": float(((pre["ROP.SW"] / pre["RO.SW"] - 1).abs() < 1e-6).mean()),
           "daily_ret_corr": float(pre.pct_change().corr().iloc[0, 1])}
    (OUT / "roche_class_check.json").write_text(json.dumps(cls, indent=1))
    say("roche class", cls)
if "GSK" in symbols and ("GSK" not in adj or adj["GSK"].dropna().empty):
    w2, _, _ = intl.yahoo.download(["GSK"], start="2000-01-01")
    for k, wdf in w2.items():
        f = intl.RAW / f"{k}.parquet"
        base = pd.read_parquet(f)
        base = base.drop(columns=[c for c in wdf.columns if c in base]).join(wdf, how="outer")
        base.to_parquet(f)
    adj["GSK"] = w2["adj_close"]["GSK"].reindex(adj.index) if "GSK" in w2.get("adj_close", {}) else np.nan
adj = adj.drop(columns=[c for c in ("ROG.SW",) if c in adj])
usd = intl.usd_returns(adj)
usd = usd.where(usd >= config.get("universe.min_valid_return"))
usd.to_parquet(PROC / "intl_ret_daily_usd.parquet")
close = pd.read_parquet(intl.RAW / "close.parquet")
vol = pd.read_parquet(intl.RAW / "volume.parquet")
fx = intl.fx_usd_per_unit()
fxa = lambda s: fx[intl.ccy_of(s)].reindex(close.index.union(fx.index)).ffill(limit=3).reindex(close.index)  # noqa: E731
dv = pd.DataFrame({s: close[s] * vol[s] * fxa(s) for s in close.columns if s in vol})
dv.to_parquet(PROC / "intl_dollar_volume_daily.parquet")
im = sym.assign(currency=sym["symbol"].map(intl.ccy_of), first=sym["symbol"].map(lambda s: adj[s].first_valid_index() if s in adj else None),
                last=sym["symbol"].map(lambda s: adj[s].last_valid_index() if s in adj else None))
im.to_parquet(PROC / "intl_master.parquet")
im.to_csv(OUT / "intl_master.csv", index=False)
say("intl symbols", len(sym), "pulled", adj.shape, "failed", prov["failed"])

# 3. benchmark proxy tracking + ADV
bm_ref = bench["MSCI_World_HC_NR"].dropna()
prox = {"XDWH.L": usd.get("XDWH.L"), "XDWH.DE": usd.get("XDWH.DE"), "IXJ": bench.get("IXJ"), "XLV": bench.get("XLV")}
rows = []
for k, r in prox.items():
    if r is None or r.dropna().empty:
        continue
    r = r.dropna()
    m = ff.to_monthly(r)
    bm = ff.to_monthly(bm_ref)
    x = pd.concat([m, bm], axis=1, keys=["p", "b"]).dropna()
    for per, xs in [("full", x), ("last_36m", x.tail(36))]:
        td = xs["p"] - xs["b"]
        rows.append({"proxy": k, "period": per, "start": xs.index.min().date(), "end": xs.index.max().date(),
                     "months": len(xs), "corr_monthly": xs["p"].corr(xs["b"]),
                     "te_ann_pct": 100 * td.std() * np.sqrt(12), "td_ann_pct": 100 * td.mean() * 12,
                     "beta": np.polyfit(xs["b"], xs["p"], 1)[0]})
trk = pd.DataFrame(rows)
yr = []
for k in ("XDWH.L", "IXJ", "XLV"):
    r = prox.get(k)
    if r is None:
        continue
    j = pd.concat([r, bm_ref], axis=1, keys=["p", "b"]).dropna()
    for y, g in j.groupby(j.index.year):
        if len(g) > 200:
            yr.append({"proxy": k, "year": y, "proxy_ret_pct": 100 * ((1 + g["p"]).prod() - 1),
                       "msci_world_hc_nr_ret_pct": 100 * ((1 + g["b"]).prod() - 1)})
yr = pd.DataFrame(yr)
yr["tracking_diff_pct"] = yr["proxy_ret_pct"] - yr["msci_world_hc_nr_ret_pct"]
liq = []
us_dv = pd.read_parquet(PROC / "dollar_volume_daily.parquet") if (PROC / "dollar_volume_daily.parquet").exists() else pd.DataFrame()
ycl = pd.read_parquet(DATA / "raw_public" / "yahoo" / "close.parquet")
yvo = pd.read_parquet(DATA / "raw_public" / "yahoo" / "volume.parquet")
for k in ("XDWH.L", "XDWH.DE", "IXJ", "XLV"):
    d = dv[k] if k in dv else (ycl[k] * yvo[k] if k in ycl and k in yvo else None)
    if d is None:
        continue
    d = d.dropna()
    liq.append({"proxy": k, "adv_usd_mn_63d_median": d.tail(63).median() / 1e6, "adv_usd_mn_252d_median": d.tail(252).median() / 1e6,
                "zero_volume_days_252d": int((d.tail(252) == 0).sum()), "last": d.index.max().date()})
trk.to_csv(OUT / "benchmark_proxy_tracking.csv", index=False)
yr.to_csv(OUT / "benchmark_proxy_tracking_by_year.csv", index=False)
pd.DataFrame(liq).to_csv(OUT / "benchmark_proxy_liquidity.csv", index=False)
say(trk.round(3).to_string(index=False)); say(pd.DataFrame(liq).round(2).to_string(index=False))

# 4. survivorship
a2 = pd.read_parquet(ASP / "A2_corporate_actions.parquet")
a2["company"] = a2["company"].astype("string")
sv = AS.survivorship_check(a2[a2["cited"]], master, ret, intl_symbols=list(sym["symbol"]))
sv.to_csv(OUT / "alphasense_A2_survivorship_check.csv", index=False)
reg = master[master["status"] != "active"][["id", "name", "status", "retire_date", "hc_group", "price_source"]].copy()
reg["last_return"] = reg["id"].map(lambda i: ret[i].last_valid_index() if i in ret else None)
reg["source"] = "LSEG search (retired quotes, TRBC Healthcare)"
a2x = pd.DataFrame({"id": sv["matched_id"], "name": sv["company"], "status": "A2: " + sv["event_type"].astype(str),
                    "retire_date": sv["effective_or_last_trade_date"], "source": "AlphaSense A2 (cited)",
                    "a2_match_status": sv["status"], "a2_days_short": sv["days_short"]})
regall = pd.concat([reg, a2x], ignore_index=True)
regall["has_prices"] = regall["id"].isin(ret.columns)
regall.to_csv(OUT / "delisted_spinoff_register.csv", index=False)
cons = pd.read_parquet(DATA / "raw_licensed" / "lseg" / "_discovery" / "const_test_dMIWO0HC00NUS_now.parquet")
w = pd.to_numeric(cons["Weight percent"], errors="coerce").dropna().sort_values(ascending=False)
bw = pd.read_parquet(PROC / "benchmark_weights_monthly.parquet")
last = bw[bw["date"] == bw["date"].max()]
mc_intl = {}
try:
    info = intl.yahoo.info([s for s in sym["symbol"] if s not in ("XDWH.L", "XDWH.DE") and "." in s])
    info.to_parquet(intl.RAW / "info_snapshot.parquet")
    fxl = fx.ffill().iloc[-1]
    # Yahoo quotes London prices in pence but reports marketCap in pounds
    mc_intl = {r.ticker: r.marketCap * fxl.get(str(r.currency).replace("GBp", "GBP").replace("GBX", "GBP"), np.nan)
               for r in info.itertuples() if pd.notna(r.marketCap)}
except Exception as exc:  # noqa: BLE001
    say("info skipped", exc)
mc_intl.pop("RO.SW", None)  # Yahoo reports Roche's whole-company cap on both lines; ROP.SW carries it once
approx = pd.concat([last.set_index("id")["mcap_usd"].astype(float), pd.Series(mc_intl, dtype=float)])
approx = approx[approx > 0].sort_values(ascending=False)
apw = 100 * approx / approx.sum()
diag = {"lseg_masked_weights_now": {"n": int(len(w)), "top10_pct": round(float(w.head(10).sum()), 2), "max_pct": round(float(w.iloc[0]), 2)},
        "approx_us_core_plus_intl_now": {"n": int(len(apw)), "top10_pct": round(float(apw.head(10).sum()), 2),
                                         "max_pct": round(float(apw.iloc[0]), 2), "us_share_pct": round(float(apw[apw.index.isin(last["id"])].sum()), 1)},
        "a2_top10_2024_07_31_sum_pct": float(pd.read_parquet(ASP / "A2_historical_constituents.parquet")["weight_pct"].head(10).sum()),
        "limits": "US part is point-in-time (LSEG cap + screens); non-US part is today's large caps only (no PIT history, "
                  "survivorship-biased); LSEG constituent RICs/names are masked, only weights are visible."}
(OUT / "constituent_history_approximation.json").write_text(json.dumps(diag, indent=1, default=str))
say(json.dumps(diag, default=str)[:600])

# 5a. A5 fill: dollar ADV, market cap, float, short interest (public snapshot)
a5 = pd.read_parquet(ASP / "A5_liquidity_borrow_costs.parquet")
yt = {t: ALIASES.get(t, t) for t in a5["ticker"].dropna()}
yi = intl.yahoo._yf()
fill = []
for t, s in yt.items():
    row = {"ticker": t, "symbol": s}
    try:
        i = yi.Ticker(s).info or {}
        row.update({k: i.get(k) for k in ("currency", "marketCap", "sharesOutstanding", "floatShares", "sharesShort",
                                          "shortPercentOfFloat", "shortRatio", "dateShortInterest", "averageDailyVolume3Month")})
    except Exception as exc:  # noqa: BLE001
        row["error"] = type(exc).__name__
    sid = ymap.get(s)
    d = us_dv[sid].dropna() if sid is not None and sid in us_dv else (dv[s].dropna() if s in dv else pd.Series(dtype=float))
    row["adv_usd_mn_63d_median"] = d.tail(63).median() / 1e6 if len(d) else np.nan
    row["adv_source"] = "our panel (Yahoo/LSEG)" if sid is not None else ("Yahoo intl x JPM FX" if s in dv else None)
    row["free_float_pct"] = 100 * row["floatShares"] / row["sharesOutstanding"] if row.get("floatShares") and row.get("sharesOutstanding") else np.nan
    row["source"] = "Yahoo quote summary snapshot (public, unofficial; current only, no history)"
    fill.append(row)
fill = pd.DataFrame(fill)
if "dateShortInterest" in fill:
    fill["dateShortInterest"] = pd.to_datetime(fill["dateShortInterest"], unit="s", errors="coerce")
fill.to_csv(OUT / "A5_vendor_fill.csv", index=False)
say(fill[["ticker", "adv_usd_mn_63d_median", "free_float_pct", "shortPercentOfFloat"]].round(3).to_string(index=False))

# 5b. A8 vendor-vs-vendor cross-checks
gs = pd.read_parquet(DATA / "raw_licensed" / "marquee" / "treod_index_levels.parquet")
ls = pd.read_parquet(DATA / "raw_licensed" / "lseg" / "index_levels.parquet")


def asof(s: pd.Series, d: str):
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[s.index <= pd.Timestamp(d)]
    return (s.index[-1].date(), float(s.iloc[-1])) if len(s) else (None, np.nan)


def wide_levels(df: pd.DataFrame) -> pd.DataFrame:
    if {"date", "series", "value"} <= set(df.columns):
        df = df.pivot_table(index="date", columns="series", values="value")
    df.index = pd.DatetimeIndex(df.index)
    return df


gsw, lsw = wide_levels(gs), wide_levels(ls)
lsw.columns = [str(c) for c in lsw.columns]
lcol = {"MSCI_World_HC_PR": next((c for c in lsw if "MIWO0HC00PUS" in c), None),
        "MSCI_World_HC_NR": next((c for c in lsw if "MIWO0HC00NUS" in c), None)}


stooq_status: dict = {}


def stooq(sym: str) -> pd.Series:
    code = (sym.lower() + ".us") if "." not in sym else {"NOVN.SW": "novn.ch", "ROP.SW": "rop.ch"}.get(sym, sym.lower())
    try:
        r = requests.get(f"https://stooq.com/q/d/l/?s={code}&i=d", timeout=15)
        d = pd.read_csv(io.StringIO(r.text))
        if "Close" in d and "Date" in d:
            return d.set_index(pd.DatetimeIndex(d["Date"]))["Close"]
        stooq_status[sym] = r.text.strip()[:80]
    except Exception as exc:  # noqa: BLE001
        stooq_status[sym] = type(exc).__name__
    return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


sup = pd.read_parquet(ASP / "A8_supplemental_quote_observations.parquet")
xc = []
for d in A8_DATES:
    for nm, gcol in [("MSCI World HC price (USD)", "MSCI_World_HC_PR"), ("MSCI World HC net TR (USD)", "MSCI_World_HC_NR")]:
        gd, gv = asof(gsw[gcol], d) if gcol in gsw else (None, np.nan)
        ld_, lv = asof(lsw[lcol[gcol]], d) if lcol[gcol] else (None, np.nan)
        xc.append({"date": d, "item": nm, "vendor_a": "GS Marquee TREOD", "a_date": gd, "a_value": gv,
                   "vendor_b": "LSEG " + str(lcol[gcol]), "b_date": ld_, "b_value": lv})
stq = {}
intl_close = pd.read_parquet(intl.RAW / "close.parquet")
for nm, s in A8_STOCKS.items():
    stq[s] = stooq(s)
    src = intl_close[s] if s in intl_close else (ycl[s] if s in ycl else pd.Series(dtype=float))
    for d in A8_DATES:
        ad, av = asof(src, d)
        bd, bv = asof(stq[s], d)
        xc.append({"date": d, "item": f"{nm} close (split-adj)", "vendor_a": "Yahoo", "a_date": ad, "a_value": av,
                   "vendor_b": "Stooq", "b_date": bd, "b_value": bv})
xc = pd.DataFrame(xc)
xc["rel_diff_bp"] = 1e4 * (xc["a_value"] / xc["b_value"] - 1)
xc["agree_5bp"] = xc["rel_diff_bp"].abs() <= 5
sv8 = sup.assign(key=sup["item"].astype(str).str.split().str[0].str.upper())
SYM_OF = {f"{nm} close (split-adj)": s for nm, s in A8_STOCKS.items()}


def _sup(r):
    s = SYM_OF.get(r.item)
    if s is None:
        return np.nan
    ccy = "USD" if "." not in s else {"SW": "CHF"}.get(s.split(".")[1])
    key = s.split(".")[0]
    for v, it, dd, c in zip(sv8["value"], sv8["item"].astype(str), sv8["date"], sv8["currency"].astype(str)):
        if pd.notna(dd) and str(dd.date()) == r.date and c.upper().startswith(ccy) and re.search(rf"\b{key}\b", it.upper()):
            return v
    return np.nan


xc["alphasense_supplemental_unverified"] = [_sup(r) for r in xc.itertuples()]
xc["supp_rel_diff_bp"] = 1e4 * (xc["a_value"] / xc["alphasense_supplemental_unverified"] - 1)
xc.to_csv(OUT / "A8_vendor_crosscheck.csv", index=False)
say("stooq", stooq_status)

# 5c. MSCI factsheet statistics (A8 historical context, verified, gross TR) vs our levels (point-to-point)
fs = pd.read_parquet(ASP / "A8_historical_performance_context.parquet").dropna(subset=["value"])
lv = {"LSEG .dMIWO0HC00GUS (gross)": lsw.get(".dMIWO0HC00GUS"), "LSEG .dMIWO0HC00NUS (net)": lsw.get(".dMIWO0HC00NUS"),
      "GS TREOD MSCI_World_HC_NR (net)": gsw.get("MSCI_World_HC_NR")}
frows = []
for r in fs[fs["item"].str.contains("Health Care")].itertuples():
    end = pd.Timestamp(r.date)
    yrs = 1 if "1Y" in r.item else 5
    for lab, s in lv.items():
        if s is None:
            continue
        s = pd.to_numeric(s, errors="coerce").dropna()
        s = s[~s.index.duplicated()]
        _, e = asof(s, str(end.date()))
        _, b0 = asof(s, str((end - pd.DateOffset(years=yrs)).date()))
        if "standard deviation" in r.item:
            m = s.resample("ME").last().pct_change().loc[end - pd.DateOffset(years=yrs) + pd.Timedelta(days=1):end]
            ours = 100 * m.std() * np.sqrt(12)
        else:
            ours = 100 * ((e / b0) ** (1 / yrs) - 1)
        frows.append({"date": end.date(), "item": r.item, "factsheet_value": r.value, "factsheet_basis": r.price_or_tr,
                      "series": lab, "ours": ours, "diff_pp": ours - r.value, "cited_document": r.cited_document})
pd.DataFrame(frows).to_csv(OUT / "A8_factsheet_check.csv", index=False)
say(pd.DataFrame(frows)[["item", "series", "factsheet_value", "ours", "diff_pp"]].round(2).to_string(index=False))
say(xc.groupby("item")[["rel_diff_bp"]].agg(["count", "median", lambda s: s.abs().max()]).round(2).to_string())


# 6. A9-A14 continuation pack
def stat(s: pd.Series, end: pd.Timestamp, metric: str) -> float:
    """Factsheet-style statistic from a level series: N-year (annualised) return or N-year monthly sd, in %."""
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[~s.index.duplicated()]
    yrs = int(re.search(r"(\d+)y", metric).group(1))
    if metric.startswith("stddev"):
        m = s.resample("ME").last().pct_change().loc[end - pd.DateOffset(years=yrs) + pd.Timedelta(days=1):end]
        return 100 * m.std() * np.sqrt(12)
    return 100 * ((ratio(s, end - pd.DateOffset(years=yrs), end)) ** (1 / yrs) - 1)


def ratio(s: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> float:
    """Level ratio end / start; NaN unless the series has an observation within 7 days before both dates."""
    d1, e = asof(s, str(end.date()))
    d0, b0 = asof(s, str(start.date()))
    ok = d0 is not None and d1 is not None and (start.date() - d0).days <= 7 and (end.date() - d1).days <= 7
    return e / b0 if ok else np.nan


if (ASP / "A9_index_review_changes.parquet").exists():
    # 6a. A9 named MSCI World additions -> our ids, US screen status at the first month-end after the effective date
    uni = pd.read_parquet(PROC / "universe_monthly.parquet")
    im = pd.read_parquet(PROC / "intl_master.parquet")
    nk = lambda s: re.sub(r"[^A-Z]", "", str(s).upper().split(" ")[0])  # noqa: E731
    m_nk = master.assign(nk=master["name"].map(nk))
    im_nk = im.assign(nk=im["name"].map(nk))
    adds = []
    for tab in ("A9_index_review_changes", "A9_unresolved_review_conflict"):
        for _, e in pd.read_parquet(ASP / f"{tab}.parquet").iterrows():
            key, t, eff = nk(e["company"]), AS._txt(e.get("ticker")).upper(), e["effective_date"]
            us = m_nk[(m_nk["yahoo"].fillna("").str.upper() == t) if t else (m_nk["nk"] == key)]
            if us.empty and t:
                us = m_nk[m_nk["nk"] == key]
            ii = im_nk[im_nk["nk"] == key]
            row = {"company": e["company"], "country": e["country"], "announcement_date": e["announcement_date"],
                   "effective_date": eff, "action": e["action_add_delete"], "cited_document": e["cited_document"],
                   "pack_table": tab, "quarantined": bool(e["quarantined"]),
                   "our_id": us["id"].iloc[0] if len(us) else None,
                   "intl_symbol": ii["symbol"].iloc[0] if len(ii) else None}
            if row["our_id"] is not None and pd.notna(eff):
                u = uni[(uni["id"] == row["our_id"]) & (uni["date"] >= eff)].sort_values("date").head(1)
                if len(u):
                    row |= {"panel_month": u["date"].iloc[0].date(), "mcap_usd_bn": u["mcap_usd"].iloc[0] / 1e9,
                            "elig_core": bool(u["elig_core"].iloc[0]), "elig_wide": bool(u["elig_wide"].iloc[0])}
            row["status"] = ("QUARANTINED (source conflict; not used)" if row["quarantined"] else
                             "US: in our PIT panel" if "panel_month" in row else
                             "US: in master, not in panel at date" if row["our_id"] else
                             f"non-US: intl line {row['intl_symbol']}" if row["intl_symbol"] else
                             "not in our data (non-US small/mid cap or outside GICS 35)")
            adds.append(row)
    adds = pd.DataFrame(adds)
    adds.to_parquet(PROC / "index_additions_alphasense.parquet")
    adds.to_csv(OUT / "A9_index_additions_check.csv", index=False)
    say(adds[["company", "effective_date", "our_id", "intl_symbol", "status"]].to_string(index=False))

    # 6b. A10 verified net-USD factsheet (2024-07-31) vs GS / LSEG levels; A10 supplemental reproductions kept apart
    wl = marquee_world = None
    wf = DATA / "raw_licensed" / "marquee" / "treod_msci_world.parquet"
    if wf.exists():
        marquee_world = pd.read_parquet(wf)
    series = {"MSCI World Health Care": {"LSEG .dMIWO0HC00NUS (net)": lsw.get(".dMIWO0HC00NUS"),
                                         "GS TREOD MSCI_World_HC_NR (M1WO0HC)": gsw.get("MSCI_World_HC_NR")},
              "MSCI World": ({"GS TREOD MSCI_World_NR (NDDUWI)": marquee_world["MSCI_World_NR"],
                              "GS TREOD MSCI_World_NR_M1WO (M1WO)": marquee_world["MSCI_World_NR_M1WO"]}
                             if marquee_world is not None else {})}
    a10 = pd.read_parquet(ASP / "A10_benchmark_factsheets.parquet")
    a10s = pd.read_parquet(ASP / "A10_supplemental_benchmark_reproductions.parquet")
    chk = []
    for r in a10[a10["metric"].str.match(r"(return|stddev)_\d+y") & a10["value"].notna()].itertuples():
        for lab, s in series.get(r.item, {}).items():
            if s is None:
                continue
            ours = stat(s, pd.Timestamp(r.factsheet_date), r.metric)
            chk.append({"factsheet_date": r.factsheet_date.date(), "item": r.item, "metric": r.metric, "table": "A10 (verified)",
                        "factsheet_value": r.value, "series": lab, "ours": ours, "diff_pp": ours - r.value,
                        "cited_document": r.cited_document})
    for r in a10s[a10s["metric"].eq("calendar_year_return_net_usd") & a10s["value"].notna()].itertuples():
        yr = re.search(r"(20\d\d)\b", str(r.item))
        name = "MSCI World Health Care" if "Health Care" in str(r.item) else "MSCI World"
        if not yr:
            continue
        y = int(yr.group(1))
        for lab, s in series.get(name, {}).items():
            ours = 100 * (ratio(pd.to_numeric(s, errors="coerce").dropna(), pd.Timestamp(f"{y - 1}-12-31"),
                                pd.Timestamp(f"{y}-12-31")) - 1)
            chk.append({"factsheet_date": r.factsheet_date.date(), "item": f"{name} {y}", "metric": r.metric,
                        "table": "A10 supplemental (unverified)", "factsheet_value": r.value, "series": lab,
                        "ours": ours, "diff_pp": ours - r.value, "cited_document": r.cited_document})
    chk = pd.DataFrame(chk).drop_duplicates(["item", "metric", "series", "factsheet_value"])
    chk.to_csv(OUT / "A10_factsheet_check.csv", index=False)
    say(chk.groupby(["table", "item"])["diff_pp"].agg(["count", lambda x: x.abs().max()]).round(3).to_string())

    # 6c. composition at 2024-07-31: A10 factsheet vs our approximation (US PIT core caps + intl caps rolled back
    #     with USD price, constant shares; full company caps, not free-float adjusted)
    asof_d = pd.Timestamp("2024-07-31")
    us = bw[bw["date"] == bw.loc[bw["date"] <= asof_d, "date"].max()].set_index("id")
    cl = pd.read_parquet(intl.RAW / "close.parquet")
    fxu = fx.ffill()
    ccy = im.set_index("symbol")["currency"]

    def usd_close(sym: str, d) -> float:
        c = str(ccy.get(sym, ""))
        f = fxu[c.replace("GBp", "GBP").replace("GBX", "GBP")] if c not in ("USD", "") else pd.Series(1.0, index=fxu.index)
        px = cl[sym].dropna()
        p = px.loc[:d].iloc[-1] / (100 if c in ("GBp", "GBX") else 1)
        return p * f.loc[:d].iloc[-1]

    mc_then = {}
    for s_, mc in mc_intl.items():
        try:
            mc_then[s_] = mc * usd_close(s_, asof_d) / usd_close(s_, cl.index.max())
        except (KeyError, IndexError):
            continue
    country = {".CO": "Denmark", ".SW": "Switzerland", ".L": "United Kingdom", ".T": "Japan", ".PA": "France",
               ".DE": "Germany", ".BR": "Belgium", ".AX": "Australia", ".MC": "Spain"}
    ap = pd.concat([us["mcap_usd"].astype(float).rename(lambda i: i), pd.Series(mc_then, dtype=float)])
    ap = ap[ap > 0]
    apw = (100 * ap / ap.sum()).sort_values(ascending=False)
    ctry = pd.Series({i: ("United States" if i in us.index else next((v for k, v in country.items() if i.endswith(k)), "Other"))
                      for i in apw.index})
    cw = apw.groupby(ctry).sum()
    names = pd.concat([us["name"], im.set_index("symbol")["name"]])
    comp = []
    for r in a10[(a10["factsheet_date"] == asof_d) & a10["value"].notna() & (a10["item"] != "MSCI World") &
                 a10["metric"].isin(["country_weight_pct", "top10_weight_pct", "constituent_count"])].itertuples():
        if r.metric == "country_weight_pct":
            ours = (cw.get(r.item, np.nan) if r.item != "Other" else
                    cw[~cw.index.isin(["United States", "Switzerland", "Denmark", "United Kingdom", "Japan"])].sum())
        elif r.metric == "constituent_count":
            ours = float(len(apw))
        else:
            k = nk(r.item.replace("LILLY (ELI)", "ELI LILLY").replace("ROCHE HOLDING GENUSS", "ROCHE"))
            hit = [i for i in apw.index if nk(names.get(i, "")) == k]
            ours = float(apw[hit].max()) if hit else np.nan
        comp.append({"date": asof_d.date(), "metric": r.metric, "item": r.item, "factsheet_value": r.value, "ours": ours,
                     "diff_pp": ours - r.value, "cited_document": r.cited_document})
    comp = pd.DataFrame(comp)
    comp.to_csv(OUT / "A10_composition_vs_approximation.csv", index=False)
    say(comp[["metric", "item", "factsheet_value", "ours"]].round(2).to_string(index=False))
    diag["approx_2024_07_31_vs_A10_factsheet"] = {
        "n_ours": int(len(apw)), "n_factsheet": int(a10.loc[a10["metric"] == "constituent_count", "value"].dropna().iloc[0]),
        "us_share_ours_pct": round(float(cw.get("United States", 0)), 2), "us_share_factsheet_pct": 70.99,
        "top10_abs_diff_pp_median": round(float(comp.loc[comp["metric"] == "top10_weight_pct", "diff_pp"].abs().median()), 2),
        "method": "US: core-eligible PIT names, LSEG cap at the month-end; non-US: today's Yahoo cap x (USD price then / now)",
        "limits": "full company caps (MSCI uses free-float caps); non-US list is today's large caps only; deletions "
                  "between then and now are missing for non-US names"}
    diag["a9_named_additions"] = adds["status"].value_counts().to_dict()
    diag["delisted_us_backfill"] = {"names_in_master": int((master["status"] != "active").sum()),
                                    "with_lseg_prices": int((master["price_source"] == "lseg").sum())}
    (OUT / "constituent_history_approximation.json").write_text(json.dumps(diag, indent=1, default=str))

    # 6d. A11 XDWH: reported NAV vs the London USD-line close; fee vs our measured tracking difference
    a11 = pd.read_parquet(ASP / "A11_xdwh_terms.parquet").set_index("item")
    nav_txt = str(a11.loc["NAV per share (reported)", "value"])
    nav = AS.first_number(nav_txt.split("USD")[-1])
    nav_d = AS.first_date(nav_txt)
    px = cl["XDWH.L"].dropna()
    xrows = [{"item": "NAV per share (USD) vs XDWH.L close", "date": nav_d.date(), "alphasense": nav,
              "ours": float(px.loc[:nav_d].iloc[-1]), "note": "Yahoo XDWH.L close; difference = premium / discount + timing"}]
    xrows[0]["diff_bp"] = 1e4 * (xrows[0]["ours"] / nav - 1)
    fee = AS.first_number(str(a11.loc["Fee", "value"]))
    xrows.append({"item": "All-in fee (% p.a.) vs measured TD of XDWH.L vs MSCI World HC NR", "alphasense": fee,
                  "ours": None, "note": "see benchmark_proxy_tracking.csv; issuer TD / TE NOT FOUND in A11"})
    pd.DataFrame(xrows).to_csv(OUT / "A11_xdwh_check.csv", index=False)
    say(pd.DataFrame(xrows).to_string(index=False))
    a13c = evc[evc["pack_part"] == "A13"]
    say("A13 events", a13c["date_status"].value_counts().to_dict(), "LOE register", len(loe))
say("done")
