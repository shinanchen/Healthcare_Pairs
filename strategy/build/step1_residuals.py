"""Step 1: fix post-holiday return gaps, rebuild US FF5 residuals (same settings as the snapshot), except that the
30 % slope shrinkage target is the mean over the point-in-time eligible universe (elig_core, latest month-end <= t)
instead of all 756 columns: illiquid non-eligible names with bad prints (e.g. AONC.PK +19,900 % on 2026-07-30,
market beta ~67) otherwise move every stock's target. Output name: env RESID_OUT."""
import os, sys, time
from pathlib import Path
import numpy as np, pandas as pd
SNAP = Path(__file__).resolve().parents[2] / "qmim_hc_snapshot_2026-10-28"
sys.path.insert(0, str(SNAP))
from qmim.models.ff import residual_returns, load_factors
P = SNAP / "derived" / "processed"
t0 = time.time()
ret = pd.read_parquet(P / "ret_daily.parquet")
px = pd.read_parquet(P / "price_raw_daily.parquet")
f = pd.read_parquet(SNAP / "raw" / "public" / "french" / "us_ff5.parquet")[["Mkt-RF","SMB","HML","RMW","CMA","RF"]].dropna()
sessions = ret.index.intersection(f.index)
ret, px = ret.loc[sessions], px.reindex(sessions)
pr = px.pct_change(fill_method=None)
m = ret.notna()
gap = (~m) & m.shift(1, fill_value=False) & m.shift(-1, fill_value=False) & pr.notna() & (pr.abs() < 0.4)
fixed = ret.mask(gap, pr)
print("filled cells:", int(gap.sum().sum()))
kw = dict(model="FF5", window=252, min_periods=126, shrink=0.3, subtract_alpha=False, region="us", factors=f)
# validation: original returns must reproduce the saved residual panel
saved = pd.read_parquet(P / "residual_ff5_daily.parquet").loc[sessions]
orig = residual_returns(ret, **kw)
both = saved.notna() & orig.notna()
diff = (saved - orig).abs()[both].max().max()
print("reproduce saved residuals: max abs diff", diff, "| NaN pattern equal:", bool((saved.notna() == orig.notna()).all().all()))
uni = pd.read_parquet(P / "universe_monthly.parquet")
elig = uni.pivot_table(index="date", columns="id", values="elig_core", aggfunc="last").astype(float)
pool = elig.reindex(elig.index.union(sessions)).ffill().reindex(sessions).fillna(0).astype(bool)  # known at t
print("shrink pool size per day: median", int(pool.sum(1).median()), "min", int(pool.sum(1).min()))
res = residual_returns(fixed, **kw, shrink_pool=pool)
fixed.to_parquet("ret_daily_fixed.parquet"); res.to_parquet(os.environ.get("RESID_OUT", "residual_ff5_daily_fixed.parquet"))
print("residual cells: saved", int(saved.notna().sum().sum()), "-> fixed", int(res.notna().sum().sum()))
print("done in", round(time.time() - t0), "s")
