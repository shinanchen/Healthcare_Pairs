import json, numpy as np, pandas as pd, statsmodels.api as sm
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
p = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True)
b = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/derived/processed/benchmark_returns_daily.parquet")
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
per = {"train": p[p.index < "2019-01-01"], "test": p[p.index >= "2019-01-01"], "full": p}
out = {}
# cost sensitivity: net = gross - turnover * c - short * borrow ; short notional ~1.0 when invested
short_frac = p["borrow"] / (30 / 1e4 / 252)
rows = []
for name, x in per.items():
    sf = short_frac.loc[x.index]
    out[f"breakeven_oneway_bp_{name}"] = float(x.gross.mean() / x.turnover.mean() * 1e4)
    out[f"turnover_per_year_{name}"] = float(x.turnover.sum() / (len(x) / 252))
    for c in [0, 5, 7, 9, 11, 14, 19, 24, 29, 39]:
        for bor in [30, 100, 300]:
            net = x.gross - x.turnover * c / 1e4 - sf * bor / 1e4 / 252
            rows.append((name, c, bor, 252 * net.mean() * 100, np.sqrt(252) * net.mean() / net.std()))
cs = pd.DataFrame(rows, columns=["period", "oneway_bp", "borrow_bp", "net_ret_pct", "net_sharpe"])
cs.to_csv(ROOT / "strategy/cost_sensitivity.csv", index=False)
print(cs[cs.borrow_bp == 30].pivot(index="oneway_bp", columns="period", values="net_sharpe").round(2))
# correlations
bm = b[["MSCI_World_HC_NR", "SP500_HC_TR", "SPY", "XBI"]].reindex(p.index)
for k in ["gross", "net"]:
    out[f"corr_daily_{k}"] = bm.corrwith(p[k]).round(3).to_dict()
m = (1 + bm).resample("ME").prod() - 1; pm = p[["gross", "net"]].resample("ME").sum()
out["corr_monthly_net"] = m.corrwith(pm["net"]).round(3).to_dict()
worst = m["MSCI_World_HC_NR"] <= m["MSCI_World_HC_NR"].quantile(0.1)
out["net_in_worst10pct_bench_months_avg_pct"] = float(pm.loc[worst, "net"].mean() * 100)
out["bench_worst10pct_months_avg_pct"] = float(m.loc[worst, "MSCI_World_HC_NR"].mean() * 100)
# FF5 betas full
X = sm.add_constant(ff.reindex(p.index)[["Mkt-RF", "SMB", "HML", "RMW", "CMA"]])
mdl = sm.OLS(p["gross"], X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": 9})
out["ff5_betas_gross_full"] = mdl.params.round(3).to_dict(); out["ff5_t_gross_full"] = mdl.tvalues.round(2).to_dict()
out["ff5_r2"] = float(mdl.rsquared)
# TE scaling and other stats
for name, x in per.items():
    vol = np.sqrt(252) * x.net.std()
    k = 0.035 / vol
    w = x.net.resample("W-FRI").sum()
    cum = x.net.cumsum()
    out[f"{name}"] = {"k_scale_for_3.5pct_TE": round(k, 3), "scaled_net_active_ret_pct": round(252 * x.net.mean() * k * 100, 2),
                      "weekly_hit_rate_net": round(float((w > 0).mean()), 3), "skew_weekly_net": round(float(w.skew()), 2),
                      "worst_week_net_pct": round(float(w.min() * 100), 1), "best_week_net_pct": round(float(w.max() * 100), 1),
                      "gross_hit_rate_weekly": round(float((x.gross.resample('W-FRI').sum() > 0).mean()), 3),
                      "share_weeks_empty_book": round(float((x.n_side.dropna() == 0).mean()), 3)}
yr = p.groupby(p.index.year)[["gross", "net"]].sum() * 100
out["worst_years_net"] = yr.net.nsmallest(3).round(1).to_dict(); out["best_years_net"] = yr.net.nlargest(3).round(1).to_dict()
bk = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_book.csv")
out["avg_abs_z_long_short"] = bk.groupby("side").z.mean().round(2).to_dict()
out["share_positions_abs_z_below_1"] = round(float((bk.z.abs() < 1).mean()), 3)
json.dump(out, open(ROOT / "strategy/deck_numbers.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
