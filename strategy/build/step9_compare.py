import json, numpy as np, pandas as pd, statsmodels.api as sm
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
R = {"Ranking": pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True),
     "Threshold": pd.read_csv(ROOT / "strategy/backtest_threshold_daily_pnl.csv", index_col=0, parse_dates=True)}
rows = []
for name, p in R.items():
    if "gross_exposure" not in p: p["gross_exposure"] = 2.0
    for per, x in [("Train 2002-2018", p[p.index < "2019"]), ("Test 2019-2026", p[p.index >= "2019"])]:
        o = {"rule": name, "period": per}
        for c in ["gross", "net"]:
            o[f"{c}_ret_pct"] = 252 * x[c].mean() * 100; o[f"{c}_vol_pct"] = np.sqrt(252) * x[c].std() * 100
            o[f"{c}_sharpe"] = np.sqrt(252) * x[c].mean() / x[c].std()
            cum = x[c].cumsum(); o[f"{c}_maxdd_pct"] = (cum - cum.cummax()).min() * 100
        o["costs_pct_yr"] = 252 * (x.tcost + x.borrow).mean() * 100
        o["turnover_x_per_yr"] = x.turnover.sum() / (len(x) / 252)
        o["avg_gross_exposure"] = x.gross_exposure.mean()
        o["breakeven_bp"] = x.gross.mean() / x.turnover.mean() * 1e4 if x.turnover.mean() > 0 else np.nan
        X = sm.add_constant(ff.reindex(x.index)[["Mkt-RF", "SMB", "HML", "RMW", "CMA"]])
        m = sm.OLS(x.net, X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": 9})
        o["net_alpha_pct"] = m.params["const"] * 252 * 100; o["alpha_t"] = m.tvalues["const"]
        rows.append(o)
tab = pd.DataFrame(rows); tab.round(3).to_csv(ROOT / "strategy/ranking_vs_threshold.csv", index=False)
print(tab.round(2).T.to_string())
ev = pd.read_csv(ROOT / "strategy/backtest_threshold_events.csv")
print(ev.event.value_counts().to_dict())
print("avg open pairs:", R["Threshold"].n_open.mean().round(2), "share weeks with 0 open:", (R["Threshold"].n_open.dropna() == 0).mean().round(3))
