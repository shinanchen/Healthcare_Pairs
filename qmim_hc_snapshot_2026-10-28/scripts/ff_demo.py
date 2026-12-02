"""Fama-French demo on the health care data layer. Writes outputs/ff_demo/ (derived statistics and charts only).

1. Benchmarks and futures: CAPM / FF3 / FF5 / FF5+MOM with Newey-West t-stats. MSCI World HC NR on Developed
   factors (monthly; global closes are asynchronous with US factors); US series on US factors (daily and monthly).
2. Stocks: FF5+MOM loadings for every core-eligible name over the development period (2002-2014), summarised by
   health care group.
3. Pairs: within-group correlations of raw vs point-in-time FF5 residual returns (t-1 loadings, shrink 0.3).
4. Tracking-error budget: factor vs residual risk of an illustrative dollar-neutral group spread (pharma minus
   biotech, cap-weighted), to show the decomposition the overlay will use.
Run: python scripts/ff_demo.py   (needs scripts/build_data.py outputs or a snapshot via QMIM_DATA)
Parameters come from config.yaml; QMIM_OUT redirects the output folder.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from qmim import DATA, ROOT, config  # noqa: E402
from qmim.models import ff  # noqa: E402

OUT = Path(os.environ.get("QMIM_OUT", ROOT / "outputs" / "ff_demo"))
OUT.mkdir(parents=True, exist_ok=True)
PROC = DATA / "processed"
DEV_START, DEV_END = config.get("dates.development_period")
START = config.get("dates.analysis_start")
RES = config.get("regression.residuals")
PC = config.get("overlay.pairs_corr")
WIN = config.get("regression.rolling.window")


def say(*a):
    print(*a, flush=True)


bench = pd.read_parquet(PROC / "benchmark_returns_daily.parquet")
fut = {r: pd.read_parquet(PROC / f"futures_{r}_daily.parquet") for r in ("xav",)
       if (PROC / f"futures_{r}_daily.parquet").exists()}

# 1. benchmark / futures regressions
rows = []
us_d = [c for c in ["SP500_HC_TR", "XLV", "HC_US_CW", "FF12_Hlth", "FF49_Drugs", "FF49_MedEq", "IBB", "IHI"] if c in bench]
for c in us_d:
    for m in ff.MODELS:
        rows.append({"series": c, **ff.regress(bench[c], m, "D", "us", start=START)})
        rows.append({"series": c, **ff.regress(ff.to_monthly(bench[c]), m, "M", "us", start=START)})
for c in [c for c in ["MSCI_World_HC_NR", "IXJ"] if c in bench]:
    for m in ff.MODELS:
        rows.append({"series": c, **ff.regress(ff.to_monthly(bench[c]), m, "M", "dev", start=START)})
if "xav" in fut:  # futures excess return (price return of the rolled c1) needs no RF subtraction
    fr = fut["xav"]["fut_ret"].dropna()
    for m in ff.MODELS:
        rows.append({"series": "XAV_futures_excess", **ff.regress(fr, m, "D", "us", subtract_rf=False)})
tab = pd.DataFrame(rows)
tab.to_csv(OUT / "benchmark_ff_regressions.csv", index=False)
show = tab[(tab["model"] == "FF5+MOM")][["series", "freq", "region", "n", "alpha_ann_pct", "alpha_t", "b_Mkt-RF",
                                          "b_SMB", "b_HML", "b_RMW", "b_CMA", "b_MOM", "r2"]]
say(show.round(2).to_string(index=False))

# rolling betas chart
if "SP500_HC_TR" in bench:
    rb = ff.rolling_betas(bench["SP500_HC_TR"], "FF5+MOM", window=WIN)
    rb = rb[rb.index >= START]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    for c in ff.MODELS["FF5+MOM"]:
        ax.plot(rb.index, rb[c], lw=1, label=c)
    ax.axhline(0, color="k", lw=0.5)
    ax.set_title(f"S&P 500 Health Care TR: rolling {WIN}-day FF5+MOM loadings (US factors)")
    ax.legend(ncol=6, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "rolling_betas_sp500_hc.png", dpi=130)
    plt.close(fig)

# 2. stock-level loadings, development period
ret = pd.read_parquet(PROC / "ret_daily.parquet")
uni = pd.read_parquet(PROC / "universe_monthly.parquet")
master = pd.read_parquet(PROC / "security_master.parquet")
dev_ids = uni[(uni["elig_core"]) & (uni["date"] >= DEV_START) & (uni["date"] <= DEV_END)]["id"].unique()
fac = ff.load_factors("FF5+MOM", "D", "us")
srows = []
for sid in [i for i in dev_ids if i in ret]:
    r = ret[sid]
    r = r[(r.index >= DEV_START) & (r.index <= DEV_END)].dropna()
    if len(r) >= config.get("regression.stock_min_obs"):
        srows.append({"id": sid, **ff.regress(r, "FF5+MOM", factors=fac)})
st = pd.DataFrame(srows).merge(master[["id", "name", "hc_group", "status"]], on="id", how="left")
st.to_csv(OUT / "stock_ff5mom_dev_period.csv", index=False)
cols = ["alpha_ann_pct", "b_Mkt-RF", "b_SMB", "b_HML", "b_RMW", "b_CMA", "b_MOM", "r2", "resid_vol_ann_pct"]
grp = st.groupby("hc_group")[cols].median().round(2)
grp.insert(0, "n_stocks", st.groupby("hc_group").size())
grp.to_csv(OUT / "stock_ff5mom_by_group.csv")
say(grp.to_string())

# 3. raw vs residual within-group correlations (largest core names per group at the formation date)
d0 = uni[(uni["date"] == uni.loc[uni["date"] <= PC["formation"], "date"].max()) & uni["elig_core"]]
sel = (d0.merge(master[["id", "hc_group"]], on="id", how="left", suffixes=("", "_m"))
       .sort_values("mcap_usd", ascending=False).groupby("hc_group").head(PC["top_n_per_group"]))
ids = [i for i in sel["id"] if i in ret]
w0 = pd.Timestamp(PC["window"][0]) - pd.DateOffset(years=1)
sub = ret.loc[w0:PC["window"][1], ids]
res = ff.residual_returns(sub, RES["model"], window=RES["window"], min_periods=RES["min_periods"], shrink=RES["shrink"],
                          subtract_alpha=RES["subtract_alpha"], factors=ff.load_factors(RES["model"], "D", "us"))
win = slice(*PC["window"])
crow = []
for g, gi in sel.groupby("hc_group"):
    gi = [i for i in gi["id"] if i in ids]
    if len(gi) < 3:
        continue
    iu = np.triu_indices(len(gi), 1)
    raw_c = sub.loc[win, gi].corr(min_periods=PC["min_periods"]).to_numpy()[iu]
    res_c = res.loc[win, gi].corr(min_periods=PC["min_periods"]).to_numpy()[iu]
    crow.append({"hc_group": g, "n_names": len(gi), "n_pairs": len(iu[0]),
                 "raw_corr_median": np.nanmedian(raw_c), "resid_corr_median": np.nanmedian(res_c),
                 "raw_corr_p90": np.nanpercentile(raw_c, 90), "resid_corr_p90": np.nanpercentile(res_c, 90)})
cr = pd.DataFrame(crow)
cr.to_csv(OUT / "within_group_corr_raw_vs_resid.csv", index=False)
say(cr.round(3).to_string(index=False))
fig, ax = plt.subplots(figsize=(7, 4))
x = np.arange(len(cr))
ax.bar(x - 0.2, cr["raw_corr_median"], 0.4, label="raw returns")
ax.bar(x + 0.2, cr["resid_corr_median"], 0.4, label=f"{RES['model']} residuals (t-1 loadings)")
ax.set_xticks(x, cr["hc_group"])
ax.set_ylabel(f"median pairwise correlation, {PC['window'][0][:4]}-{PC['window'][1][:4]}")
ax.set_title("Within-group co-movement left after removing FF5 factors")
ax.legend()
fig.tight_layout()
fig.savefig(OUT / "within_group_corr.png", dpi=130)
plt.close(fig)

# 4. tracking-error decomposition on an illustrative dollar-neutral spread
TGT = config.get("overlay.te_example_target")
w = pd.read_parquet(PROC / "mcap_daily.parquet")
grp_of = master.set_index("id")["hc_group"]
legs = {}
for g in ("pharma", "biotech"):
    gi = [i for i in ret.columns if grp_of.get(i) == g and i in w]
    m = w[gi].shift(1)
    r = ret[gi].where(m.notna())
    legs[g] = (m * r).sum(axis=1, min_count=1) / m.where(r.notna()).sum(axis=1, min_count=1)
spread = (legs["pharma"] - legs["biotech"]).loc[START:].dropna()
te = pd.DataFrame([{"series": "pharma_minus_biotech_cw", **ff.risk_split(spread, "FF5+MOM")},
                   {"series": f"pharma_minus_biotech_cw_scaled_to_{100 * TGT:g}pct_TE",
                    **ff.risk_split(spread * TGT / (spread.std() * np.sqrt(ff.ANN["D"])), "FF5+MOM")}])
te.to_csv(OUT / "te_budget_decomposition_example.csv", index=False)
say(te.round(3).T.to_string())

# 5. the TE budget is on total active risk: (futures exposure - benchmark) + overlay, monthly (global closes are
# asynchronous). Overlay = the spread above scaled to the target TE on its own.
if "xav" in fut:
    ov_m = ff.to_monthly(spread * TGT / (spread.std() * np.sqrt(ff.ANN["D"])))
    ex_m = ff.to_monthly(fut["xav"]["fut_tr"].dropna())
    arows = []
    for bname in [b for b in ["MSCI_World_HC_NR", "SP500_HC_TR"] if b in bench]:
        bm_m = ff.to_monthly(bench[bname].dropna())
        for lab, ov in [("futures_only", ov_m * 0.0), ("futures_plus_overlay", ov_m)]:
            arows.append({"benchmark": bname, "exposure": "XAV_futures_collateralised_TR", "case": lab,
                          **ff.total_active_risk(ov, ex_m, bm_m, "M")})
    act = pd.DataFrame(arows)
    act.to_csv(OUT / "total_active_risk_futures_plus_overlay.csv", index=False)
    say(act.round(3).to_string(index=False))

# cumulative benchmark chart (indexed, derived)
cum_cols = [c for c in ["MSCI_World_HC_NR", "SP500_HC_TR", "HC_US_CW", "XLV", "FF12_Hlth"] if c in bench]
cum = (1 + bench.loc[START:, cum_cols].fillna(0)).cumprod()
fig, ax = plt.subplots(figsize=(10, 4.5))
for c in cum_cols:
    ax.plot(cum.index, cum[c], lw=1, label=c)
ax.set_yscale("log")
ax.set_title(f"Health care benchmarks and proxies, growth of 1 ({START[:4]} = 1)")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(OUT / "benchmarks_cumulative.png", dpi=130)
plt.close(fig)
say("wrote", sorted(p.name for p in OUT.iterdir()))
