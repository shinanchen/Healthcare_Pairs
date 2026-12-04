# FF5 + two healthcare factors: frozen experiment

This is a new controlled research extension reconstructed from the November 12
worked example. It is not a reproduction of an unavailable full team buffer
backtest, and is not a claim to have completed the group's entire final project.
The specification in `config.json` is recorded before fitting the two models or
observing this experiment's P&L. Prior group results are already known. This
freeze records a local workflow; it is not an externally registered experiment.

## Question and scope

Do a healthcare-relative factor and a within-healthcare industry-relative factor
improve net pairs-overlay performance compared with FF5, when the trading
mechanics, information dates, input universe and cost assumptions are shared?
The primary rule is the November 12 pure K=10 rank buffer. Threshold (20 fixed
slots) is a predeclared secondary control. No beneficial result is presumed.

## Inputs and information timing

Use the supplied `derived/processed/ret_daily.parquet`, truncated September 30,
2026, with no stock-return gap repair. The repository's repaired cache uses the
following day's data availability to identify isolated gaps, so that cache is
excluded from this experiment. A missing observed stock return remains missing
in factor fitting. Signal cumulative sums treat missing residual increments as
zero following the worked example; the ledger marks missing held returns at
zero, reports stale exposure, and triggers exits after five missing sessions.
These assumptions do not establish the realizability of an exit in an illiquid
or delisted security.

Use the same mapped securities, factor calendar and valid residual observation
mask for both arms. Shrinkage pools use monthly eligibility known by the fit
date, then are lagged with the fitted betas. Formation uses the latest recorded
month-end snapshot **on or before** the formation trading close. A month-end
label after a Friday/holiday formation date is not pulled backward. Security
classification is inherited from the supplied master, which is largely current
classification; this is not a point-in-time membership or GICS reconstruction.

## Factors and residuals

Both models fit stock excess returns using an intercept and trailing 252-session
OLS windows with at least 126 valid observations. Coefficients and shrinkage
targets are lagged one session. Both calculate `r - RF - lag(beta) * factors`;
the fitted intercept is deliberately retained in the residual, consistent with
the inherited research convention. FF5 slopes shrink 30% toward the eligible
cross-sectional mean within each fitted model. Extra slopes shrink 30% toward
their fixed proxy-bucket mean. The mapped seven-factor and five-factor fits use
identical row samples, and both outputs use the intersection of valid fit masks.
Singular/ill-conditioned fits are rejected and reported.

Added factors are French 12-industry Hlth minus total market return, and French
49-industry Drugs/MedEq/Hlth minus French 12-industry Hlth. Pharma/biotech map to
Drugs, equipment/tools to MedEq, services/healthcare technology to Hlth. These
are public industry portfolio proxies, not the exact six GICS group returns.
All seven slopes are re-estimated; saved FF5 residuals are not mechanically
adjusted by subtracting a common series.

## Formation, signals, execution and accounting

Form at June/December last trading closes using 252 residual sessions, requiring
200 valid observations per stock. Within-group pairs pass DF t < -2.86,
half-life 5–63 sessions and the worked-example 1.5 SD >= twice 56 bp round-trip
reference-cost hurdle. Rank by DF t, maximum 20 pairs, two per stock and eight
per group. The constant formation hurdle is preserved even when execution
costs for small/mid stocks are higher. Formation mean and sample standard
deviation remain fixed during each following six-month window.

The primary buffer opens among the ten largest absolute z scores, opposite the
spread sign, and holds until the oriented doubled rank exceeds 20. There is no
ordinary zero-crossing exit, stop or time limit for the buffer. The threshold
control enters at 2 <= |z| < 4, exits on convergence/crossing, |z| >= 4 or its
fixed half-life-based time limit. Both make ordinary decisions at the final
trading close of each week; forced missing exits follow the explicit missing
rule. A signal at close d trades at close d+1 and first earns close-to-close
P&L on d+2. Stress uses two-close delay.

Each active pair gets 1/slots long and 1/slots short in units of fixed reference
capital C. Empty slots remain unused. Holdings drift until the next order.
Overlapping stock legs are netted before trading costs, borrow and exposures.
The ledger charges predetermined window-end liquidations, including the final
evaluation endpoint. Report daily/arithmetic annual P&L divided by C, not CAGR
or a compounded investor NAV. One-way turnover is half the sum of absolute
net stock trades divided by C.

Cost floors: large-cap (snapshot market cap >= USD10bn) 5 bp half-spread + 9 bp
impact, other stocks 10 + 19 bp, on every net stock trade. Historical measured
spread coverage is not complete, so no claim is made that these floors equal
observed costs. Borrow is 30 bp p.a. on preceding-close short exposure, ACT/365.
The four fixed stresses are listed in `config.json`. They change executed
holdings/costs as appropriate, never the factor mapping or formation hurdle.

## Risk, funding and benchmark

The main comparison uses identical unit capital budgets. A secondary risk-sized
comparison estimates each unit book's gross volatility over the previous 63
sessions, lagged one day, and sets target scale = min(1, 3.5% / estimated vol).
No history or zero volatility means zero allocation. Scales apply to actual
target holdings at decision dates; trades, costs and borrow are recomputed.
This is an overlay-risk target, not a guaranteed realized volatility or a
3.5% total portfolio tracking-error guarantee.

Conditional funding uses prior-known GC repo +100 bp on marked long notional
and GC repo -50 bp on marked short notional, ACT/365. It is a marked-notional
research sensitivity, not observed broker terms or a full loan-principal cash
ledger. Primary net P&L already includes stock borrow but excludes this
conditional funding layer. Actual overlapping collateralized futures minus
MSCI World Health Care net-return observations provide a separate combined
tracking diagnostic. No full-NAV cash interest is added to `fut_tr` again.

## Inference and decision

Development: 2002–2018. Retrospective follow-up: 2019–September 30, 2026. The
latter has been viewed in earlier research; never label it untouched holdout.
Primary paired differences use a stationary block bootstrap (10,000 draws,
mean block 21 sessions, seed 20261203), and annual mean t statistics use a
Newey-West variance. Confidence intervals are conditional on this fixed
specification, not adjusted for the group's full research history. The
historical trial count is incomplete, so no definitive deflated-Sharpe claim
is made. Evaluate absolute profitability, paired improvement, turnover/costs,
regime and industry concentration, and the predeclared stresses. A positive
relative difference alone is not enough for an investable recommendation.

## Audit trail

`inputs/manifest.json` preserves source and packaged-input hashes.
`validation/pre_results_freeze.json` preserves the configuration, protocol,
inputs and factor implementation hashes before a real model fit. Subsequent
implementation fixes and final code hashes are recorded separately. Original
user-supplied repository files are not modified.
