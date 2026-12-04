# Independent integration and result review

Review date: 3 December 2026. Scope: the original frozen raw-input FF5 versus
FF5+2 experiment, its saved ledgers, summary tables, financing sensitivity and
combined tracking diagnostic. This review did not change inputs, parameters,
signals, accounting code or performance outputs and did not rerun a backtest.
It used independent arithmetic checks on the saved observations. The original
uploaded repository was read only.

The later, separately frozen source-calendar correction is reviewed in
`validation/calendar_repair_review.md`. This file's numeric findings refer to
the preserved original results at `results/`, not `results/calendar_corrected/`.

## Assessment

**The strategy result tables reconcile with their saved ledgers. No blocking
integration error was identified.** The FF7 extension did not improve the
primary follow-up point estimates, but the paired confidence intervals include
zero. Neither superiority nor statistically established inferiority should be
claimed from these intervals alone.

**The reported 5.2903% benchmark-only daily tracking error is an exact
calculation on the supplied series, subject to inherited settlement, roll and
calendar limitations.** It is a descriptive diagnostic, not a validated
continuous-exposure futures implementation or an established minimum tracking
error for an investable portfolio. Details appear below.

## 1. Completed experiment and accounting checks

All 14 books share the same 6,226-day ledger index: 4,279 development sessions
and 1,947 retrospective follow-up sessions. The underlying return and FF5 input
panels share exactly the same 6,726-session calendar. No extra holiday rows are
introduced into strategy execution by the raw-return panel.

For every book, daily net equals gross less stock trading costs and borrow;
fees are nonnegative; one-way turnover is half the sum of absolute net stock
trades; and ending gross exposure is zero. The largest daily reconciliation
residual was below 7.5e-16 in units of reference capital.

For all six books with full position and trade files, independently checked:

- Prior positions equal the previous close's positions exactly.
- Ending positions equal prior positions after return drift plus executed
  trades exactly.
- Gross P&L equals prior net stock positions times the observed stock returns,
  with the documented zero mark for missing returns.
- Turnover equals the absolute value of actual net stock trades summed across
  names, before division by two for the one-way convention.
- Baseline borrow equals prior net short exposure times 30 bp per annum times
  elapsed calendar days divided by 365.

Recomputed all 28 book/period summary rows directly from saved daily data:
arithmetic means, sample annual volatility, mean/volatility Sharpe, cumulative
P&L, initial-zero peak-to-trough P&L drawdown, annual fee drag, one-way turnover
and average gross exposure. Maximum discrepancies were numerical rounding
only: below 1.8e-15 for turnover and below 2.3e-16 for the other checked fields.
No CAGR or compounded investor NAV is used.

Both unit-buffer group-attribution files reconcile daily gross, trading costs,
borrow and net to the complete book, within 6.2e-16. Their six-group annual
totals also reconcile to the overall annual net mean. These are net-stock
contributions grouped by static source classifications, not causal factor
attribution.

Evidence: `results/*/daily.csv`, full-book `positions.parquet`,
`prior_positions.parquet`, `trades.parquet`, `results/summary.csv`,
`results/buffer_FF5_unit/group_attribution.csv`,
`results/buffer_FF7_unit/group_attribution.csv`, and
`results/group_attribution_summary.csv`.

## 2. Primary result and inference reconciliation

Retrospective follow-up: 2 January 2019 through 30 September 2026.
Values below are arithmetic annual P&L divided by fixed reference capital.

| Sizing | FF5 net mean | FF7 net mean | FF7 minus FF5 | Paired 95% interval for mean difference |
|---|---:|---:|---:|---:|
| Unit buffer | 4.9072% | -0.6732% | -5.5804 percentage points | [-17.6098, 6.4761] percentage points |
| Causal risk63 buffer | 1.3403% | -0.0249% | -1.3652 percentage points | [-3.9349, 1.2282] percentage points |

The follow-up net Sharpe ratios are 0.2576 versus -0.0339 for unit sizing and
0.3399 versus -0.0065 after risk sizing. The corresponding FF7-minus-FF5
Sharpe intervals are [-0.9186, 0.3280] and [-1.0163, 0.3212].

All four saved paired comparison point estimates, including development,
match the differences between the relevant summary-table annual means and
Sharpes to rounding error. Bootstrap output reports the frozen 10,000 paired
draws, mean block length 21 and seed 20261203, with all 10,000 Sharpe draws valid.
This review did not rerun the bootstrap. Its pure mathematical tests were
completed before performance evaluation; the evaluation module's 11 tests
passed. The intervals are uncentered percentile intervals, not null-imposed
p-values or adjustments for the group's prior research history.

Risk63 executes holding sizes based on lagged trailing unit-book gross
volatility; it does not multiply completed P&L by an ex-post window scaler.
Realized follow-up net volatility is 3.9431% for FF5 and 3.8540% for FF7.
The configured 3.5% is an overlay target, not a realized-volatility cap or a
total portfolio tracking-error guarantee.

Evidence: `results/summary.csv`, `results/paired_comparisons.csv`,
`results/*_risk63/decision_scale.csv`, `src/evaluation.py`,
`run_extension.py`, and `tests/test_evaluation.py`.

## 3. Predetermined costs, stresses and financing

Trade-weighted effective fees lie within 14–29 bp in baseline, delay-only and
borrow-only books, allowing rounding of less than 1e-11 bp. They lie within
19–39 bp when half-spreads are doubled. This is the intended calculation:
large-cap 5+9 becomes 10+9; other stocks 10+19 becomes 20+19. Doubling the
half-spread does not double the impact component or the entire fee.

For both factor arms, independently verified that:

- Doubling half-spreads leaves gross P&L, turnover and borrow unchanged and
  never increases daily net P&L.
- Hard-borrow assumptions leave gross P&L, turnover and trading costs unchanged
  and never increase daily net P&L.
- The combined stress has the same gross P&L and turnover as the two-close
  delay scenario, and its added cost and borrow assumptions never increase
  daily net P&L.

An added delay can improve or worsen realized gross P&L; it is not required to
worsen every sample result. The `buffer_*_combined` book names mean combined
execution/cost/borrow stress, not the benchmark-plus-overlay tracking
diagnostic.

Independently recalculated all six saved financing sensitivities from the
prior-close long and short exposures, prior-known annual-decimal GC repo rate,
and actual elapsed calendar days. Daily differences were below 1.1e-16.
Funding is applied before period slicing; the source percentage rate is divided
by 100 exactly once; no second cash return is added to collateralized futures.

For unit-buffer follow-up, the assumed financing layer changes annual net
means to 3.4980% for FF5 and -2.0690% for FF7. For risk63, they become 1.0331%
and -0.3106%. These are conditional marked-notional sensitivities using GC
repo +100 bp for longs and GC repo -50 bp for short rebates. They are not
observed broker terms or a complete loan-principal and margin cash ledger.

Evidence: `config.json`, the 14 daily files,
`results/*/funding_sensitivity.csv`, and `results/funding_summary.csv`.

## 4. Investigation of the 5.2903% benchmark tracking diagnostic

The saved combined-tracking files contain 1,946 shared daily observations.
Direct source checks reproduce every instrument and MSCI return to CSV
rounding error. The daily identities are:

`benchmark_mismatch = supplied collateralized XAV return - MSCI World HC NR`

`combined_active = benchmark_mismatch + sized net overlay`

The resulting benchmark-only sample standard deviation times sqrt(252) is
5.2903159%. Combined daily tracking errors are 6.6860415% with FF5 and
6.6217173% with FF7. These calculations are correct for the supplied inputs.
An earlier group's monthly or illustrative risk calculation is not an
interchangeable comparator for this daily, actual-overlay diagnostic.

### Material source qualification: expiry settlement and rollover

The largest absolute mismatch is 20 March 2020, a quarterly expiry date:

| Series | Daily change |
|---|---:|
| Supplied collateralized XAV | -0.0599% |
| MSCI World HC NR | -3.3361% |
| Supplied XLV return | -3.8420% |
| XAV minus MSCI | +3.2763 percentage points |

On the preceding session, the source reports front/next futures settlements of
832.8/829.2; on expiry, 832.3/795.9. The cash underlying changes from 828.54
to 794.76. The source computes expiry-day return from the front settlement,
then computes the next session's return using that next session's front
contract divided by the prior session's next contract. The next observation is
23 March, with front 757.1.

Thus the series combines expiry settlement and subsequent close observations
without demonstrating continuous close-to-close exposure through the expiry
session. This is consistent with a settlement-timing issue; the supplied files
do not independently establish every intraday settlement or execution time.
It must not be represented as an audited executable futures replication.

18 June 2026 is another large mismatch: XAV +0.0956%, MSCI -1.2397%, XLV
-0.8692%. The source still assigns a 19 June expiry, has no 19 June session,
and switches contract by 22 June. Its expiry helper explicitly uses third
Fridays without holiday adjustment. This is an additional inherited calendar
qualification.

20 March 2020 contributes 4.93% of the full sample's centered mismatch sum of
squares. All 29 recorded expiry sessions contribute 7.31%. These percentages
are diagnostics of the existing series; no observations were removed and no
replacement performance statistic was selected.

### Material source qualification: a missing futures session

18 September 2020 is present in the strategy and MSCI calendars but entirely
absent from the original futures panel. It is the sole omitted strategy day in
the combined diagnostic. The source's 21 September futures observation spans
17–21 September, whereas the MSCI daily return on 21 September spans
18–21 September. Joining by end date does not resolve that interval mismatch.

### Most large gaps are not confined to expiry

Several other large mismatches occur during March 2020 and April 2025, when
XAV closely tracks the supplied US XLV/S&P healthcare return but differs from
the global MSCI healthcare benchmark. On the 1,899 observations with all three
XAV, XLV and MSCI returns, XLV-minus-MSCI daily tracking error is 5.0868%,
while XAV-minus-XLV tracking error is 2.1241%. The components are correlated
and these volatilities must not be added. This diagnostic shows the headline
mismatch is not explained solely by one expiry anomaly.

Use the label **"supplied-series daily tracking diagnostic, subject to source
settlement/roll/calendar limitations."** These issues do not enter the
standalone FF5-versus-FF7 overlay means or bootstrap comparisons. They do
limit conclusions about total investable portfolio risk and benchmark
implementation.

Evidence: `results/combined_tracking_summary.csv`,
`results/buffer_FF5_risk63/combined_tracking.csv`,
`inputs/futures.parquet`, `inputs/benchmarks.parquet`; in the unchanged uploaded
repository, `qmim_hc_snapshot_2026-10-28/derived/processed/futures_xav_daily.parquet`
and `qmim_hc_snapshot_2026-10-28/qmim/data/futures.py` (expiry helper and return
construction).

## 5. Remaining stated research limitations and integrity

The use of supplied static classifications, unfilled observed stock-return
gaps, zero marks for stale held returns, assumed missing-data exits, and
unverified liquidity/borrow availability remains as disclosed in the frozen
protocol. For context, the follow-up unit books report stale held exposure on
80 FF5 sessions and 67 FF7 sessions. Average stale marked gross exposure is
0.0360 C and 0.0340 C, respectively. These are observable limitations of the
research ledger; the review does not infer that all such positions could have
been closed at the assumed marks.

Fixed-reference-capital cumulative losses or drawdowns can exceed 100% of C.
That arithmetic is not a compounded limited-liability investor NAV, and the
experiment does not implement a margin or capital-exhaustion rule. The paired
study therefore remains a research comparison, not an executable investment
recommendation or completion of the entire group's final project.

The runner's residual-reuse check now verifies the stored FF5 and FF7 residual
file hashes in addition to configuration, input-manifest and factor-code
hashes. The minor cache-integrity gap identified in the earlier review has
been addressed. No outcome-driven changes were requested by this review.
