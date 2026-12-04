# Source-calendar audit and correction

## Finding and reporting status

The supplied raw return panel contains systematic omissions on the first US
session after non-session dates included in the native Yahoo price panel. These
are material data-construction omissions, not just sporadic unavailable prices
for individual stocks. The raw-input frozen experiment is retained under
`results/` as the pre-correction diagnostic. The separately frozen rerun under
`results/calendar_corrected/` uses the source-calendar correction below and is
the lead research result **after an audit amendment**.

The correction was chosen after the raw-run results had been inspected. It is
not an untouched holdout or a new out-of-sample discovery. The original
configuration, original freeze and original results remain intact.

## Direct evidence for the mechanism

In the supplied repository, `qmim_hc_snapshot_2026-10-28/qmim/universe/build.py`
computes active-stock returns with `adj.pct_change(fill_method=None)` at line
148, before filtering the date calendar at lines 161–165. The native adjusted
close table has non-FF5-session rows with a few observed columns but missing
US-stock prices. The next valid US session consequently receives a missing
return even though both adjacent actual-session adjusted closes are observed.

For example, the source panel contains 2026-09-07 with three observed columns
and missing JNJ/PFE/MRK/UNH prices. The four stocks have observed adjusted closes
on both 2026-09-04 and 2026-09-08. Nevertheless, the raw return panel has **zero
observed securities across all 756 columns on 2026-09-08**. The same source
pattern is directly visible on 2025-11-27 followed by 2025-11-28 and on
2026-06-19 followed by 2026-06-22.

| Actual return date | Observed raw returns, all 756 columns | Original FF5 unit-book stale gross / fixed capital | Original FF5+2 unit-book stale gross / fixed capital |
|---|---:|---:|---:|
| 2025-11-28 | 17 | 2.057304 (entire held book) | 2.055311 (entire held book) |
| 2026-06-22 | 4 | 1.986892 (entire held book) | 1.895673 |
| 2026-09-08 | 0 | 1.803156 (entire held book) | 2.008324 (entire held book) |

The source builder's old repaired cache is not reused. Its isolated-gap test
examines the following session's return availability. The new correction has
no such future-data condition.

## Frozen mechanical correction

`validation/calendar_repair_freeze.json` was written at **2026-12-03 01:15:48
UTC**, before any corrected factor fit or corrected P&L. It records input and
implementation hashes and fixes the following method:

1. Identify actual Yahoo-source securities using the original builder's source
   rule: security-master status is active and its Yahoo ticker exists in the
   original adjusted-close panel. This yields 498 source columns. Existing
   LSEG/delisted-source returns are not replaced by guessed Yahoo mappings.
2. Align these source adjusted closes to the frozen FF5 session calendar **before**
   computing a return. Do not fill any missing price.
3. Repair only an originally missing return whose immediately preceding native
   source row is outside the FF5 calendar and strictly between the previous and
   current FF5 sessions. Require finite, positive adjusted closes at both of
   those adjacent actual sessions.
4. Set that cell to `adjusted_close[t] / adjusted_close[t-1 FF5 session] - 1`.
   This is a decimal return from the supplied dividend/split-adjusted price,
   not an unadjusted-price-return proxy. Preserve every originally observed
   return exactly.
5. Do not inspect a future price or return, do not impose a return-size cap,
   and do not require the previous raw return to exist. Three identified cells
   have a missing previous raw return but the two necessary adjacent adjusted
   closes are present. Their current-session return remains identifiable.

Preparation additionally verifies that the native predecessor price is missing
for **every** repaired cell, directly explaining its original omission. There
is no multi-session price bridge: both adjacent FF5-session prices must exist.

An unadjusted-price proxy had briefly been proposed before the original source
adjusted-close file was located. That proposal was superseded before it was
implemented or run. No results from that alternative were inspected.

## Correction coverage

| Measure | Count |
|---|---:|
| Original return panel | 6,726 sessions × 756 securities |
| Corrected cells | 27,837 |
| Sessions containing corrections | 91 |
| Development, 2002–2018 | 8,844 cells on 44 sessions |
| Retrospective follow-up, 2019–2026-09-30 | 18,993 cells on 47 sessions |
| Originally observed returns changed | 0 |
| Original missing cells | 2,974,490 |
| Missing cells remaining after correction | 2,946,653 |
| First / last repaired session | 2010-11-26 / 2026-09-08 |

The exploratory count before requiring positive endpoints was 27,885; the final
frozen count is 27,837. No zero or negative adjusted-price endpoint is accepted.
Corrected source returns range from approximately -80.0% to +394.4%. No clipping
was introduced to optimize results. These observations retain the supplied
vendor data's quality limitations; “calendar corrected” does not mean every
individual historical print has been independently certified.

## Exposure affected in the original raw-input run

Stale exposure is the absolute preceding-close stock notional whose current
return is missing, divided by fixed capital. Exposure-days sum this quantity
over sessions; they are **not** a dollar loss estimate. The missing economic
P&L cannot be inferred from a zero mark alone.

| Window / unit buffer | Sessions with stale held returns | Stale stock-days | Stale gross exposure-days | Share of all held gross exposure-days |
|---|---:|---:|---:|---:|
| Full 2002–2026, FF5 | 161 | 1,159 | 128.6642 | 1.1200% |
| Full 2002–2026, FF5+2 | 186 | 1,183 | 131.6881 | 1.1473% |
| Follow-up 2019–2026, FF5 | 80 | 632 | 70.1121 | 1.9044% |
| Follow-up 2019–2026, FF5+2 | 67 | 615 | 66.1668 | 1.8150% |

Both original unit books had three entirely stale held-book sessions in the
follow-up period. Their dates differ by one session, so the common data defect
does not imply that its effect cancels in the model comparison.

## Scope of the amended rerun

The amendment refits exactly two factor models and reruns the **same 14-book
matrix**: FF5/FF5+2 under unit buffer and threshold rules, the two causal 63-day
risk-sized buffer books, and both arms under each of the four previously fixed
stresses. Development/follow-up dates, mappings, coefficient shrinkage, pair
selection, cost assumptions, execution delays, bootstrap settings and evaluation
rules are unchanged. This is a paired data-bug rerun, not a new parameter search.

The supplied universe and eligibility snapshots remain unchanged. In particular,
eligibility observation counts originally constructed from raw returns are not
rebuilt. The same inherited universe is applied to both corrected arms with the
same as-of timing. Current classifications, missing historical membership,
excluded unmapped names, source revisions, unverified borrow availability and
assumed fills remain limitations. Non-calendar gaps retain the previously
declared missing-data treatment and are reported separately in the ledgers.

## Material effect on the research conclusion

The corrected 14-book run completed at 2026-12-03 01:18:05 UTC. The directional
point comparison **reverses** after the source-calendar correction; the repair
does not merely confirm the original raw-input result.

| Follow-up, 2019–2026-09-30 | Raw FF5 | Raw FF5+2 | Corrected FF5 | Corrected FF5+2 |
|---|---:|---:|---:|---:|
| Unit buffer, net annual arithmetic P&L / fixed capital | 4.9072% | -0.6732% | 3.0610% | 8.0953% |
| Unit buffer, net Sharpe | 0.2576 | -0.0339 | 0.1479 | 0.3903 |
| Causal risk-sized buffer, net annual arithmetic P&L / fixed capital | 1.3403% | -0.0249% | 0.2950% | 1.3449% |
| Causal risk-sized buffer, net Sharpe | 0.3399 | -0.0065 | 0.0753 | 0.3475 |

For the corrected unit buffer, FF5+2 minus FF5 is **+5.0343 percentage points**
per year, with paired 95% bootstrap interval **[-5.9571, +15.9699] percentage
points**. The corrected risk-sized difference is **+1.0499 percentage points**,
with interval **[-1.1978, +3.3175]**. Both intervals include zero. The appropriate
conclusion is a favorable corrected point estimate with substantial uncertainty,
not established superiority or an investment recommendation.

The correction changes factor estimation, historical residuals, selected pairs
and subsequent trading paths as well as the missing-date marks. These differences
therefore cannot be interpreted as a direct estimate of P&L lost on blackout
days alone. The sign reversal demonstrates why source-calendar validation is a
substantive requirement. The correction is justified by the observed source
mechanism and was frozen before these new results were computed.

The corrected factor panels contain 1,962,188 matched valid residual cells for
both arms, compared with 1,934,391 before correction. Diagnostics continue to
report identical masks and no rejected singular windows. Source values,
historical classification and execution assumptions remain conditional inputs.

## Reproduction evidence

- `run_data_robustness.py` performs the preparation, validates the separate
  freeze, and runs the unchanged experiment with corrected returns.
- `inputs/calendar_repair_manifest.json` records original-source and packaged
  hashes without altering `inputs/manifest.json`.
- `inputs/yahoo_adj_close_sessions.parquet`,
  `inputs/yahoo_calendar_flags.parquet` and `inputs/yahoo_source_map.csv` contain
  the minimal source data and native-calendar evidence needed to reproduce
  the corrected panel without a new download.
- `results/calendar_corrected/returns_repaired.parquet`, `repair_flags.parquet`,
  `repair_by_date.csv` and `repair_diagnostics.json` identify the corrected cells.
- Five focused tests verify exact observed-return preservation, source selection,
  session adjacency, causal invariance, price validity and absence of an
  arbitrary return cap. They passed before the amendment was frozen.
- Corrected model/run provenance records both the actual corrected-return hash
  and the amendment-freeze hash. The original run's artifacts remain available.
