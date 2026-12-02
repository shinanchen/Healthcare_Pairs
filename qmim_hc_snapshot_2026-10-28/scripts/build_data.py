"""Build the health care data layer end to end (cached; re-runs only what is missing).

    python scripts/build_data.py                  # use caches; vendor pulls only where nothing is cached
    python scripts/build_data.py --lseg           # also run LSEG steps that are not cached yet (budget-aware)
    python scripts/build_data.py --refresh-yahoo --refresh-rates
    python scripts/build_data.py --public-only    # teammates without vendor access (Yahoo + FRED + French)

Steps: Ken French files -> rates -> [LSEG] -> Yahoo -> security master, daily panels, PIT month-end universe ->
benchmarks + cross-validation -> data-quality report -> manifest. Outputs: data/processed/ (local, derived from
licensed data, do not share raw), outputs/data/ (summary statistics, shareable), data/MANIFEST.{json,md}.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from qmim import DATA, ROOT, config  # noqa: E402
from qmim.data import benchmarks as BM  # noqa: E402
from qmim.data import french, manifest, quality, rates  # noqa: E402
from qmim.universe import build as B  # noqa: E402

OUT = ROOT / "outputs" / "data"
ap = argparse.ArgumentParser()
ap.add_argument("--lseg", action="store_true", help="run uncached LSEG steps (governor client qmim-research)")
ap.add_argument("--lseg-cap", type=int, default=290, help="stop LSEG work at this many units used today")
ap.add_argument("--refresh-yahoo", action="store_true")
ap.add_argument("--refresh-rates", action="store_true", help="re-pull JPM DataQuery funding rates")
ap.add_argument("--refresh-french", action="store_true")
ap.add_argument("--refresh-gs", action="store_true", help="re-pull GS Marquee TREOD index levels")
ap.add_argument("--public-only", action="store_true")
args = ap.parse_args()
OUT.mkdir(parents=True, exist_ok=True)
log: dict = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"), "args": vars(args)}


def say(*a):
    print(*a, flush=True)


# 1. Ken French
if args.refresh_french or not (DATA / "french" / "us_ff5_m.parquet").exists():
    for k in french.ALL_FILES:
        french.fetch(k)
say("french ok")

# 2. rates
if args.refresh_rates and not args.public_only:
    rates.pull_dataquery()
    rates.pull_fx()
rt, rprov = rates.build(use_vendor=not args.public_only, refresh_public=args.refresh_rates)
B.write("rates_daily", rt, {"series": rprov})
rchk = rates.cross_check(rt)
(OUT / "rates_cross_check.json").write_text(json.dumps(rchk, indent=1))
say("rates", rt.shape, rchk)

# 3a. GS Marquee index levels (benchmark + futures underlyings; MSCI via the source router)
if not args.public_only and (args.refresh_gs or not (DATA / "raw_licensed" / "marquee" / "treod_index_levels.parquet").exists()):
    from qmim.data import marquee
    marquee.index_levels(refresh=True)
    marquee.implied_vol(refresh=True)
    say("gs index levels refreshed")

# 3. LSEG (optional)
have_lseg = (B.L.RAW / "search_us_hc_active.parquet").exists() and not args.public_only
if args.lseg and not args.public_only:
    from qmim.data import lseg
    left = lambda: args.lseg_cap - lseg.used()  # noqa: E731
    B.L.index_history()
    if left() > 20:
        q = pd.read_parquet(B.L.RAW / "dead_daily_queue.parquet")
        B.L.daily_tr(q["ric"].tolist(), "dead_daily", dict(zip(q["ric"], q["start"])),
                     dict(zip(q["ric"], q["end"])), budget_left=left)
    say("lseg used today", lseg.used())

# 4-5. universe
if have_lseg:
    master = B.security_master()
else:
    sys.exit("No LSEG cache: without vendor access use the shared snapshot instead "
             "(python -m qmim.reproduce --from-snapshot <snapshot dir>; see REPRODUCE.md).")
tickers = master.loc[master["status"] == "active", "yahoo"].dropna().tolist() + list(B.BENCH_ETFS)
yprov = B.pull_yahoo(tickers, force=args.refresh_yahoo)
panels = B.daily_panels(master)
mcap = B.mcap_daily(panels["price_raw"])
master = master.join(panels["price_source"], on="id")
master["price_source"] = master["price_source"].fillna("none (LSEG backfill pending)")
B.write("security_master", master, {"sources": ["LSEG search (GICS/TRBC, identifiers)", "LSEG get_data GICS"]})
master.to_csv(DATA / "processed" / "security_master.csv", index=False)
for k in ("ret", "price_raw", "dollar_volume"):
    B.write(f"{k}_daily", panels[k], {"source": "Yahoo (active) + LSEG (delisted)", "ids": "security_master.id"})
B.write("mcap_daily", mcap, {"source": "LSEG TR.CompanyMarketCap quarter-end x unadjusted close", "max_age_days": config.get("universe.mcap_max_age_days")})
panel = B.month_end_panel(panels, mcap, master)
panel = B.eligibility(panel, master)
B.write("universe_monthly", panel, {"screens": B.SCREENS, "adv": "63-day median dollar volume",
                                    "mcap": "LSEG quarter-end, drifted with unadjusted price, <=120 days old"})
say("universe panel", panel.shape)

# universe summary + liquidity budget table (year-ends)
summ = B.yearend_summary(panel)
summ.to_csv(OUT / "universe_summary_yearend.csv", index=False)

# coverage gap: names with LSEG market cap >= $2bn at a quarter end but no daily prices yet
qm = B._concat_parts("mcap_quarterly").dropna(subset=["mcap_usd"])
qm = qm[qm["mcap_usd"] >= B.SCREENS["core"]["min_mcap"]].assign(year=lambda x: pd.to_datetime(x["date"]).dt.year)
qm["has_prices"] = qm["ric"].isin(panels["ret"].columns)
gap = qm.groupby("year").apply(lambda g: pd.Series({
    "names_ge_2bn": g["ric"].nunique(), "names_without_prices": g.loc[~g["has_prices"], "ric"].nunique(),
    "mcap_share_without_prices_pct": round(100 * g.loc[~g["has_prices"], "mcap_usd"].sum() / g["mcap_usd"].sum(), 2)}),
    include_groups=False)
gap.to_csv(OUT / "survivorship_gap_by_year.csv")
say(gap.tail(30).to_string())

# 6. benchmarks
member = pd.DataFrame(False, index=panels["ret"].index, columns=panels["ret"].columns)
el = panel[panel["elig_core"]][["date", "id"]]
me_dates = sorted(panel["date"].unique())
for i, d in enumerate(me_dates):
    ids = el.loc[el["date"] == d, "id"]
    nxt = me_dates[i + 1] if i + 1 < len(me_dates) else member.index.max() + pd.Timedelta(days=1)
    rng = (member.index > d) & (member.index <= nxt)
    member.loc[rng, member.columns.intersection(ids)] = True
cw = BM.cap_weighted(panels["ret"], mcap, member)
bench = pd.concat([BM.lseg_index_returns(), BM.etf_returns(list(B.BENCH_ETFS)), BM.french_industry("D"), cw], axis=1)
bench = bench[bench.index >= config.get("dates.panel_start")]
B.write("benchmark_returns_daily", bench, {"lseg": BM.LSEG_NAMES, "yahoo": B.BENCH_ETFS,
                                           "french": "12/49 industry value-weighted", "HC_US_CW": "core-eligible cap-weighted, previous-day weights"})
val = BM.validation_table(bench)
val.to_csv(OUT / "benchmark_validation_monthly.csv", index=False)
say(val.to_string())
_, isrc = BM.index_levels()
isrc[isrc.index >= config.get("dates.qa_start")].apply(lambda s: s.value_counts()).fillna(0).astype(int).T.to_csv(
    OUT / "benchmark_index_source_days.csv")

# 6b. benchmark weights proxy: point-in-time cap weights of core-eligible US HC names (month end), plus the
# current XLV holdings (public; = IXV, the E-mini underlying) as a cross-check
cwm = panel[panel["elig_core"]][["date", "id", "mcap_usd"]].merge(master[["id", "name", "hc_group"]], on="id", how="left")
cwm["weight"] = cwm["mcap_usd"] / cwm.groupby("date")["mcap_usd"].transform("sum")
B.write("benchmark_weights_monthly", cwm.reset_index(drop=True),
        {"method": "core-eligible cap weights at month end (proxy for US HC benchmark weights)"})
try:
    from qmim.data import holdings
    xlv = holdings.snapshots("XLV")
    if xlv.empty:
        xlv = holdings.fetch("XLV")
    xlv = xlv[xlv["as_of"] == xlv["as_of"].max()]
    last = cwm[cwm["date"] == cwm["date"].max()].merge(master[["id", "yahoo"]], on="id", how="left")
    cmp_w = xlv[["ticker", "name", "weight_pct"]].merge(
        last[["yahoo", "weight"]].rename(columns={"yahoo": "ticker"}), on="ticker", how="outer")
    cmp_w["our_weight_pct"] = 100 * cmp_w.pop("weight")
    cmp_w.sort_values("weight_pct", ascending=False).to_csv(OUT / "weights_xlv_vs_capweight_latest.csv", index=False)
    say("xlv names matched", int(cmp_w[["weight_pct", "our_weight_pct"]].notna().all(axis=1).sum()), "of", len(xlv))
except Exception as exc:  # noqa: BLE001
    say("xlv holdings skipped:", type(exc).__name__, str(exc)[:120])
mw = {}
for f in sorted((B.L.RAW / "_discovery").glob("const_test_*MIWO0HC00NUS*.parquet")):
    w = pd.to_numeric(pd.read_parquet(f)["Weight percent"], errors="coerce").dropna().sort_values(ascending=False)
    mw[f.stem.replace("const_test_", "")] = {"n": int(len(w)), "sum_pct": round(float(w.sum()), 2),
                                            "max_pct": round(float(w.iloc[0]), 2), "top10_pct": round(float(w.head(10).sum()), 2),
                                            "n_below_0.1pct": int((w < 0.1).sum()), "hhi": round(float(((w / 100) ** 2).sum()), 4)}
(OUT / "msci_world_hc_weight_profile.json").write_text(json.dumps(mw, indent=1))

# 6c. HC sector futures (LSEG continuations x GS underlyings x DQ / router financing)
if not args.public_only and (B.L.RAW / "futures_hc_continuations.parquet").exists():
    from qmim.data import futures as FU
    finp = FU.load_inputs()
    fs = []
    for root in FU.CONTRACTS:
        fa = FU.analytics(root, finp)
        B.write(f"futures_{root.lower()}_daily", fa, {"contract": FU.CONTRACTS[root], "basis": FU.BASIS})
        fs.append(FU.summary(fa, root))
    fs = pd.concat(fs)
    fs.to_csv(OUT / "futures_summary_by_year.csv", index=False)
    say(fs.round(1).to_string())

# 6d. AlphaSense pack (data/incoming/alphasense/A1..A8*.csv): cleaned tables only; the analyses that use them
# (event calendar, survivorship, proxy tracking, cross-checks) run in scripts/integrate_alphasense.py
from qmim.data import alphasense as AS  # noqa: E402
AS.write_templates()
as_status = AS.ingest(master)
(OUT / "alphasense_ingest_status.json").write_text(json.dumps(as_status, indent=1, default=str))
say("alphasense", [(s.get("table", s.get("part")), s["status"]) for s in as_status])

# 7. quality
adj = pd.read_parquet(B.PUB / "adj_close.parquet")
close = pd.read_parquet(B.PUB / "close.parquet")
ev = pd.read_parquet(B.PUB / "events.parquet")
cov = quality.coverage(panels["ret"], panels["ret"].index)
cov = cov.merge(master[["id", "name", "status", "price_source"]], on="id", how="left")
cov.to_csv(OUT / "qa_coverage.csv", index=False)
st = quality.stale(panels["price_raw"][panels["price_raw"].index >= config.get("dates.qa_start")])
st.to_csv(OUT / "qa_stale_runs.csv", index=False)
ol = quality.outliers(panels["ret"])
ol = ol.merge(master[["id", "name"]], on="id", how="left")
ol.to_csv(OUT / "qa_outliers.csv", index=False)
sp = quality.split_sanity(close, ev)
sp.to_csv(OUT / "qa_split_sanity.csv", index=False)
dv = quality.dividend_sanity(adj, close, ev)
xs = pd.DataFrame()
tr_test = B.L.RAW / "_discovery" / "trhist_test.parquet"
if tr_test.exists():
    t = pd.read_parquet(tr_test)
    lse = pd.DataFrame({r: pd.to_numeric(t[(r, "Daily Total Return")], errors="coerce") / 100 for r in ["JNJ.N", "MDT.N"]})
    lse.index = pd.DatetimeIndex(lse.index).normalize()
    yh = adj[["JNJ", "MDT"]].pct_change(fill_method=None).rename(columns={"JNJ": "JNJ.N", "MDT": "MDT.N"})
    xs = quality.cross_source(lse, yh)
    xs.to_csv(OUT / "qa_cross_source_lseg_vs_yahoo.csv", index=False)
etf_bad = [c for c in ["XDWH.L", "HLTW.L", "WHEA.L"] if c in st["id"].unique()] if len(st) else []
qa = {
    "n_securities": int(len(master)), "with_daily_prices": int(master["price_source"].isin(["yahoo", "lseg"]).sum()),
    "delisted_without_prices": int(((master["status"] == "delisted") & ~master["price_source"].isin(["lseg"])).sum()),
    "median_pct_missing_in_life": float(cov["pct_missing_in_life"].median()),
    "ids_gt_2pct_missing": int((cov["pct_missing_in_life"] > 2).sum()),
    "stale_runs_ge5": int(len(st)), "ids_with_stale_runs": int(st["id"].nunique()) if len(st) else 0,
    "outliers": int(len(ol)), "outliers_abs_gt_50pct": int((ol["ret"].abs() > 0.5).sum()),
    "splits_checked": int(len(sp)), "splits_looking_unadjusted": int(sp["looks_unadjusted"].sum()) if len(sp) else 0,
    "dividends_checked": int(len(dv)), "dividend_median_abs_err_bp": float(dv["abs_err_bp"].median()) if len(dv) else None,
    "dividend_p95_abs_err_bp": float(dv["abs_err_bp"].quantile(0.95)) if len(dv) else None,
    "lseg_vs_yahoo_daily": xs.to_dict("records"), "rates_cross_check": rchk,
    "gics_pit_check": "LSEG GICS with SDate 2008-12-31 / 2016-12-30 identical to current for all active names "
                      "(SDate appears ignored): no point-in-time GICS history from this source",
}
(OUT / "qa_summary.json").write_text(json.dumps(qa, indent=1, default=str))
say(json.dumps({k: v for k, v in qa.items() if k not in ("lseg_vs_yahoo_daily",)}, indent=1, default=str)[:3000])

# 8. manifest
mf = manifest.write(extra={"yahoo": yprov, "run": log})
say("manifest", mf)
