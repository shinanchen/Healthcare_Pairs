# Cross-component implementation review

Review date: 2026-12-03. Scope: static review of the frozen protocol/configuration,
backtest, evaluator and runner, plus direct read-only checks of saved factor
panels and formation tables. No full experiment was rerun and no parameters
were selected during this review. The reviewer authored the factor module;
the backtest/evaluator review was independent of their implementation authors.

**Conclusion:** no blocking causal or accounting defect was identified in the
examined execution path. A subsequent source-quality audit found a material
calendar-construction defect in the supplied raw returns. The original raw run
is therefore a pre-correction diagnostic. See `docs/DATA_QUALITY.md` and the
separately frozen, original-adjusted-close correction for the result that should
lead interpretation. Implementation assurance is not proof of investment
performance or execution feasibility.

## Checked against the frozen specification

| Area | Finding and source |
|---|---|
| Raw input choice | Packaged returns equal the supplied `derived/processed/ret_daily.parquet` exactly after the stated date slice: 6,726 dates by 756 securities. The repaired cache, whose isolated-gap test examines next-session availability, was excluded before fitting. `prepare_inputs.py`, lines 28–66. |
| Factor construction | Decimal units; healthcare minus **total** market return; mapped French 49-industry minus French 12-industry healthcare return. The six-group mapping is fixed. `src/factor_model.py`, lines 34–50 and 124–145. |
| Coefficient timing | Trailing 252-session OLS, minimum 126 observed rows, intercept estimated but retained in residuals. Eligible shrinkage pools are established on the fit date; the complete coefficients and shrinkage targets are then lagged one session. No return/factor filling. `src/factor_model.py`, lines 173–225, 229–263 and 294–370. |
| Common sample | Both arms fit the same complete stock/factor rows and return the intersection of valid residual masks. The runner passes that shared mask, not a future eligibility screen, to both backtests. `run_extension.py`, `fit_factors`, `load_residuals` and `run_books`. |
| Formation gates | Latest universe snapshot dated on or before formation; 252 past residual sessions, minimum 200 valid observations; identical DF, half-life and cost hurdles; caps of 20 pairs, two appearances per stock and eight pairs per group. `src/backtest.py`, lines 138–195 and 489–517. |
| Signal semantics | Buffer uses ten slots and the oriented doubled-rank exit greater than 20. Threshold uses 20 fixed slots with the stated entry/convergence/stop/time rules. Ordinary decisions are weekly. Five consecutive unavailable residual sessions trigger forced exit decisions, including outside weekly rebalances. `src/backtest.py`, lines 215–284 and 482–550. |
| Execution timing | A close-d decision executes at close d+lag and starts earning the following session's close-to-close return. Missing-data exits obey the same delay. Predetermined window-end liquidation overrides orders and is charged. `src/backtest.py`, lines 319–389. |
| Accounting | Holdings drift between orders. Overlapping legs are netted by stock before transaction costs and borrow. Borrow uses preceding-close short exposure and elapsed calendar days/365. Empty slots are not redistributed. `src/backtest.py`, lines 343–408. |
| Secondary sizing/inference | Risk scales use strictly prior 63-session unit-book gross P&L and are applied to actual target holdings; trading costs are recomputed. Paired bootstrap samples identical date blocks for both arms. Funding uses previous-known rates and previous-close notionals. `src/evaluation.py`, lines 186–346; `run_extension.py`, `run_books` and `evaluate_books`. |

## Direct checks of the original raw-input outputs

- FF5 and FF5+2 panels both have **6,726 rows and 731 columns**, with identical
  ordered dates, securities and finite-value masks. The 25 unmapped securities
  are absent from both arms.
- Both contain **1,934,391 valid residual cells**; neither contains infinity.
  No valid residual occurs where that stock's raw return is missing.
- First valid residual date is **2001-01-02**; the fixed endpoint is
  **2026-09-30**. Diagnostics report no missing factor rows within this calendar
  and no rejected singular windows in either arm.
- Both rules have **50 formation windows**. Corresponding FF5/FF5+2 windows
  have equal dates, eligibility counts and candidate-pair counts. Eligible
  stocks range from 32 to 227; each arm selects between nine and 20 pairs.
- Configuration, protocol, factor-code and backtest-code hashes still match
  `pre_results_freeze.json` at review time. The recorded initial test run reports
  **30 passing tests**, including the worked-example signal comparison, causal
  timing, missing-data exits, accounting, factor units/shrinkage and inference.
  This review inspected that record; it did not launch an additional test run.

## Qualifications that must accompany interpretation

1. **Unavailable shrinkage pools:** the supplied eligibility panel first has an
   eligible stock on 2001-12-31. The preceding 499 sessions therefore have empty
   pools; whenever a fit exists, its raw slope is retained, as declared in the
   factor module. This affects early formation history identically in both arms.
   No future eligible stock is used to populate an earlier target.
2. **Missing-return accounting:** the ledger marks a held missing return at zero
   until delayed exit and records stale exposure. A simulated exit is not evidence
   that a delisted/illiquid position could have been closed at that mark. The
   published results must retain stale-exposure counts and this limitation.
3. **Data vintage:** supplied security classifications and universe construction
   are not a historical point-in-time reconstruction. Unmapped exclusions can
   introduce selection bias. French industry portfolios are proxies for the
   six groups, not exact group portfolios.
4. **Economic gates:** positive FF5+2-minus-FF5 differences alone do not establish
   profitability. Primary net excludes the separately reported funding layer;
   the 3.5% sizing target is not a guarantee of realized or combined-portfolio
   tracking error. Stress losses and concentration remain decision inputs.
5. **Research history and provenance:** 2019–2026 was previously inspected and
   must be described as retrospective follow-up. Conditional bootstrap intervals
   do not correct for the full historical search. The original freeze includes
   configuration, protocol, inputs, factor and backtest implementations; evaluator
   and runner final hashes belong in a separate final manifest, without rewriting
   the original freeze. The runner's hash was requested for that final manifest.

Evidence: `results/models/factor_diagnostics.json`, saved residual parquet files,
the four unit-book formation tables, `validation/tests_initial.txt`,
`validation/pre_results_freeze.json`, and the source files cited above.
