import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.dates as mdates, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
p = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_daily_pnl.csv", index_col=0, parse_dates=True)
s = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_summary.csv", index_col=0)
cum = p[["gross", "net"]].cumsum() * 100
SURF, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
C = {"gross": "#2a78d6", "net": "#eb6834"}
fig, ax = plt.subplots(figsize=(11, 5.6), dpi=160, facecolor=SURF); ax.set_facecolor(SURF)
cut = pd.Timestamp("2019-01-01")
ax.axvspan(cut, cum.index[-1], color="#f0efec", zorder=0, lw=0)
ax.axvline(cut, color=INK2, lw=1, ls=(0, (3, 3)))
ax.text(pd.Timestamp("2018-09-01"), 0.97, "Train", transform=ax.get_xaxis_transform(), ha="right", va="top", color=INK2, fontsize=9)
ax.text(pd.Timestamp("2019-04-01"), 0.97, "Test (out of sample)", transform=ax.get_xaxis_transform(), ha="left", va="top", color=INK2, fontsize=9)
ax.axhline(0, color=INK2, lw=0.8)
for k, lab in [("gross", "Gross"), ("net", "Net of costs")]:
    ax.plot(cum.index, cum[k], color=C[k], lw=2, label=lab, solid_capstyle="round")
    ax.annotate(f"{lab}  {cum[k].iloc[-1]:+.0f}%", (cum.index[-1], cum[k].iloc[-1]), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=9, color=INK)
ax.set_ylabel("Cumulative P&L, % of long notional (not compounded)", color=INK2, fontsize=9)
ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
for sp in ["top", "right", "left"]: ax.spines[sp].set_visible(False)
ax.spines["bottom"].set_color(INK2); ax.tick_params(colors=INK2, labelsize=9, length=0)
ax.xaxis.set_major_locator(mdates.YearLocator(2)); ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_xlim(cum.index[0], cum.index[-1] + pd.Timedelta(days=900))
leg = ax.legend(loc="lower left", frameon=False, fontsize=9, labelcolor=INK)
f = lambda col: s[col]
sub = (f"Sharpe gross / net: train {f('Train 2002-2018')['gross Sharpe']:.2f} / {f('Train 2002-2018')['net Sharpe']:.2f}, "
       f"test {f('Test 2019-Sep 2026')['gross Sharpe']:.2f} / {f('Test 2019-Sep 2026')['net Sharpe']:.2f}   |   "
       f"costs ≈ {f('Full')['costs %/yr']:.1f}% a year (14 bp one-way, 30 bp borrow)")
fig.text(0.06, 0.955, "FF5-residual pairs, weekly rebalance: long 5 / short 5 pairs by z-score, equal weight (US health care)",
         fontsize=12, color=INK, weight="bold", ha="left")
fig.text(0.06, 0.915, sub, fontsize=9, color=INK2, ha="left")
fig.text(0.06, 0.02, "Pool: 20 pairs per 6-month window selected on formation data (ADF p ≤ 0.05, half-life 5–63 days). Signal at Friday close, "
         "trade next close. Data to 30 Sep 2026.", fontsize=8, color=INK2, ha="left")
fig.subplots_adjust(left=0.07, right=0.93, top=0.87, bottom=0.1)
fig.savefig(ROOT / "strategy/pnl_weekly_top5.png", facecolor=SURF)
print("saved")
