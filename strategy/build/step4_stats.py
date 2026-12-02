import numpy as np, pandas as pd, statsmodels.api as sm
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
p = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True)
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
def stats(x, name):
    out = {}
    for col in ["gross", "net"]:
        r = x[col]; cum = r.cumsum()
        out[f"{col} ann. return %"] = 252 * r.mean() * 100
        out[f"{col} ann. vol %"] = np.sqrt(252) * r.std() * 100
        out[f"{col} Sharpe"] = np.sqrt(252) * r.mean() / r.std()
        out[f"{col} max DD %"] = (cum - cum.cummax()).min() * 100
    out["costs %/yr"] = 252 * (x.tcost + x.borrow).mean() * 100
    out["one-way turnover per rebalance (x long notional)"] = x.turnover[x.turnover > 0].mean()
    out["avg pairs per side"] = x.n_side.mean()
    y = x["net"]; X = sm.add_constant(ff.reindex(y.index)[["Mkt-RF", "SMB", "HML", "RMW", "CMA"]])
    m = sm.OLS(y, X, missing="drop").fit(cov_type="HAC", cov_kwds={"maxlags": 9})
    out["net FF5 alpha %/yr"] = m.params["const"] * 252 * 100; out["alpha t (NW)"] = m.tvalues["const"]
    out["beta Mkt-RF"] = m.params["Mkt-RF"]
    return pd.Series(out, name=name)
tab = pd.concat([stats(p[p.index < "2019-01-01"], "Train 2002-2018"), stats(p[p.index >= "2019-01-01"], "Test 2019-Sep 2026"),
                 stats(p, "Full")], axis=1)
print(tab.round(3).to_string())
tab.round(4).to_csv(ROOT / "strategy/backtest_weekly_top5_summary.csv")
yr = p.groupby(p.index.year)[["gross", "net"]].sum().mul(100).round(1); print(yr.T.to_string())
