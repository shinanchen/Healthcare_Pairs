"""Threshold variant (pre-specified in PAIRS_SIGNAL_SPEC.md, not tuned): same pool, weekly decision dates, costs and
execution as step3_backtest.py. At each weekly decision t, per pool pair (z from the frozen formation OU fit):
  flat  & 2 <= |z| < 4      -> enter (z > 0: short spread; z < 0: long spread), unless waiting for a reset
  long  & z >= -0.5 / short & z <= 0.5 -> exit (converged)
  |z| >= 4 since window start, 6-sigma jump, invalid spread  -> exit and block for the window
  held >= max(10, ceil(2 x half-life)) trading days -> exit; re-entry only after |z| <= 0.5
Each open pair: 10 % long leg / 10 % short leg (as in the ranking book); at most 10 open pairs (largest |z| first).
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pairs_rules import Rules
ROOT = Path(__file__).resolve().parents[2]; import os
V2 = ROOT / os.environ.get("SPREAD_DIR", "spread_outputs_v2"); SFX = os.environ.get("SFX", "")
W_LEG, MAX_OPEN, COST_BP, BORROW_BP = 0.10, 10, 14.0, 30.0
r = Rules()
ret = pd.read_parquet("ret_daily_fixed.parquet")
defs = pd.read_csv(V2 / "pair_definitions.csv", dtype={"formation_id": str})
sel = defs[defs["selected_rank"].notna()].copy()
sessions = ret.index[ret.index <= pd.Timestamp("2026-09-30")]; ret = ret.loc[sessions]
sidx = {d: i for i, d in enumerate(sessions)}
fdates = pd.to_datetime(sorted(sel["formation_date"].unique()))
wk = pd.Series(sessions, index=sessions).groupby(sessions.to_period("W-FRI")).max()
decisions = pd.DatetimeIndex(sorted(set(wk) | set(fdates)))
decisions = decisions[(decisions >= fdates[0]) & (decisions < sessions[-2])]
targets, log = {}, []
for fid, g in sel.groupby("formation_id"):
    d = pd.Timestamp(g["formation_date"].iloc[0]); nxt = fdates[fdates > d]; end = nxt[0] if len(nxt) else sessions[-1]
    sp = pd.read_parquet(V2 / "spreads.parquet", filters=[("formation_id", "==", fid), ("pair_id", "in", g["pair_id"].tolist())])
    S = sp.pivot(index="date", columns="pair_id", values="spread")
    UA = sp.pivot(index="date", columns="pair_id", values="u_A"); UB = sp.pivot(index="date", columns="pair_id", values="u_B")
    g = g.set_index("pair_id").loc[S.columns]
    Z = (S - g["ou_mu"]) / g["ou_sigma"]; tr = S.index[S.index >= d]
    Z, UA, UB = Z.loc[tr], UA.loc[tr], UB.loc[tr]
    stop = (Z.abs() >= r.stop_z); jump = (UA.abs() >= r.jump_sigma * g["sd_uA"]) | (UB.abs() >= r.jump_sigma * g["sd_uB"])
    bad = Z.isna() | stop | jump; bad.iloc[0] = Z.iloc[0].isna()
    blocked = bad.cummax()
    maxhold = np.maximum(r.min_max_hold, np.ceil(r.max_hold_hl_mult * g["half_life"])).astype(int)
    state = {p: {"pos": 0, "entry": None, "reset": False} for p in S.columns}
    for t in decisions[(decisions >= d) & (decisions < end)]:
        z = Z.loc[t]; blk = blocked.loc[t]
        for p in S.columns:
            stt = state[p]
            if blk[p]:
                if stt["pos"]: log.append((t, fid, p, stt["pos"], "exit_forced", z[p]))
                stt["pos"] = 0; continue
            if stt["pos"]:
                held = sidx[t] - sidx[stt["entry"]]
                if (stt["pos"] == 1 and z[p] >= -r.exit_z) or (stt["pos"] == -1 and z[p] <= r.exit_z):
                    log.append((t, fid, p, stt["pos"], "exit_converged", z[p])); stt["pos"] = 0
                elif held >= maxhold[p]:
                    log.append((t, fid, p, stt["pos"], "exit_time", z[p])); stt["pos"] = 0; stt["reset"] = True
            if stt["reset"] and abs(z[p]) <= r.exit_z:
                stt["reset"] = False
        # new entries, largest |z| first, respecting the cap
        open_n = sum(1 for p in S.columns if state[p]["pos"])
        cands = [p for p in S.columns if not state[p]["pos"] and not state[p]["reset"] and not blk[p]
                 and r.entry_z <= abs(z[p]) < r.stop_z]
        for p in sorted(cands, key=lambda q: -abs(z[q])):
            if open_n >= MAX_OPEN: break
            state[p].update(pos=(-1 if z[p] > 0 else 1), entry=t); open_n += 1
            log.append((t, fid, p, state[p]["pos"], "entry", z[p]))
        w = {}
        for p in S.columns:
            if state[p]["pos"]:
                a, b = g.loc[p, "id_A"], g.loc[p, "id_B"]; sgn = state[p]["pos"]
                w[a] = w.get(a, 0) + sgn * W_LEG; w[b] = w.get(b, 0) - sgn * W_LEG
        targets[t] = (w, open_n)
    # at window end the next batch's first decision (its formation date) resets; old pairs not in it are closed
cols = {c: i for i, c in enumerate(ret.columns)}
R = np.nan_to_num(ret.to_numpy(float)); pos = np.zeros(ret.shape[1])
exec_at = {sessions[sidx[t] + 1]: v for t, v in targets.items()}
rows = []
for i, day in enumerate(sessions):
    if i == 0: continue
    gross = pos @ R[i]; pos = pos * (1 + R[i]); short = -pos[pos < 0].sum(); turnover = 0.0; nopen = np.nan
    if day in exec_at:
        w, nopen = exec_at[day]; tgt = np.zeros_like(pos)
        for k, v in w.items(): tgt[cols[k]] = v
        turnover = np.abs(tgt - pos).sum(); pos = tgt
    rows.append((day, gross, turnover * COST_BP / 1e4, short * BORROW_BP / 1e4 / 252, turnover, nopen, np.abs(pos).sum()))
pnl = pd.DataFrame(rows, columns=["date", "gross", "tcost", "borrow", "turnover", "n_open", "gross_exposure"]).set_index("date")
pnl = pnl.loc[pnl.index >= sorted(exec_at)[0]]; pnl["net"] = pnl.gross - pnl.tcost - pnl.borrow
pnl.to_csv(ROOT / f"strategy/backtest_threshold_daily_pnl{SFX}.csv")
pd.DataFrame(log, columns=["decision_date", "formation_id", "pair_id", "side", "event", "z"]).to_csv(ROOT / f"strategy/backtest_threshold_events{SFX}.csv", index=False)
print("done", len(pnl))
