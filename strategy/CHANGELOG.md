# Changelog

Every rule or data change after the spec was frozen goes here, including variants tried on training data
(`PAIRS_SIGNAL_SPEC.md` §1: the count feeds the deflated Sharpe ratio).

## 2026-12-02 — residual shrinkage target restricted to the eligible universe (data fix)

**Change.** The 30 % FF5 slope shrinkage in `build/step1_residuals.py` now pulls each stock toward the mean slope of
the point-in-time eligible universe (`elig_core`, latest month-end on or before t) instead of all 756 return columns.
Code: new optional `shrink_pool` argument in `qmim.models.ff.residual_returns` (default `None` keeps the snapshot's
saved residuals; `tests/test_ff.py::test_shrink_pool_excludes_outlier_from_target`).

**Why (data hygiene, decided before looking at results).** Non-eligible micro-caps carry bad prints: 265 daily returns
above +100 %, worst AONC.PK +19,900 % on 2026-07-30, rolling market beta ≈ 67. On 2026-08-31 this pulled the
cross-sectional mean market beta to 0.48 against a median of 0.58, shifting every stock's shrunk beta.

**Effect.** Residuals change by about 7 bp a day on average (same NaN pattern). Selected pairs are identical (943 of
943); z-scores change. Ranking book net Sharpe: train −0.34 → −0.31, test −0.07 → +0.05. Threshold book: train
−0.26 → −0.26, test +0.06 → +0.09. The test period had already been viewed, so this is not an out-of-sample gain.

**Files.** Rebuilt `spread_outputs_v2/`, `spread_outputs_v3_etf_buckets/`, all backtest CSVs, summary tables,
`deck_numbers.json`, `signal_stats.json` and `deck_charts/`. Previous versions: `archive_prepool/`,
`../spread_outputs_v2_prepool/`, `../spread_outputs_v3_etf_buckets_prepool/`,
`build/residual_ff5_daily_fixed_prepool.parquet`. The `.pptx` decks still show the pre-change numbers.

## 2026-12-02 — ranking vs threshold chart scaled by gross exposure (presentation fix)

`deck_charts/rank_vs_threshold.png` plotted raw cumulative net P&L, comparing a 2.0× gross book with a 0.41× one.
Each line is now divided by its average gross exposure. Per $1 of exposure the books end close together
(−50 % vs −49 % before the shrinkage fix).
