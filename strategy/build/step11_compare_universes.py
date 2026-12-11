import numpy as np, pandas as pd, statsmodels.api as sm
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; S = ROOT / "strategy"
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
files = {("All 6 GICS industries", "Ranking"): "backtest_weekly_top5_daily_pnl.csv",
         ("All 6 GICS industries", "Threshold"): "backtest_threshold_daily_pnl.csv",
         ("4 ETF buckets", "Ranking"): "backtest_weekly_top5_daily_pnl_etfbuckets.csv",
         ("4 ETF buckets", "Threshold"): "backtest_threshold_daily_pnl_etfbuckets.csv"}
rows = []
for (uni, rule), f in files.items():
    p = pd.read_csv(S / f, index_col=0, parse_dates=True)
    for per, x in [("Train", p[p.index < "2019"]), ("Test", p[p.index >= "2019"])]:
        o = {"universe": uni, "rule": rule, "period": per}
        for c in ["gross", "net"]:
            o[f"{c}_ret"] = 252 * x[c].mean() * 100; o[f"{c}_sharpe"] = np.sqrt(252) * x[c].mean() / x[c].std()
        o["vol"] = np.sqrt(252) * x.net.std() * 100
        o["costs"] = 252 * (x.tcost + x.borrow).mean() * 100; o["turnover"] = x.turnover.sum() / (len(x) / 252)
        X = sm.add_constant(ff.reindex(x.index)[["Mkt-RF", "SMB", "HML", "RMW", "CMA"]])
        m = sm.OLS(x.net, X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": 9}); o["alpha_t"] = m.tvalues["const"]
        rows.append(o)
t = pd.DataFrame(rows); t.round(3).to_csv(S / "universe_comparison.csv", index=False)
print(t.round(2).to_string(index=False))
d = pd.read_csv(ROOT / "spread_outputs_v3_etf_buckets/pair_definitions.csv", dtype={"formation_id": str})
s = d[d.selected_rank.notna()]
print("\nselected bucket share:", s.industry.value_counts(normalize=True).round(3).to_dict())
print("selected per batch avg train/test:", s.groupby(["split", "formation_id"]).size().groupby("split").mean().round(1).to_dict())
g = d.groupby(["split", "formation_id"]).agg(cand=("pair_id", "size"), passed=("passed", "sum")).groupby("split").mean().round(0)
print(g.to_dict())
print("half-life median selected:", round(float(s.half_life.median()), 1))
