# Independent source-calendar correction review

Review date: 3 December 2026. Supplemental freeze:
`validation/calendar_repair_freeze.json`, recorded at
2026-12-03 01:15:48 UTC. The correction was specified after the original
raw-input results had been observed and before any corrected model fit or
corrected performance calculation. It is a documented audit amendment, not a
new holdout or a parameter search. The original experiment remains in
`results/`; corrected outputs are separate in `results/calendar_corrected/`.

## Input and timing assessment: passed

The correction is causally identified from current and earlier adjusted
closes. No future observation, next-day availability test, price interpolation,
unadjusted-price proxy, or arbitrary return-size cap enters the repair. The
output values are decimal total-return observations inferred from the supplied
split/dividend-adjusted close series.

The original source defect is visible in the unchanged repository at
`qmim_hc_snapshot_2026-10-28/qmim/universe/build.py`, function `daily_panels`:
it selects active names whose Yahoo tickers exist, calls
`adj.pct_change(fill_method=None)` on the mixed-market native date index, and
only subsequently filters dates. A non-US-market row retained in that native
index can contain no US-stock close. The next US session's return then becomes
missing even when both adjacent US-session adjusted closes are observed.

The supplemental repair requires all of the following:

1. The security belongs to the original Yahoo source branch, using the original
   active-status and ticker-presence rule.
2. Its original return is missing.
3. The immediately preceding native-panel row is outside the FF5 calendar and
   falls strictly between the preceding and current FF5 sessions.
4. Adjusted closes at both adjacent FF5 sessions are finite and positive.
5. Their ratio minus one is finite.

Preparation additionally verifies that the native predecessor price was
missing for every repaired cell. This distinguishes the demonstrated calendar
defect from ordinary stock-price gaps. An observed previous raw return is not
required: its own missingness does not invalidate today's two observed prices.
Three repaired cells have that circumstance.

## Independent source reconstruction

The review independently read the original native adjusted-close panel and
reconstructed the selection, native preceding dates, adjacent FF5-session
prices, repair mask and return formula, without using the repair function to
derive those expected values. Results:

| Check | Verified result |
|---|---|
| Original Yahoo source mapping | Exact match, 498 securities |
| Return calendar and columns | Unchanged: 6,726 sessions and 756 security IDs |
| Calendar match to FF5 | Exact |
| Input horizon | 3 January 2000 through 30 September 2026 |
| Packaged adjusted-close horizon | Same endpoint, no later dates |
| Observed original return values | All preserved bit for bit |
| Values outside the repair mask | All unchanged, including missing values |
| Stored mask versus independently derived mask | Exact match |
| Repaired values versus independently derived adjusted-close ratios | Maximum absolute difference 0 |
| Repairs with an observed native predecessor price | 0 |
| Nonfinite added returns | 0 |
| Supplemental frozen-file hash mismatches | 0 |

The review then separately called `repair_calendar_returns` using **only**
`inputs/returns.parquet`, `inputs/yahoo_adj_close_sessions.parquet` and
`inputs/yahoo_calendar_flags.parquet`. Both the corrected DataFrame and repair
mask exactly reproduce their packaged counterparts under
`pandas.testing.assert_frame_equal(..., check_exact=True)`. Reproducing the
corrected input therefore does not require downloading prices or access to the
original full native panel.

## Repair extent

The correction adds 27,837 observed return cells across 91 sessions, from
26 November 2010 through 8 September 2026. The maximum number of repairs on
one session is 493. Original missing cells decrease from 2,974,490 to
2,946,653; no originally observed value is replaced.

| Research period | Repaired return cells | Sessions with repairs |
|---|---:|---:|
| Development, 2002–2018 | 8,844 | 44 |
| Retrospective follow-up, 2019–30 September 2026 | 18,993 | 47 |

Source-implied additions range from approximately -80.00% to +394.38%. These
are the exact supplied adjusted-close ratios and are intentionally not
winsorized. The correction validates source identity, timing and arithmetic;
it does not independently authenticate every underlying corporate-action
adjustment or economic price move. Current/static source classifications and
the originally supplied monthly eligibility remain inherited.

## Method preservation and run integration

`run_data_robustness.py` verifies the original freeze and supplemental hashes,
loads the repaired panel, recomputes both residual models, and passes the
unchanged configuration to the existing 14-book runner. It uses the same
periods, factor proxies, paired-sample rules, formation and trading mechanics,
costs, risk-sizing rule, stress scenarios and statistics. Its provenance adds
the actual repaired-return hash and supplemental-freeze hash to both model and
run records. The original raw-input files and results are not replaced.

The independently inspected implementation uses current and prior values only.
Its packaged tests include a future-data perturbation check and checks for
unchanged observations, source exclusion, positive finite endpoints,
no multi-session price interpolation, and absence of an arbitrary return cap.
The implementation agent reports all five focused tests passing before the
supplemental freeze. This independent review did not rerun a model or backtest.

Evidence: `run_data_robustness.py`, `tests/test_data_repair.py`,
`inputs/calendar_repair_manifest.json`, `inputs/yahoo_source_map.csv`,
`inputs/yahoo_adj_close_sessions.parquet`, `inputs/yahoo_calendar_flags.parquet`,
`results/calendar_corrected/returns_repaired.parquet`,
`results/calendar_corrected/repair_flags.parquet`,
`results/calendar_corrected/repair_diagnostics.json`, and the supplemental
freeze.

## Completed corrected-result reconciliation: passed

The corrected 14-book run completed at 01:18:05 UTC. Independent read-only
checks on its saved outputs found:

- All 14 daily books have the same ordered 6,226-session index, nonnegative
  transaction/borrow costs and zero final gross exposure.
- Daily gross minus trading costs minus borrow equals daily net, with maximum
  discrepancy below 9.1e-16 in units of reference capital.
- For all six books with full holdings and trade records, prior holdings equal
  previous-close holdings exactly, and drifted prior holdings plus actual
  trades equal ending holdings exactly.
- The stock-level gross-P&L identity uses the **corrected** return panel and
  matches within 4.1e-16. Substituting the original raw returns does not satisfy
  that identity. The new run therefore uses the repaired input in the ledger,
  rather than merely updating factor estimation or the provenance label.
- The full records independently reproduce turnover and baseline calendar-day
  borrow. All trade-weighted fee rates are within the applicable 14–29 bp or
  19–39 bp ranges, subject to floating-point rounding.
- Recomputed all 28 summary rows directly from daily observations. Checked
  annual arithmetic means, sample volatility, Sharpe, cumulative P&L,
  initial-zero P&L drawdown, fee drag, turnover and average exposure agree within
  2.3e-16.
- All six conditional financing layers reproduce independently from lagged
  rates, lagged exposures and calendar-day accrual within 1.1e-16.
- Both unit-buffer group-attribution files reconcile to their books within
  7.4e-16. All four paired-comparison point estimates reconcile with their
  summary-table mean and Sharpe differences within 1.2e-16.
- The spread-only and borrow-only stresses preserve gross P&L and relevant
  unchanged cost/turnover components. The combined stress preserves the
  delay-only gross P&L and turnover. Added fee/borrow assumptions never improve
  daily net P&L in these same-holdings comparisons.
- Corrected model and run provenance both match the actual repaired input and
  supplemental-freeze hashes. All supplemental frozen-file hashes still match
  after completion.

No backtest, factor fit, bootstrap or alternative experiment was run by this
review. The checks used completed saved observations and independent arithmetic.

### Verified follow-up comparison

| Sizing | FF5 annual net mean | FF7 annual net mean | FF7 minus FF5 | Paired 95% interval for annual mean difference |
|---|---:|---:|---:|---:|
| Corrected unit buffer | 3.0610% | 8.0953% | +5.0343 percentage points | [-5.9571, 15.9699] percentage points |
| Corrected risk63 buffer | 0.2950% | 1.3449% | +1.0499 percentage points | [-1.1978, 3.3175] percentage points |

Corrected unit net Sharpes are 0.1479 and 0.3903; risk63 net Sharpes are 0.0753
and 0.3475. FF7-minus-FF5 Sharpe intervals are [-0.2819, 0.7929] and
[-0.3013, 0.8598], respectively. All four follow-up confidence intervals include
zero. Corrected development unit annual means remain negative: -3.1414% for FF5
and -2.5461% for FF7.

The sign reversal relative to the original raw-input experiment is material.
The original unit mean difference was -5.5804 percentage points; the corrected
difference is +5.0343. The original risk63 difference was -1.3652 points; the
corrected difference is +1.0499. The change follows a documented mechanical
source correction with both models refitted and the same rules rerun, not a
parameter change. Report the original comparison openly alongside the amended
lead result. The corrected positive point estimate is not statistically
established improvement and remains sensitive to the study's data and research
history limitations.

### Remaining stale held returns after correction

The following counts refer to **corrected unit books in the follow-up period**.
The denominator for the final column is the sum of preceding-close total gross
exposure over the same sessions. Exposure-days are not an estimate of lost P&L.

| Corrected book | Sessions with stale holdings | Stale stock-days | Stale gross exposure-days | Share of held gross exposure-days |
|---|---:|---:|---:|---:|
| FF5 unit | 23 | 23 | 2.899596 | 0.08026% |
| FF7 unit | 41 | 41 | 4.699640 | 0.12899% |

Neither corrected unit book has an entirely stale held-book session in that
period. Maximum stale marked gross exposure is 0.2 C for each arm. This is a
substantial reduction from the original raw-run shares of 1.9044% and 1.8150%,
but does not remove all missing-data or realizable-execution uncertainty.

### Benchmark diagnostic remains qualified

The calendar repair concerns the equity return input. It does not change the
supplied futures or MSCI series, so benchmark-only daily mismatch remains
5.2903% on 1,946 observations. The corrected benchmark-plus-sized-overlay
diagnostics are 6.6095% for FF5 and 6.5209% for FF7. The expiry settlement,
holiday expiry and missing-session qualifications documented in
`validation/integration_review.md` remain applicable. These values should stay
in a clearly qualified diagnostic appendix, not be presented as validated
tradable portfolio tracking errors.

Result evidence: `results/calendar_corrected/summary.csv`,
`paired_comparisons.csv`, `funding_summary.csv`, `combined_tracking_summary.csv`,
`run_provenance.json`, `models/residual_provenance.json`, and the book-level
daily, holdings, trades, attribution and financing files in that directory.
