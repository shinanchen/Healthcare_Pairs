# FF5 + 2 Healthcare Pairs Extension
Calendar-corrected retrospective comparison | Haoran's research contribution | 3 December 2026

> **Finding: the corrected extension improves point estimates; superiority is not statistically established.** The controlled comparison uses a targeted, documented return-calendar repair after an audit of the initial frozen run. Both the original and corrected results are retained. This is retrospective research, with remaining source, classification and execution limitations; it is not a validated live trading record.

In the primary absolute-z rank-buffer strategy, the retrospective follow-up sample (2 January 2019 to 30 September 2026; 1,947 sessions) produces annual net P&L/C of **3.0610% for FF5 and 8.0953% for FF5 + 2**. The corresponding net Sharpe ratios are 0.148 and 0.390. These are fixed-capital arithmetic research statistics, not compounded investor returns. [S4]

| Follow-up primary unit buffer | FF5 | FF5 + 2 |
| --- | --- | --- |
| Annual gross P&L/C | 8.0638% | 13.2660% |
| Annual trading + borrow cost/C | 5.0027% | 5.1707% |
| Annual net P&L/C | 3.0610% | 8.0953% |
| Annual net P&L volatility | 20.700% | 20.743% |
| Net Sharpe (annual mean / volatility) | 0.148 | 0.390 |
| Annual one-way turnover / C | 10.488x | 10.859x |

Source: results/calendar_corrected/summary.csv, buffer_FF5_unit and buffer_FF7_unit, followup. Net includes trading and borrow; financing is separate. [S4]

The extension's gross-P&L gap is +5.20 pp per year, whereas its annual cost drag changes by only +0.17 pp. Thus the observed net improvement is mainly a gross-P&L result; the additional cost drag is much smaller. Similar turnover also gives no evidence that the additional factors reduce implementation burden. [S4]

The paired annual mean difference (FF5 + 2 minus FF5) is +5.03 pp. Its conditional 95% stationary-bootstrap interval is [-5.96, +15.97] percentage points and contains zero. The study therefore does **not** establish statistically significant inferiority or superiority. The corrected findings support further research, with insufficient evidence for a definitive superiority claim or a deployment recommendation. [S5]

**Scope.** This deliverable reconstructs the November 12 trading semantics and implements a controlled factor extension in an isolated package. It does not reproduce an unavailable full-team final buffer run, certify all group deliverables, or modify the supplied original repository. The calendar correction was specified after the raw run but before corrected fitting or P&L, with no strategy parameter changes. The follow-up period had already been examined in earlier research; it is not an untouched holdout. [S1, S8]

Unless explicitly labeled original/raw, every performance table and figure in this report uses results/calendar_corrected/. The original comparison and the material direction reversal are shown in Section 7.


## 1. Matched research design and factor construction

**Research question.** Do a healthcare-relative factor and a within-healthcare industry-relative factor improve pairs-overlay performance when both arms share stock observations, formation dates, eligibility, trading rules, execution timing, budgets and costs? The factor specification is the intended intervention. Different residuals may produce different selected pairs; holding the exact pair set fixed would answer a different question. [S1]

### Public portfolio proxies, fixed before this run

```text
Healthcare factor = FF12 Hlth - (Mkt-RF + RF)
Industry factor = mapped FF49 industry - FF12 Hlth
```

| Supplied healthcare groups | FF49 proxy | Added industry factor |
| --- | --- | --- |
| Pharmaceuticals; biotechnology | Drugs | FF49 Drugs - FF12 Hlth |
| Medical technology; life science tools | MedEq | FF49 MedEq - FF12 Hlth |
| Health care services; health care technology | Hlth | FF49 Hlth - FF12 Hlth |

FF12 Hlth is the broad healthcare portfolio; FF49 Hlth is a distinct portfolio in the 49-industry system. The six supplied groups share three proxy buckets. These French industry portfolios are public proxies, not an exact historical reconstruction of six GICS portfolios. Packaged provenance records a 28 October 2026 retrieval and a 30 September 2026 endpoint. All internal daily-return inputs are decimals. [S2, S3]

### Estimation and information timing

Each stock's excess return is fitted by rolling OLS with an intercept over 252 calendar trading sessions, requiring at least 126 complete observations. All slopes are re-estimated in each arm. FF5 slopes shrink 30% toward the eligible cross-sectional mean within that fitted model; the two extra slopes shrink 30% toward their fixed proxy-bucket means. Pool membership is known at the estimation date. The completed coefficients and targets are lagged one session before residual construction. [S1, S3]

```text
Residual(i,t) = r(i,t) - RF(t) - beta(i,t-1)' factors(i,t)
```

The fitted intercept is deliberately retained in the residual rather than subtracted, matching the inherited research convention. The FF5 and FF5+2 fits use the same complete observation rows and publish the intersection of valid residual masks. The extension is not created by mechanically subtracting a common industry-return series from already-saved FF5 residuals. Ill-conditioned or singular fits would be rejected. [S1, S3]

### Matched observations and source restrictions

The return panel contains 756 security columns over 6,726 dates from 3 January 2000 to 30 September 2026. Both factor outputs retain 731 mapped securities and 1,962,188 valid residual cells; masks are identical and no singular fit is reported. Twenty-five unmapped return identifiers, including retired securities, are excluded from both arms. Equal exclusions improve comparability but do not remove survivorship or classification bias. [S2, S3, S8]

The source eligibility panel has no eligible stock before 31 December 2001. Consequently the preceding 499 sessions have empty shrinkage pools; available fitted slopes remain unshrunk. No later member is inserted into an earlier pool. Formation uses the latest recorded month-end snapshot on or before the formation trading close, which can conservatively select the previous month. [S1, S8]


## 2. Formation, execution and fixed-capital accounting

### Pair formation and trading signals

| Component | Frozen specification |
| --- | --- |
| Formation schedule | Last June/December trading closes; 50 windows, from 31 Dec 2001 through 30 Jun 2026. |
| Candidate spread | Within the same supplied industry group; 252 cumulative-residual sessions; at least 200 valid residual observations per stock. |
| Statistical filters | Dickey-Fuller-with-intercept t < -2.86; estimated half-life between 5 and 63 sessions; fixed formation mean and sample SD. |
| Economic hurdle | 1.5 spread SD >= 2 x 56 bp reference round-trip cost; kept fixed under all execution-cost stresses. |
| Selection and caps | Rank by DF t; at most 20 pairs, two appearances per stock and eight pairs per industry group. |
| Primary buffer | Ten fixed slots. Enter among the ten largest absolute z scores, against spread sign; exit when oriented doubled rank exceeds 20. |
| Secondary threshold | Twenty fixed slots. Enter at 2 <= abs(z) < 4; convergence/crossing exit at abs(z) <= 0.5 or sign crossing; stop at abs(z) >= 4; time limit max(10, ceil(2 x half-life)). |

The primary buffer has no ordinary zero-crossing, stop-loss or half-life time exit. Source: frozen protocol/configuration and backtest implementation. [S1, S8]

Ordinary decisions occur at the final trading close of each week. A decision at close d executes at close d+1 and first earns close-to-close P&L on d+2. The delay stress executes at d+2. Five consecutive unavailable residual sessions trigger a forced-exit decision, including between weekly decisions, with the same execution delay. Predetermined six-month endpoints and the final evaluation endpoint liquidate positions at the closing mark and incur costs. [S1, S8]

### Exposure and costs are charged to actual stock positions

An active pair receives 1/slots long and 1/slots short per fixed reference capital C. All ten buffer slots occupied therefore target one unit long plus one unit short before stock netting. Empty budgets are not redistributed. Holdings drift with returns between orders; overlapping stock legs are netted before transaction costs, borrow and exposure are calculated. One-way turnover is half the sum of absolute net stock orders divided by C. [S1, S8]

| Snapshot size | Half-spread | Impact | Base cost / net stock order |
| --- | --- | --- | --- |
| Market cap >= USD 10bn | 5 bp | 9 bp | 14 bp |
| Other / missing size | 10 bp | 19 bp | 29 bp |

Borrow costs are 30 bp per year on preceding-close short market value using actual calendar days/365. These are specified cost floors, not complete historical measured spreads. The fixed formation hurdle does not rise with the higher small/mid-cap execution cost. After the targeted calendar correction, any remaining missing stock return is excluded from model fitting; cumulative signals treat missing residual increments as zero, and the ledger marks held missing stock returns at zero until an exit. The repair and remaining limitations are documented in Sections 7 and 8. [S1, S8, S10]

**Reporting convention.** Daily P&L is divided by fixed C; annual means are 252 times daily mean, volatility is daily sample SD times sqrt(252), and the reported Sharpe is annual mean divided by that volatility. Cumulative P&L is an arithmetic sum. A value below -100% of C is possible in this fixed-notional research ledger and is not a simulated limited-liability investor NAV. [S4, S8]


## 3. Primary results and conditional inference

| Primary unit buffer | FF5 annual net | FF5+2 annual net | Net Sharpe: FF5 / FF5+2 |
| --- | --- | --- | --- |
| Development: 2002-2018 | -3.141% | -2.546% | -0.245 / -0.188 |
| Follow-up: 2019-Sep 2026 | 3.061% | 8.095% | 0.148 / 0.390 |

Development: 4,279 sessions; follow-up: 1,947 sessions. Calendar-corrected retrospective results; periods are not pooled for inference. [S4]

![Figure 1. Net P&L is summed without compounding. The shaded sample is an observed retrospective follow-up, not a pristine test. All curves inherit the source-return qualifications. [S4, S10]](../results/calendar_corrected/figures/01_cumulative_net_pnl.png)

Figure 1. Net P&L is summed without compounding. The shaded sample is an observed retrospective follow-up, not a pristine test. All curves inherit the source-return qualifications. [S4, S10]

Both arms lose money in development after specified costs, with a smaller loss for FF5+2. Both become positive in follow-up, when the extension's point estimate is higher. The change between periods and the large cumulative path swings argue against treating one period's mean as a stable expected payoff. The primary follow-up net-P&L drawdowns are -36.57% of C for FF5 and -36.95% for FF5+2; these are drawdowns in arithmetic cumulative P&L, not compounded wealth. [S4]

| Paired follow-up estimate | FF5+2 minus FF5 | 95% interval |
| --- | --- | --- |
| Annual net mean difference | +5.03 pp | [-5.96, +15.97] pp |
| Net Sharpe difference | 0.242 | [-0.282, +0.793] |

Inference uses 10,000 paired circular stationary-bootstrap draws, mean block length 21 sessions, seed 20261203, and uncentered percentile intervals. The paired Newey-West mean-difference t statistic is 0.852 with 7 lags. Intervals are conditional on this fixed specification; they do not correct for prior research, omitted source returns or classification bias. The group's full historical trial count is unavailable, so no definitive deflated-Sharpe result is claimed. [S5, S8]


## 4. Secondary sizing, funding and threshold control

### A causal sizing target is not a realized risk guarantee

The secondary buffer comparison estimates gross unit-book volatility over the previous 63 sessions, lags the estimate one day, and sets scale = min(1, 3.5% / estimated volatility). Inadequate history or zero estimated volatility gives zero allocation. The scale changes actual decision-date positions; trading costs and borrow are recalculated from the resulting trades. This is not ex-post multiplication of a completed P&L series. [S1, S8]

| Follow-up 63-session sizing | FF5 | FF5 + 2 |
| --- | --- | --- |
| Annual net P&L/C | 0.2950% | 1.3449% |
| Realized annual net volatility | 3.917% | 3.870% |
| Net Sharpe | 0.075 | 0.348 |
| Annual one-way turnover/C | 2.293x | 2.379x |
| Annual net after conditional funding | 0.0216% | 1.0620% |

Calendar-corrected secondary results. Realized volatility need not equal the 3.5% signal target. [S4, S6]

The risk-sized paired annual net difference is +1.05 pp, with a 95% interval of [-1.20, +3.32] pp. This interval also includes zero. The target controls an estimated overlay gross-P&L risk measure; subsequent returns, weekly adjustments, costs and drift affect realized net volatility. It does not guarantee 3.5% total portfolio tracking error. [S5]

### Funding is a transparent conditional sensitivity

Primary net already deducts stock borrow, but excludes a separate financing layer. The funding sensitivity charges the preceding known GC repo rate plus 100 bp on prior marked long notional and credits repo minus 50 bp on prior marked short notional, using actual days/365. The source annual percentage rate is converted to a decimal before accrual. These are assumed marked-notional terms, not observed broker quotes or a full loan-principal cash ledger. [S1, S6, S8]

For the primary unit books, adding this layer changes follow-up annual net P&L/C to 1.679% for FF5 and 6.699% for FF5+2. Funding therefore matters to absolute feasibility even when the paired factor comparison is little changed. [S6]

### The predeclared threshold rule points in the same direction

| Twenty-slot threshold control | FF5 annual net | FF5+2 annual net | Net Sharpe: FF5 / FF5+2 |
| --- | --- | --- | --- |
| Development | -3.880% | -2.421% | -0.882 / -0.562 |
| Followup | 0.561% | 1.617% | 0.084 / 0.245 |

Both threshold arms have positive follow-up net P&L after specified costs, with a higher point estimate for FF5+2. The extension also loses less in development. This predeclared secondary result supports the direction of the buffer comparison, but it uses the same sample and is not an independent replication. It does not replace the primary rule after inspection. [S1, S4]


## 5. Predeclared execution and cost stresses

| Follow-up unit-buffer scenario | FF5 annual net | FF5+2 annual net |
| --- | --- | --- |
| Base case | 3.061% | 8.095% |
| +1 close execution delay | 3.564% | 7.842% |
| Double half-spread | 1.416% | 6.392% |
| Borrow 300 / 100 bp | 1.836% | 6.765% |
| All three stresses | 0.715% | 4.830% |

![Figure 2. All predeclared stresses use the same unit-budget buffer design and corrected return sample. These are source-conditional scenario results, not worst-case loss estimates. [S1, S4, S10]](../results/calendar_corrected/figures/04_followup_stress_net_pnl.png)

Figure 2. All predeclared stresses use the same unit-budget buffer design and corrected return sample. These are source-conditional scenario results, not worst-case loss estimates. [S1, S4, S10]

The delay moves execution from the next close to the second close. The spread stress doubles the half-spread only, leaving impact unchanged: large-cap costs become 19 bp and other costs 39 bp per net stock order. The borrow stress is 300 bp annually for biotechnology shorts and 100 bp for other shorts. The combined scenario applies all three. Factor mapping, statistical formation filters and the baseline formation-cost hurdle remain fixed; cost repricing is not an opportunity to select a new strategy. [S1]

Both models retain positive net P&L under every listed follow-up stress, and FF5+2 has the higher point estimate in each. Extra delay slightly improves FF5 but worsens FF5+2, illustrating that a delay is a path-dependent perturbation rather than a monotone fee. This does not justify choosing the more favorable delay retrospectively. The combined stress lowers FF5+2 from about 8.10% to 4.83% annual net P&L/C before the separate financing layer. Stress robustness is encouraging within the specified scenarios, but is not an uncertainty interval or a guarantee of live profitability. [S4, S10]


## 6. Industry and calendar concentration

![Figure 3. Net industry contributions sum to strategy net P&L/C. Static source group labels are used; stock-level trading and borrow costs are allocated to each industry. [S7]](../results/calendar_corrected/figures/03_followup_industry_contributions.png)

Figure 3. Net industry contributions sum to strategy net P&L/C. Static source group labels are used; stock-level trading and borrow costs are allocated to each industry. [S7]

FF5+2's positive net P&L is concentrated in biotechnology, with positive pharmaceuticals and medical-technology contributions. Its biotechnology contribution is +6.09 pp/year, medical technology contributes +1.41 pp, and tools -1.90 pp; services contribute +0.31 pp versus FF5's +2.12 pp. Tools remain a detractor and the source health-care-technology group contributes zero in both arms. Contributions describe realized strategy exposures and outcomes; they are not causal estimates of sector-level skill. [S7]

| Calendar segment | Sessions | FF5 annualized net | FF5+2 annualized net |
| --- | --- | --- | --- |
| 2019 | 252 | 15.85% | 13.32% |
| 2020 | 253 | -28.30% | -6.80% |
| 2021 | 252 | 13.93% | 23.02% |
| 2022 | 251 | 0.22% | -15.68% |
| 2023 | 250 | 13.94% | 10.48% |
| 2024 | 252 | -15.41% | 21.30% |
| 2025 | 250 | 8.68% | 0.51% |
| 2026 through Sep | 187 | 20.25% | 22.19% |

Annualized arithmetic means, not compounded yearly returns. The 2026 row covers 187 sessions through 30 September and is not a full-year forecast. [S7]

Relative performance is uneven: FF5+2 wins in 2020, 2021, 2024 and partial 2026, but trails in 2019, 2022, 2023 and 2025. Selecting favorable years after inspection would overstate reliability. The calendar correction is included; the remaining source qualifications still apply. [S7, S10]


## 7. Audited calendar correction and preserved raw run

> **The corrected result is the lead research result.** The original raw-input experiment remains available as an audit record. A demonstrable upstream calendar defect was repaired under a separate amendment frozen before corrected fitting or P&L. No strategy parameter, date window, factor map, universe rule or outcome filter was changed. [S10]

The inherited builder computes adjacent price changes on a union calendar before filtering to the trading calendar. Inserted non-session rows can therefore leave the next genuine session's return missing. In the original packaged panel all 756 stock returns are absent on 8 September 2026; only 17 are observed on 28 November 2025, four on 22 June 2026 and three on 6 July 2026. Both unit books were entirely zero-marked on 28 November 2025 and 8 September 2026 in the original run. These are original-data findings, not assertions about the corrected run. [S10]

### Correction specified before viewing its outcome

The original source Yahoo dividend/split-adjusted close panel was found locally. For IDs selected by the inherited active-and-Yahoo-present source rule, a replacement is permitted only when the raw return is missing, the native predecessor is an inserted non-FF5 session between adjacent FF5 sessions, and both adjacent session adjusted closes are finite and positive. The ratio is formed after aligning prices to actual FF5 sessions. Original observed returns are preserved. No price is filled, no future-availability condition is used and no return-size cutoff is imposed. [S10]

```text
Repaired total return(t) = adjusted close(t) / adjusted close(previous FF5 session) - 1
```

The amendment frozen at 2026-12-03 01:15:48 UTC repairs 27,837 missing cells across 91 sessions: 8,844 cells / 44 development sessions and 18,993 cells / 47 follow-up sessions. It changes 0 previously observed returns. Both factor fits and the full 14-book matrix are rerun with the same original settings and evaluation procedures. This is a source correction after prior results were seen, not a new holdout or a price-only return proxy. [S10]

| Follow-up primary unit buffer | FF5 annual net | FF5+2 annual net |
| --- | --- | --- |
| Original raw-input run | 4.9072% | -0.6732% |
| Calendar-corrected run | 3.0610% | 8.0953% |

Original: results/summary.csv. Corrected: results/calendar_corrected/summary.csv. Original tables are retained; the lead run was designated before viewing corrected outcomes. [S4, S10]

| Follow-up unit buffer | Stale sessions | Stale stock-days | Share of held exposure-days |
| --- | --- | --- | --- |
| Original FF5 | 80 | 632 | 1.9044% |
| Original FF5+2 | 67 | 615 | 1.8150% |
| Corrected FF5 | 23 | 23 | 0.08026% |
| Corrected FF5+2 | 41 | 41 | 0.12899% |

Source audit on 1,947 follow-up sessions. Corrected books have zero wholly stale held-book sessions. The comparison reverses from -5.58 pp to +5.03 pp/year for FF5+2 minus FF5: the repair is economically consequential, not cosmetic. [S10]


## 8. Remaining limitations and implementation assurance

### A targeted correction does not validate the entire upstream dataset

The amendment repairs identified calendar-induced holes only. Other missing data remain, including periods outside a security's observed life. Large adjusted-close ratios are not winsorized; source prices and corporate actions are not independently certified. The monthly eligibility panel is kept as supplied, so the return repair does not rebuild every upstream eligibility calculation. Missing held returns still receive a zero mark pending the missing-data exit rule; a simulated exit does not establish that an illiquid or delisted stock could be closed at that mark. [S1, S10]

The security master is largely a current classification snapshot rather than point-in-time membership. The common exclusion of 25 unmapped identifiers, including retired names, may bias the universe. French industry portfolios imperfectly represent the six groups. Cost floors, uniform base borrow, lack of complete historical spread coverage and hypothetical financing terms do not establish live execution feasibility. Prior observation of the follow-up and an incomplete search history limit inferential interpretation. [S1-S3, S8]

### What has been completed and checked

The package contains matched residuals, 50 formation windows per arm, executed daily ledgers, stock holdings and orders, candidate/selected pairs, event logs, paired inference and the predeclared robustness tables. The recorded initial validation run reports 30 passing tests. Checks cover the November 12 worked-example pair/signal semantics, information timing, drift, overlap netting, empty slots, weekend borrow, charged liquidation, missing exits, factor units/shrinkage and paired inference. A cross-component review found no blocking causal or accounting defect in its examined path. These checks validate implementation behavior rather than investment performance. Five additional focused repair tests passed before the amendment freeze. An independent corrected-run review reconciles all 14 daily ledgers, 28 sample summaries, six funding layers and industry attribution, and checks the correction against source prices and hashes. [S8, S10]

Configuration, protocol, inputs, factor code and backtest code were hashed before the original run's real residual estimation or new performance calculation. The local freeze explicitly records that historical results were already known. Final-run code provenance and the later source-correction amendment are separate from that freeze. The original repository is unchanged; all new source transformations and outputs belong to the isolated extension. [S8, S10]

The original repaired cache remains excluded because its isolated-gap identification consulted following-day availability. This amendment instead reconstructs the return from two actual session-end adjusted prices already available by the current close. It is explicitly documented after the original experiment; that transparency does not turn the retrospective sample into an untouched evaluation period. [S1, S10]

### Reproducibility record

The primary freeze is validation/pre_results_freeze.json. The calendar amendment is validation/calendar_repair_freeze.json; its source manifest is inputs/calendar_repair_manifest.json. The corrected return panel, cell-level flags and per-date repair counts are saved alongside the corrected model/strategy outputs. Reproduction should use the preserved inputs and these recorded transformations rather than silently substituting a later downloaded data vintage. [S8, S10]

**Configuration SHA-256**
f29c598598e8dc7bde2a29a569f57e8ad2cab880b5398cd1dfa7cf4cae06c9da
**Original input manifest SHA-256**
9813c2b96b53c80c936b92181d6dba728d8d1d1f9ac1dba546a7cb86d88066e8
**Corrected returns SHA-256**
193314b3e9ba519aa7f7dcb081d324666d6dda9c5493b664617dd4d72a5ae605

French source links (as recorded in supplied provenance): [FF5 daily archive](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_daily_CSV.zip); [12-industry daily archive](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/12_Industry_Portfolios_daily_CSV.zip); [49-industry daily archive](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/49_Industry_Portfolios_daily_CSV.zip). [S2]


## Appendix. Supplied-series risk diagnostic and sources

> **The following tracking-error values are descriptive diagnostics of the supplied series only.** They are not validated tradable tracking error, evidence of a true minimum portfolio risk, or a basis for adopting either factor specification.

| Overlapping supplied series: 1,946 days | FF5 risk-sized | FF5+2 risk-sized |
| --- | --- | --- |
| Futures-minus-index annual volatility | 5.290% | 5.290% |
| Supplied series plus overlay annual volatility | 6.609% | 6.521% |

The overlay is added to the supplied collateralized futures total return minus MSCI World Health Care net return, on common dates. No full-NAV cash accrual is added again. [S9]

The source futures series contains timing and calendar concerns: the 20 March 2020 expiry settlement does not represent an ordinary daily close, a missing 18 September 2020 observation creates a 21 September interval mismatch, and the June 2026 expiry convention is not adjusted for the holiday. Their effects must be resolved using a verified contract calendar and matched valuation intervals before economic TE claims are made. The reported approximately 5.29% baseline and 6.61%/6.52% combined diagnostics therefore do not establish that a 3.5% mandate is inherently infeasible. [S9, S10]

### Decision and defensible next step

**The corrected extension is a promising research result, but deployment is premature.** Primary point estimates, risk-sized results, the threshold control and specified stresses favor FF5+2. However, the paired confidence intervals include zero, both models lose money in development, and the source repair materially reverses the original comparison. Neither model is established as ready to trade. A defensible next stage validates remaining source/corporate-action issues, historical membership and execution/borrow assumptions, then evaluates a newly frozen specification on subsequent unexamined observations. Preserve both runs and avoid tuning proxies or thresholds to strengthen the favorable point estimate.

### Source index and audit trail

**[S1]** config.json; docs/EXPERIMENT_PROTOCOL.md. Original frozen specification.

**[S2]** inputs/manifest.json, calendar_repair_manifest.json, us_ff5.prov.json, us_ind12.prov.json, us_ind49.prov.json. Source hashes and French metadata.

**[S3]** Corrected models/factor_diagnostics.json and models/residual_provenance.json. Factor diagnostics and hashes.

**[S4]** Corrected summary.csv; buffer_{FF5,FF7}_unit/daily.csv and formations.csv. Strategy performance.

**[S5]** Corrected paired_comparisons.csv. Paired inference.

**[S6]** Corrected funding_summary.csv and book-level funding_sensitivity.csv. Conditional financing.

**[S7]** Corrected group_attribution_summary.csv and yearly.csv. Concentration.

**[S8]** validation/pre_results_freeze.json, tests_initial.txt, independent_review.md, integration_review.md; results/run_provenance.json; reproduction/nov12_reference/.

**[S9]** Corrected combined_tracking_summary.csv and book-level combined_tracking.csv; inputs/futures.parquet, benchmarks.parquet; validation/integration_review.md.

**[S10]** docs/DATA_QUALITY.md; validation/calendar_repair_freeze.json, calendar_repair_review.md, tests_data_repair.txt; corrected repair_diagnostics.json, repair_flags.parquet, repair_by_date.csv.

'Corrected' paths above are under results/calendar_corrected/. Other source paths are relative to the extension package unless expressly described as inherited. The report reads saved result tables; it performs no strategy search or backtest rerun. Full values and machine-readable audit records accompany the formatted report.
