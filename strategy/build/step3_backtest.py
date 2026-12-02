"""Step 3: weekly rebalanced, equal-weighted top-5 / bottom-5 pairs overlay.

Pool: the 20 pairs selected at each formation date (ADF / half-life / cost tests on formation data only).
Decision dates: last session of each week, plus each formation date. At decision date t (close):
  * active batch = latest formation date <= t
  * a pair is excluded if, between window start and t, its spread became invalid, either leg had a 6-sigma
    residual jump, or |z| reached 4 (the spec's forced-exit rules, checked at the weekly decision)
  * signal = -z_t (mean reversion). Long the spread (long A / short B) for the 5 highest signals,
    short the spread for the 5 lowest. Equal weight: each pair leg = 1 / (2 n), n pairs per side
    (n = 5, fewer if the pool is short) -> 100 % long, 100 % short notional before netting.
Execution at the close of t+1; holdings then drift with returns until the next trade. P&L in % of the long
notional, not compounded (overlay on a fixed notional). Costs: 14 bp one-way per $ traded (5 bp half-spread +
9 bp impact, config.yaml large-cap mid grid), 30 bp p.a. borrow on the short notional.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pairs_rules import Rules
ROOT = Path(__file__).resolve().parents[2]; import os
V2 = ROOT / os.environ.get("SPREAD_DIR", "spread_outputs_v2"); SFX = os.environ.get("SFX", "")
N_SIDE, COST_BP, BORROW_BP = 5, 14.0, 30.0
rules = Rules()

ret = pd.read_parquet("ret_daily_fixed.parquet")
defs = pd.read_csv(V2 / "pair_definitions.csv", dtype={"formation_id": str})
sel = defs[defs["selected_rank"].notna()].copy()
sessions = ret.index[ret.index <= pd.Timestamp("2026-09-30")]
ret = ret.loc[sessions]
fdates = pd.to_datetime(sorted(sel["formation_date"].unique()))

# weekly decision dates (last session of each ISO week) + formation dates
wk = pd.Series(sessions, index=sessions).groupby(sessions.to_period("W-FRI")).max()
decisions = pd.DatetimeIndex(sorted(set(wk) | set(fdates)))
decisions = decisions[(decisions >= fdates[0]) & (decisions < sessions[-2])]

targets = {}
book = []
for fid, g in sel.groupby("formation_id"):
    d = pd.Timestamp(g["formation_date"].iloc[0])
    nxt = fdates[fdates > d]
    end = nxt[0] if len(nxt) else sessions[-1]
    sp = pd.read_parquet(V2 / "spreads.parquet", filters=[("formation_id", "==", fid), ("pair_id", "in", g["pair_id"].tolist())])
    S = sp.pivot(index="date", columns="pair_id", values="spread")
    UA = sp.pivot(index="date", columns="pair_id", values="u_A"); UB = sp.pivot(index="date", columns="pair_id", values="u_B")
    g = g.set_index("pair_id").loc[S.columns]
    Z = (S - g["ou_mu"]) / g["ou_sigma"]
    tr = S.index[S.index >= d]                      # z at formation date d is known at d
    Z, UA, UB = Z.loc[tr], UA.loc[tr], UB.loc[tr]
    bad = (Z.isna() | (Z.abs() >= rules.stop_z) | (UA.abs() >= rules.jump_sigma * g["sd_uA"])
           | (UB.abs() >= rules.jump_sigma * g["sd_uB"]))
    bad.iloc[0] = Z.iloc[0].isna()                   # formation-day jumps belong to formation, not trading
    blocked = bad.cummax()
    for t in decisions[(decisions >= d) & (decisions < end)]:
        z = Z.loc[t][~blocked.loc[t]].dropna()
        n = min(N_SIDE, len(z) // 2)
        w = {}
        if n >= 1:
            sig = (-z).sort_values(ascending=False, kind="mergesort")
            for pid, side in [(p, 1) for p in sig.index[:n]] + [(p, -1) for p in sig.index[-n:]]:
                a, b = g.loc[pid, "id_A"], g.loc[pid, "id_B"]
                w[a] = w.get(a, 0) + side / (2 * n); w[b] = w.get(b, 0) - side / (2 * n)
                book.append((t, fid, pid, side, float(z[pid])))
        targets[t] = (w, n, len(z))

# simulate: trade at close of the session after t, then drift
cols = {c: i for i, c in enumerate(ret.columns)}
R = np.nan_to_num(ret.to_numpy(float)); pos = np.zeros(ret.shape[1])
idx = {d: i for i, d in enumerate(sessions)}
exec_at = {sessions[idx[t] + 1]: v for t, v in targets.items()}
rows = []
for i, day in enumerate(sessions):
    if i == 0:
        continue
    gross = pos @ R[i]                               # P&L of holdings carried into day i
    pos = pos * (1 + R[i])
    short = -pos[pos < 0].sum()
    turnover = 0.0; npairs = np.nan
    if day in exec_at:
        w, npairs, pool = exec_at[day]
        tgt = np.zeros_like(pos)
        for k, v in w.items():
            tgt[cols[k]] = v
        turnover = np.abs(tgt - pos).sum(); pos = tgt
    rows.append((day, gross, turnover * COST_BP / 1e4, short * BORROW_BP / 1e4 / 252, turnover, npairs))
pnl = pd.DataFrame(rows, columns=["date", "gross", "tcost", "borrow", "turnover", "n_side"]).set_index("date")
pnl = pnl.loc[pnl.index >= sorted(exec_at)[0]]
pnl["net"] = pnl["gross"] - pnl["tcost"] - pnl["borrow"]
pnl.to_csv(ROOT / "strategy" / f"backtest_weekly_top5_daily_pnl{SFX}.csv")
pd.DataFrame(book, columns=["decision_date", "formation_id", "pair_id", "side", "z"]).to_csv(ROOT / "strategy" / f"backtest_weekly_top5_book{SFX}.csv", index=False)
print(pnl.describe().T[["mean", "std"]])
print("decisions with <5 pairs per side:", sum(v[1] < 5 for v in targets.values()), "of", len(targets))
