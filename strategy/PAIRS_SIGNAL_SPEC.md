# Pair selection and trading-signal specification

Version `pairs-rules-v1.1` (2026-10-29, US only), owner Shinan Chen. Code: `pairs_rules.py`; tests: `test_pairs_rules.py`
(10 tests, including no-look-ahead); first diagnostics: `run_train_diagnostics.py`.

Research question (scope: US only): for US health care stocks, does a pre-specified pairs rule trading mean
reversion in FF5 residual spreads (residuals against the US FF5 factors) add positive net active return as a
market-neutral overlay on MSCI World Health Care, out of sample and after costs?

Scope decision (2026-10-29): the study uses US stocks only. The ex-US data covers only today's large caps, which
adds survivorship bias, and ex-US industry cells are too small to pair. The benchmark stays MSCI World Health Care;
the overlay is US-only, and the benchmark exposure is held through futures/ETF as before.

## 1. Train / test split

| | Batches (formation date d) | Trading windows | Use |
|---|---|---|---|
| **Train** | 2001-12-31 … 2018-06-29 (34 batches) | 2002H1 … 2018H2 | every design choice and threshold |
| **Test** | 2018-12-31 … 2025-12-31 (15 batches) | 2019H1 … 2026H1 (+ 2026H2 partial to the last FF date, 2026-09-30) | run once with frozen rules |

* A batch belongs to train only if its **whole trading window ends by 2018-12-31**. The 2018-12-31 batch is a test
  batch: its formation uses 2018 data, which is known on the decision date, so this is not leakage.
* Rolling betas and residuals in the test period may use pre-2019 data (they are backward-looking); nothing
  estimated *on* test outcomes may feed back into the rules.
* This replaces `development_period: 2002–2014` / holdout 2015–2025 in the snapshot `config.yaml`. Because nobody
  has run a strategy on 2015–2025, moving the cut is allowed. Record the change and every rule variant tried on
  the training data in `CHANGELOG.md`; that count feeds the deflated Sharpe ratio.
* The test period covers COVID (2020), the 2021 biotech peak and the 2022 drawdown, so report it by year as well as
  in total.

## 2. Universe

At each decision date d:

1. The stock passes the point-in-time `elig_core` screen (mcap ≥ $2bn, price ≥ $5, ADV ≥ $10m) on the latest
   monthly observation on or before d.
2. US-listed stocks in the point-in-time US universe, including names delisted later. Both legs are in the
   same **GICS industry** (6-digit: Pharma, Biotech, Life Sciences Tools, HC Equipment & Supplies, HC Providers
   & Services, HC Technology). Unclassified names are excluded.
3. Factors: daily US FF5 research factors (`us_ff5`, Ken French).
4. Every distinct pair within each industry is a candidate. Candidates are not pre-filtered on correlation or
   later data.

Caveat to state in the write-up: GICS is current or proxy, not point-in-time history (see the snapshot README).
Foreign issuers with US listings (ADRs, such as SNY) are excluded, because their returns load on non-US factors.

## 3. Residuals

`u[i,t] = r[i,t] − RF[t] − β_used[i,t−1]' F_US[t]`: a 252-day rolling FF5 fit ending at t−1, needing at least
126 observations, with slopes shrunk 30% toward the US cross-sectional mean. This is
`qmim.models.ff.residual_returns(..., region="us")`, already saved as `residual_ff5_daily.parquet`.
Alpha is not subtracted.

## 4. Windows

* **Formation:** the 252 sessions ending at d. At least 240 must have both residuals, with no break in the
  cumulative path.
* **Trading:** the sessions from d+1 to the end of the sixth following month (June ↔ December). Batches are
  semi-annual; formation windows overlap, trading windows do not. All positions close by the window end.
* Robustness (train only): staggered monthly batches with six overlapping books (Gatev et al., 2006), and 126-day
  formation.

## 5. Spread

`S_t = Σ u_A − Σ u_B`, cumulated from a shared origin at the start of the formation window, with h = 1. It
continues without reset into the trading window, the same convention as `spread_outputs/`. With h = 1 the trade is
dollar-neutral: long $1 A, short $1 B. No hedge ratio is estimated on the spread level, which avoids a fitted
coefficient that would look better in-sample than it is.

## 6. Mean-reversion tests and pair selection (formation data only)

| Step | Rule | Why |
|---|---|---|
| ADF | ADF on S (constant, AIC lag choice, max 10 lags); p ≤ 0.05 | the residual spread should be stationary |
| OU fit | AR(1) on levels: S_t = c + φS_{t−1} + e. Requires 0 < φ < 1. μ = c/(1−φ), σ_eq = sd(e)/√(1−φ²), half-life = −ln2/lnφ | gives the z-score scale and the speed of reversion (Avellaneda & Lee, 2010) |
| Half-life | 5 ≤ HL ≤ 63 trading days | at least 5 days so bid-ask noise isn't traded as mean reversion; at most 63 days (half a window) so convergence is plausible before the window ends |
| Cost | (entry_z − exit_z)·σ_eq ≥ 2 × round-trip cost (4 × 14 bp) | the expected gain per trade covers at least twice its cost |
| Ranking | most negative ADF statistic first (ties: shorter half-life, then pair id) | |
| Caps | 20 pairs per batch; each stock in at most 2 pairs; at most 8 pairs per industry | limits concentration, mainly in Biotech |

Nothing used for selection is measured after d. The `first_missing_date` and `n_valid_follow_spread` columns in
`pair_definitions.csv` are retrospective and must never be used for selection. The code drops the package's
`formation_mu` / `formation_sigma` and re-estimates μ and σ from formation rows.

Not used: `event_calendar` and `loe_register`. They were assembled in 2026 and are not point-in-time, so filtering
on them would leak future information.

## 7. z-score

`z_t = (S_t − μ) / σ_eq`, with μ and σ_eq from the formation OU fit, frozen for the whole trading window.
Robustness option: re-estimate them daily on a trailing 252-day window ending at t.

## 8. Entry and exit

Signals are computed at the close of day t, using data up to and including t.

| Signal | Condition | Action |
|---|---|---|
| Enter short spread | z_t ≥ +2.0 (and < 4.0) | short A, long B |
| Enter long spread | z_t ≤ −2.0 (and > −4.0) | long A, short B |
| Exit (converged) | short: z_t ≤ +0.5; long: z_t ≥ −0.5 | flat; may re-enter later in the window |

One position per pair at a time. There are no new entries in the last two sessions of the window.

## 9. Forced exits

| Trigger | Rule | After the exit |
|---|---|---|
| Stop-loss | \|z_t\| ≥ 4.0 | pair blocked for the rest of the window |
| Time stop | held for max(10, ⌈2 × half-life⌉) sessions | re-entry only after \|z\| has returned to ≤ 0.5 |
| Jump / event | either leg has \|u_t\| ≥ 6 × its formation residual sd (M&A, trial readout, earnings shock) | blocked |
| Missing data / delisting | spread not valid (a leg has no return) | exit at the last valid price or the delisting return; blocked |
| Eligibility lapse | a leg fails `elig_core` at a monthly rescreen | blocked |
| Window end | last session of the trading window | all flat; nothing carries into the next batch |

## 10. Implementability: what is known when

| Quantity | Available at | Used for |
|---|---|---|
| Universe, industry, eligibility | latest month-end ≤ d | candidate set |
| Betas β_{t−1} | close t−1 | residual u_t |
| Formation statistics (ADF, μ, σ_eq, HL, residual sd) | close d | selection and z-scale, fixed for the window |
| z_t | close t | target position |
| Trade | **close t+1** (`EXEC_LAG = 1`) | the position decided at t earns from day t+2 |

The one-day lag means the price that triggers the signal is never the price traded at (Gatev et al.'s bid-ask
bounce point).

**Open assumption: factor returns on day t.** Ken French publishes daily factors with a lag of about a month. The
spec assumes F_t can be rebuilt from public data at the close, which is how a desk would run it. In the
write-up, state this and run one robustness test: during the trading window, replace F_t with tradable proxies
(a US index ETF for Mkt-RF; size/value/quality ETF spreads for the others).

`test_pairs_rules.py::test_signals_causal` scrambles every row after a cut date and checks that z, the target and
the position on or before the cut are unchanged. `test_formation_stats_ignore_trading_window` checks the same for
selection. Add a case for each later stage (sizing, costs).

## 11. Training-only calibration grid (pre-register before looking at results)

entry_z ∈ {1.5, 2.0, 2.5}; exit_z ∈ {0, 0.5}; jump_sigma ∈ {6, 8, ∞}; time stop ∈ {2, 3} × HL; n_pairs ∈ {10, 20, 30};
ADF p ∈ {0.05, 0.10}. Choose on **training net** information ratio of the overlay. Log all variants. The baseline in
this file is the default whatever the grid shows, unless a change is justified on training data.

## 12. First run on training data (US, 2002–2014 candidate spreads, 26 batches)

Diagnostics only; no returns or costs were computed. See `train_diagnostics_by_batch.csv`.

* About 8% of usable candidates pass ADF at 5%, not far above the 5% expected by chance when roughly 500–1,000
  pairs are tested per batch. Ranking by ADF statistic helps, but the key training check is whether pairs selected
  on formation data still revert in the trading window (measure the trading-window half-life of selected pairs
  against unselected ones).
* Selected pairs have a median half-life of 10.7 days (interquartile range 8.8–14.8).
* Of 314 entries: 153 time stops, 139 jump exits, 69 convergences, 41 stop-losses, 22 missing-data exits and 14
  window-end exits. At 6σ the jump rule fires often on health care earnings days, and 2 × HL may be too short.
  Both are in the grid above.
* In 2006H2–2008 and 2010H2–2014, only 8–16% of candidates have usable formation paths. This is the known
  holiday-row gap in raw prices, where a missing reopening-day return breaks the whole cumulative path. **It must be
  fixed before any backtest**, or selection is driven by data gaps.

## 13. Next steps

1. Fix the holiday-row returns, then rebuild US residuals and spreads for **2001–2026** (the current package
   stops at 2014).
2. Update the snapshot `config.yaml` (`development_period: ["2002-01-01", "2018-12-31"]`) and the CHANGELOG.
3. Leg sizing, costs (`config.yaml` grid plus 30–300 bp borrow) and scaling to the 3–4% TE budget are outside this
   spec. Monitor net FF5 betas at book level and hedge any market residual with XAV / FSTH futures.

References: Gatev, Goetzmann & Rouwenhorst (2006), *RFS*; Avellaneda & Lee (2010), *Quantitative Finance*.
