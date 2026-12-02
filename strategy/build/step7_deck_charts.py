import json, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates, numpy as np, pandas as pd
from matplotlib.patches import FancyBboxPatch
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / "strategy/deck_charts"
INK, INK2, GRID, BLUE, ORANGE = "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6", "#eb6834"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": INK2, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})
def tidy(ax):
    ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True); ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
p = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True)
cut = pd.Timestamp("2019-01-01")

# 1 P&L (slide 23 right): 6.1 x 4.6
cum = p[["gross", "net"]].cumsum() * 100
fig, ax = plt.subplots(figsize=(6.1, 4.6), dpi=200)
ax.axvspan(cut, cum.index[-1], color="#f0efec", lw=0, zorder=0); ax.axvline(cut, color=INK2, lw=1, ls=(0, (3, 3)))
ax.axhline(0, color=INK2, lw=0.8)
for k, c, lab in [("gross", BLUE, "Gross"), ("net", ORANGE, "Net of costs")]:
    ax.plot(cum.index, cum[k], color=c, lw=1.6, label=lab)
    ax.annotate(f"{cum[k].iloc[-1]:+.0f}%", (cum.index[-1], cum[k].iloc[-1]), xytext=(4, 0), textcoords="offset points", va="center", fontsize=10, color=INK)
ax.text(pd.Timestamp("2018-06-01"), 0.97, "Train", transform=ax.get_xaxis_transform(), ha="right", va="top", fontsize=10, color=INK2)
ax.text(pd.Timestamp("2019-07-01"), 0.97, "Test", transform=ax.get_xaxis_transform(), ha="left", va="top", fontsize=10, color=INK2)
ax.set_ylabel("Cumulative P&L, % of long notional"); ax.xaxis.set_major_locator(mdates.YearLocator(4)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_xlim(cum.index[0], cum.index[-1] + pd.Timedelta(days=1300)); tidy(ax); ax.legend(frameon=False, loc="lower left", fontsize=10)
fig.tight_layout(); fig.savefig(OUT / "pnl.png"); plt.close(fig)

# 2 annual returns (slide 24 right): 5.9 x 4.4
yr = p.groupby(p.index.year)[["gross", "net"]].sum() * 100
fig, ax = plt.subplots(figsize=(5.9, 4.4), dpi=200)
x = np.arange(len(yr)); col = [ORANGE if v < 0 else BLUE for v in yr.net]
ax.bar(x, yr.net, color=col, width=0.75)
ax.axhline(0, color=INK2, lw=0.8); ax.axvline(list(yr.index).index(2019) - 0.5, color=INK2, lw=1, ls=(0, (3, 3)))
ax.set_xticks(x[::3]); ax.set_xticklabels(yr.index[::3]); ax.set_ylabel("Net return by calendar year, %")
for yv in [2020, 2025, 2006]:
    i = list(yr.index).index(yv); ax.annotate(f"{yr.net.loc[yv]:.0f}%", (i, yr.net.loc[yv]), xytext=(0, -12), textcoords="offset points", ha="center", fontsize=9, color=INK)
ax.text(list(yr.index).index(2019) - 0.3, ax.get_ylim()[1] * 0.95, "Test →", fontsize=10, color=INK2)
tidy(ax); fig.tight_layout(); fig.savefig(OUT / "annual.png"); plt.close(fig)

# 3 cost sensitivity (appendix): 9.4 x 4.2
cs = pd.read_csv(ROOT / "strategy/cost_sensitivity.csv"); cs = cs[cs.borrow_bp == 30]
nums = json.load(open(ROOT / "strategy/deck_numbers.json"))
fig, ax = plt.subplots(figsize=(9.4, 4.2), dpi=200)
for per, c, lab in [("train", BLUE, "Train 2002–2018"), ("test", ORANGE, "Test 2019–2026")]:
    d = cs[cs.period == per]; ax.plot(d.oneway_bp, d.net_sharpe, color=c, lw=2, marker="o", ms=5, label=lab)
    be = nums[f"breakeven_oneway_bp_{per}"]; ax.plot([be], [0], marker="D", color=c, ms=7)
    ax.annotate(f"break-even {be:.0f} bp", (be, 0), xytext=(8, 12) if per == "test" else (-10, 14), ha="left" if per == "test" else "right", textcoords="offset points", fontsize=10, color=INK)
ax.axhline(0, color=INK2, lw=0.8); ax.axvline(14, color=INK2, lw=1, ls=(0, (3, 3)))
ax.text(14.6, -0.95, "base case 14 bp\n(5 spread + 9 impact)", fontsize=10, color=INK2)
ax.set_xlabel("One-way trading cost, bp per $ traded (borrow 30 bp p.a.)"); ax.set_ylabel("Net Sharpe ratio")
tidy(ax); ax.legend(frameon=False, loc="lower left"); fig.tight_layout(); fig.savefig(OUT / "costs.png"); plt.close(fig)

# 4 FF5 exposures of the overlay (slide 9 right): 5.2 x 3.4
b = nums["ff5_betas_gross_full"]; t = nums["ff5_t_gross_full"]; ks = ["Mkt-RF", "SMB", "HML", "RMW", "CMA"]
fig, ax = plt.subplots(figsize=(5.2, 3.4), dpi=200)
ax.bar(ks, [b[k] for k in ks], color=BLUE, width=0.6)
for i, k in enumerate(ks):
    ax.annotate(f"{b[k]:+.2f}\n(t {t[k]:.1f})", (i, b[k]), xytext=(0, 6 if b[k] > 0 else -26), textcoords="offset points", ha="center", fontsize=9, color=INK)
ax.axhline(0, color=INK2, lw=0.8); ax.set_ylim(-0.5, 0.5); ax.set_ylabel("Overlay beta (daily, 2002–2026)")
ax.set_title(f"Residual factor exposure is small (R² = {nums['ff5_r2']:.2f})", fontsize=10, color=INK, loc="left")
tidy(ax); fig.tight_layout(); fig.savefig(OUT / "ff5_betas.png"); plt.close(fig)

# 5 example pair (slide 14): 9.6 x 5.1
bk = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_book.csv", parse_dates=["decision_date"])
tb = bk[bk.decision_date >= cut]
cnt = tb.groupby(["formation_id", "pair_id"]).agg(n=("side", "size"), sides=("side", "nunique")).reset_index()
pick = cnt[cnt.sides == 2].sort_values("n", ascending=False).iloc[0]
fid, pid = str(pick.formation_id), pick.pair_id
defs = pd.read_csv(ROOT / "spread_outputs_v2/pair_definitions.csv", dtype={"formation_id": str})
r = defs[(defs.formation_id == fid) & (defs.pair_id == pid)].iloc[0]
sm = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/derived/processed/security_master.parquet").set_index("id")["name"]
sp = pd.read_parquet(ROOT / "spread_outputs_v2/spreads.parquet", filters=[("formation_id", "==", fid), ("pair_id", "==", pid)]).sort_values("date")
z = (sp.set_index("date")["spread"] - r.ou_mu) / r.ou_sigma
fig, ax = plt.subplots(figsize=(9.6, 5.1), dpi=200)
form_end = pd.Timestamp(r.formation_end)
ax.axvspan(z.index[0], form_end, color="#f0efec", lw=0, zorder=0)
ax.text(z.index[0] + pd.Timedelta(days=10), 3.6, "Formation (pair selected on this data)", fontsize=10, color=INK2)
ax.text(form_end + pd.Timedelta(days=6), 3.6, "Trading window", fontsize=10, color=INK2)
mine = tb[(tb.formation_id.astype(str) == fid) & (tb.pair_id == pid)].set_index("decision_date")["side"]
dec = pd.DatetimeIndex(sorted(set(tb.decision_date[tb.formation_id.astype(str) == fid])))
for i, dd in enumerate(dec):
    if dd in mine.index:
        e = dec[i + 1] if i + 1 < len(dec) else z.index[-1]
        ax.axvspan(dd, e, color=BLUE if mine[dd] == 1 else ORANGE, alpha=0.22, lw=0)
ax.plot(z.index, z, color=INK, lw=1.3)
for lv in [2, -2]: ax.axhline(lv, color=INK2, lw=0.8, ls=(0, (3, 3)))
ax.axhline(0, color=INK2, lw=0.8)
ax.set_ylim(-4.2, 4.2); ax.set_ylabel("z = (spread − OU mean) / OU σ")
nA, nB = sm.get(r.id_A, r.id_A), sm.get(r.id_B, r.id_B)
ax.set_title(f"{nA} vs {nB} ({r.industry}); half-life {r.half_life:.0f} days, ADF p = {r.adf_p:.3f}", fontsize=11, color=INK, loc="left")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=BLUE, alpha=0.35, label=f"In long-spread book (long {r.id_A}, short {r.id_B})"),
                   Patch(color=ORANGE, alpha=0.35, label="In short-spread book")], frameon=False, loc="lower left", fontsize=10)
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y")); tidy(ax)
fig.tight_layout(); fig.savefig(OUT / "example_pair.png"); plt.close(fig)
print("example pair:", fid, pid, nA, nB, r.industry, round(r.half_life, 1), round(r.adf_p, 3), int(pick.n), "weeks")

# 6 pipeline (slide 13 bottom): 9.7 x 1.25
steps = ["US HC universe\n(PIT screen)", "FF5 residuals\n(252-day, t−1 betas)", "Residual spread\n(same GICS industry)",
         "Formation tests\n(ADF, half-life, cost)", "Weekly rank by −z\nlong 5 / short 5", "Trade next close\nequal weight"]
fig, ax = plt.subplots(figsize=(9.7, 1.25), dpi=200); ax.axis("off"); ax.set_xlim(0, 6); ax.set_ylim(0, 1)
for i, s in enumerate(steps):
    ax.add_patch(FancyBboxPatch((i + 0.04, 0.12), 0.86, 0.76, boxstyle="round,pad=0,rounding_size=0.06", fc="#f0efec", ec=INK2, lw=0.8))
    ax.text(i + 0.47, 0.5, s, ha="center", va="center", fontsize=8.5, color=INK)
    if i < 5: ax.annotate("", (i + 1.04, 0.5), (i + 0.9, 0.5), arrowprops=dict(arrowstyle="->", color=INK2, lw=1))
fig.subplots_adjust(0, 0, 1, 1); fig.savefig(OUT / "pipeline.png"); plt.close(fig)
print("ok")
