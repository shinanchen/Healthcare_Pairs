import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "strategy/deck_charts"
INK, INK2, GRID, BLUE, ORANGE, GREY = "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6", "#eb6834", "#f0efec"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.spines.left": False, "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
ev = pd.read_csv(ROOT / "strategy/backtest_threshold_events.csv", parse_dates=["decision_date"], dtype={"formation_id": str})
t = ev[ev.decision_date >= "2019-01-01"]
# pick a test-period pair window with an entry, a converged exit and at least 3 events
grp = t.groupby(["formation_id", "pair_id"]).event.agg(list)
cand = [k for k, v in grp.items() if "exit_converged" in v and v.count("entry") >= 2]
fid, pid = cand[0] if cand else grp.index[0]
for k in cand:
    if "exit_time" in grp[k] and "exit_converged" in grp[k]:
        fid, pid = k; break
defs = pd.read_csv(ROOT / "spread_outputs_v2/pair_definitions.csv", dtype={"formation_id": str})
r = defs[(defs.formation_id == fid) & (defs.pair_id == pid)].iloc[0]
sm = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/derived/processed/security_master.parquet").set_index("id")["name"]
sp = pd.read_parquet(ROOT / "spread_outputs_v2/spreads.parquet", filters=[("formation_id", "==", fid), ("pair_id", "==", pid)]).sort_values("date")
z = ((sp.set_index("date")["spread"] - r.ou_mu) / r.ou_sigma)
z = z[z.index >= pd.Timestamp(r.formation_end) - pd.Timedelta(days=60)]
e = t[(t.formation_id == fid) & (t.pair_id == pid)]
fig, ax = plt.subplots(figsize=(9.6, 4.6), dpi=200)
ax.axvspan(z.index[0], pd.Timestamp(r.formation_end), color=GREY, lw=0)
ax.text(z.index[0] + pd.Timedelta(days=3), 4.35, "formation\n(last 2 months)", fontsize=9, color=INK2, va="top")
for lv, lab, ls in [(4, "stop-loss ±4", "-"), (2, "entry ±2", (0, (5, 3))), (0.5, "exit ±0.5", (0, (2, 2)))]:
    for sg in (1, -1):
        ax.axhline(sg * lv, color=ORANGE if lv == 4 else INK2, lw=0.9, ls=ls)
    ax.text(z.index[-1] + pd.Timedelta(days=3), lv + 0.1, lab, fontsize=9, color=ORANGE if lv == 4 else INK2, va="bottom")
ax.axhline(0, color=GRID, lw=0.8)
ax.plot(z.index, z, color=INK, lw=1.3)
mk = {"entry": ("^", BLUE, "Entry"), "exit_converged": ("o", "#1baf7a", "Exit: converged"), "exit_time": ("s", INK2, "Exit: time stop"),
      "exit_forced": ("X", ORANGE, "Exit: forced")}
done = set()
for _, row in e.iterrows():
    m, c, lab = mk[row.event]
    ax.scatter(row.decision_date, row.z, marker=m, s=70, color=c, zorder=5, label=None if lab in done else lab); done.add(lab)
ax.set_ylim(-4.8, 4.8); ax.set_ylabel("z-score of the residual spread")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
ax.set_xlim(z.index[0], z.index[-1] + pd.Timedelta(days=45))
nA, nB = sm.get(r.id_A, r.id_A), sm.get(r.id_B, r.id_B)
ax.set_title(f"{nA} vs {nB} ({r.industry}), half-life {r.half_life:.0f} days", fontsize=11, color=INK, loc="left")
ax.grid(axis="y", color=GRID, lw=0.5); ax.tick_params(length=0)
ax.legend(frameon=False, loc="lower left", fontsize=9, ncol=4)
fig.tight_layout(); fig.savefig(OUT / "threshold_example.png"); plt.close(fig)
print("example", fid, pid, nA, nB, list(e.event))
# threshold vs ranking cumulative net, per $1 of gross exposure
R = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True)
T = pd.read_csv(ROOT / "strategy/backtest_threshold_daily_pnl.csv", index_col=0, parse_dates=True)
fig, ax = plt.subplots(figsize=(5.4, 4.3), dpi=200)
cut = pd.Timestamp("2019-01-01")
ax.axvspan(cut, T.index[-1], color=GREY, lw=0); ax.axvline(cut, color=INK2, lw=1, ls=(0, (3, 3))); ax.axhline(0, color=INK2, lw=0.8)
# The ranking book is always fully invested (100 % long + 100 % short = 2.0 gross); the threshold book is often
# partly flat, so raw P&L would compare books of very different size. Scale each by its average gross exposure.
R_GROSS = 2.0
books = [("Ranking (top/bottom 5)", R, ORANGE, R_GROSS), ("Threshold (±2 / ±0.5)", T, BLUE, T["gross_exposure"].mean())]
ends = {name: (x["net"].cumsum() / ge * 100).iloc[-1] for name, x, _, ge in books}
for name, x, c, ge in books:
    cum = x["net"].cumsum() / ge * 100; ax.plot(cum.index, cum, color=c, lw=1.6, label=f"{name}, avg gross {ge:.2f}x")
    dy = 6 if ends[name] >= max(ends.values()) else -6       # keep the two end labels apart
    ax.annotate(f"{cum.iloc[-1]:+.0f}%", (cum.index[-1], cum.iloc[-1]), xytext=(4, dy), textcoords="offset points", va="center", fontsize=9, color=c)
ax.set_ylabel("Cumulative net P&L, %\nper $1 of average gross exposure"); ax.legend(frameon=False, loc="upper right", fontsize=8)
ax.text(cut + pd.Timedelta(days=90), ax.get_ylim()[1] * 0.92, "Test", fontsize=9, color=INK2)
ax.xaxis.set_major_locator(mdates.YearLocator(6)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_xlim(T.index[0], T.index[-1] + pd.Timedelta(days=1500)); ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(length=0)
fig.tight_layout(); fig.savefig(OUT / "rank_vs_threshold.png"); plt.close(fig)
print("ok")
