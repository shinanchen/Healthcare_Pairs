# Worked example: from data to result (QMIM health care pairs overlay)

**Note:** our mail server blocks code attachments, so the script ships as `worked_example_code.txt`. Rename it to `worked_example.py` before running. The notebook is omitted; it ran the same steps.


Companion to the two-page design review of 12 November 2026 (section 8). It runs the frozen design on one
development-period window: formation on 31 December 2009 (252 trading days from 2 January 2009) and trading from
4 January to 30 June 2010. One six-month window shows the mechanics; it is not evidence about the strategy.

## Run it (one command, about 1 to 2 seconds)

```
python worked_example.py
```

Python 3.12 with `requirements.txt` installed (for example `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt`,
then `.venv/bin/python worked_example.py`). The script writes `outputs/`, compares every CSV with `expected_outputs/`, prints
"ALL OUTPUTS MATCH" and exits 0, or names the files that differ and exits 1. With the project's environment the outputs
are byte-identical; with a fresh install of `requirements.txt` a few numbers differ in the 16th digit (a different
numpy build), so the check allows a relative difference of 1e-10. `worked_example.ipynb` runs the same code step by
step and is saved with its outputs.

## What happens, step by step

1. **Residuals.** `data/residuals_ff5.csv` holds daily Fama-French five-factor residual returns, already computed in
   the project: r minus the risk-free rate minus beta' x factors, with betas from days t-252 to t-1 shrunk 30% to the
   cross-section. The universe file lists the 81 names that pass the core screen at the formation date (market cap at
   least $2bn, price at least $5, 63-day median dollar volume at least $10m); 80 have the 200 residual days required.
2. **Pair selection.** Within each industry group, every pair's cumulative residual spread over the 252 formation days
   is tested: Dickey-Fuller t below -2.86, AR(1) half-life 5 to 63 days, and 1.5 spread sd at least twice a round-trip
   cost. Passing pairs are ranked by Dickey-Fuller t and taken with at most 2 per stock and 8 per industry, up to 20.
   Here 634 candidates, 64 pass, 20 selected on 28 stocks. The spread mean and sd are then frozen.
3. **Signal.** Each trading day the spread z-score uses the frozen mean and sd. Decisions are made at the last close
   of each week (26 decisions), traded at the next close, and earn from the day after.
4. **Baseline rule (rank buffer K = 10).** Pairs are ranked by abs(z); the sign of z sets the direction (short the rich
   leg, long the cheap one). A pair opens when it is among the 10 largest abs(z) and one of the 10 slots is free, and is
   held while its z, signed by the position, stays among the 2K = 20 most favourable of the 40 values +abs(z) and
   -abs(z) across the 20 pairs. Results do not depend on which stock is listed first. A leg missing 5 days in a row
   forces an exit. Also shown: the threshold extension (enter at abs(z) of 2 or
   more, exit at 0.5 or less, stop at 4, time stop max(10 days, 2 x half-life)) and the old 5 + 5 rule.
5. **Costs.** One-way cost per traded dollar is a half-spread plus impact: the larger of the 2009 median measured
   half-spread for the stock's industry and size bucket (`data/half_spread_2009.csv`) and a 5 / 10 bp floor, plus
   9 bp (large cap, at least $10bn) or 19 bp (small and mid). Borrow is 30 bp a year on short dollars. Median one-way
   cost here is 29 bp.
6. **Net P&L and statistics.** $1 long and $1 short per open pair, equal capital per slot (10 for the buffer and 5 + 5,
   20 for the threshold rule). Daily gross P&L uses total returns (`data/returns.csv`); net = gross - cost - borrow.
   Annualised mean (x 252), volatility (x sqrt 252), Sharpe, turnover and open pairs; "matched vol" rescales each
   book's net return to the lowest net volatility of the three (the threshold book's).

Result (also on the review page): buffer K = 10 gross -3.8%, costs plus borrow 2.5%, net -6.3% a year, net vol 16.1%;
threshold net -14.2%; old 5 + 5 (the 10 largest abs(z) each week) net -31.0%.

## Files

| File | Content |
|---|---|
| `worked_example.py` | The whole calculation, same code as the project's `scripts/design_review_example.py` with local paths |
| `worked_example.ipynb` | The same steps as a notebook, executed, outputs saved |
| `data/residuals_ff5.csv` | FF5 residual returns, 81 names, 2 Jan 2009 to 30 Jun 2010 (376 days: 252 formation, 124 trading) |
| `data/returns.csv` | Daily total returns of the 28 traded stocks, 4 Jan to 30 Jun 2010 (124 days) |
| `data/universe_2009-12.csv` | Eligible names at the formation: id, industry group, eligibility flag, size bucket. Row order sets which stock is leg a in each pair; results do not depend on it |
| `data/half_spread_2009.csv` | 2009 median closing half-spread (bp) by industry group and size, with the number of stocks behind each median |
| `outputs/`, `expected_outputs/` | `result_table.csv` (annualised statistics per rule), `summary.csv` (counts and windows), `selected_pairs.csv` (the 20 pairs with Dickey-Fuller t, half-life, mean and sd), `daily_<rule>.csv` (daily gross, cost, borrow, net, long exposure, turnover, open pairs), `example_pair_z.png` (z-score of the top pair) |

## Data, licensing and limits

The extract contains derived data only: residual returns, total returns, flags, a size bucket and aggregated
half-spreads. There are no prices, market caps, volumes, quotes or vendor files. The returns come from Yahoo Finance
adjusted closes (live names) and LSEG total returns (delisted names such as `AMLN.O^H12`: 12 of the 28 return series
and 30 of the 81 residual series); the residuals are computed
from them and the public Ken French factors. Yahoo and LSEG terms do not allow redistribution, so this package is for
the QMIM course submission only and should not be posted publicly. The half-spread medians are aggregated from Goldman
Sachs Marquee closing quotes. All dates are in the development period (2009 to mid-2010); nothing from 2019 or later
is included. The package covers only this one formation; the full development backtest (34 formations) needs the
project's data and is not reproducible from these files.
