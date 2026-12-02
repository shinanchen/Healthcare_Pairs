# Python repositories for a global healthcare pairs overlay

**Assessment date: 28 October 2026.** The companion CSV contains 37 category entries covering 35 distinct repositories, with 3–5 entries in each requested category. Repeated repositories are intentional where one component serves more than one purpose. The CSV is a screened candidate list, **not a blanket reuse recommendation**: restricted, unlicensed and uncertain entries are identified as exclusions or reading-only references.

## Recommended starter stack

Use a small numerical stack, one backtester and one performance-metric layer. The seven repositories below are the recommended initial dependencies; the integrated environment has not been installed or tested.

| Repository | Exact GitHub URL | Role in this project |
|---|---|---|
| pandas-datareader | https://github.com/pydata/pandas-datareader | Ken French and FRED ingestion; its maintained interface focuses on macro and factor data. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[1\]](https://github.com/pydata/pandas-datareader) |
| statsmodels | https://github.com/statsmodels/statsmodels | FF5 plus industry OLS, rolling betas and cointegration diagnostics; Newey–West covariance is available separately. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[2\]](https://github.com/statsmodels/statsmodels)[![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[3\]](https://www.statsmodels.org/stable/examples/notebooks/generated/rolling_ls.html)[![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[4\]](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html)[![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[5\]](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[6\]](https://github.com/statsmodels/statsmodels/issues/448) |
| scikit-learn | https://github.com/scikit-learn/scikit-learn | Ledoit–Wolf shrinkage for the covariance estimate used by the risk constraint. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[7\]](https://github.com/scikit-learn/scikit-learn/blob/master/sklearn/covariance/_shrunk_covariance.py)[![scikit-learn.org](https://www.google.com/s2/favicons?domain=scikit-learn.org&sz=64) scikit-learn.org \[8\]](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.LedoitWolf.html) |
| cvxpy | https://github.com/cvxpy/cvxpy | Express the overlay's convex optimisation directly; TE, neutrality, gross exposure and turnover are constraints the team writes. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[9\]](https://github.com/cvxpy/cvxpy) |
| bt | https://github.com/pmorissette/bt | Target-weight portfolio simulation with negative weights and transaction-cost models; add a tested equity-borrow ledger. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[10\]](https://github.com/pmorissette/bt/issues/158)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[11\]](https://github.com/pmorissette/bt/blob/master/bt/backtest.py) |
| empyrical-reloaded | https://github.com/stefan-jansen/empyrical-reloaded | Return, drawdown and risk-metric calculations; maintain explicit project definitions of TE and information ratio. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[12\]](https://github.com/stefan-jansen/empyrical-reloaded) |
| edgartools | https://github.com/dgunning/edgartools | SEC filing and 8-K ingestion for a source-dated event register. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[13\]](https://github.com/dgunning/edgartools/) |

These projects have permissive licenses in the reviewed evidence: pandas-datareader, statsmodels and scikit-learn use BSD-style licenses; bt and edgartools use MIT; cvxpy and empyrical-reloaded use Apache-2.0. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[14\]](https://github.com/pydata/pandas-datareader/blob/main/LICENSE.md)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[2\]](https://github.com/statsmodels/statsmodels)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[15\]](https://github.com/scikit-learn/scikit-learn)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[16\]](https://github.com/pmorissette/bt/blob/master/LICENSE)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[13\]](https://github.com/dgunning/edgartools/)[![pypi.org](https://www.google.com/s2/favicons?domain=pypi.org&sz=64) pypi.org \[17\]](https://pypi.org/project/cvxpy/1.9.3/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[12\]](https://github.com/stefan-jansen/empyrical-reloaded) Commit evidence falls within the requested 18-month window for each selected project. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[18\]](https://github.com/pydata/pandas-datareader/commits/main/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[19\]](https://github.com/statsmodels/statsmodels/commits)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[20\]](https://github.com/scikit-learn/scikit-learn/commits)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[21\]](https://github.com/cvxpy/cvxpy/commits/master/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[22\]](https://github.com/pmorissette/bt/commits)[![api.github.com](https://www.google.com/s2/favicons?domain=api.github.com&sz=64) api.github.com \[23\]](https://api.github.com/repos/stefan-jansen/empyrical-reloaded/commits?per_page=1)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[24\]](https://github.com/dgunning/edgartools/commits/main/)

**Optional additions:** pykalman for dynamic hedge ratios; pyfolio-reloaded for holdings-based factor attribution; QuantStats for presentation tear sheets; Riskfolio-Lib if a packaged benchmark-relative optimiser is preferred. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[25\]](https://github.com/pykalman/pykalman)[![pyfolio.ml4trading.io](https://www.google.com/s2/favicons?domain=pyfolio.ml4trading.io&sz=64) pyfolio.ml4trading.io \[26\]](https://pyfolio.ml4trading.io/api-reference.html)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[27\]](https://github.com/ranaroussi/quantstats/)[![riskfolio-lib.readthedocs.io](https://www.google.com/s2/favicons?domain=riskfolio-lib.readthedocs.io&sz=64) riskfolio-lib.readthedocs.io \[28\]](https://riskfolio-lib.readthedocs.io/en/latest/_modules/Portfolio.html) Add these only after the simpler baseline is reproducible.

## How to interpret the CSV

- **Maintained Y:** at least one dated commit was verified between 28 April 2025 and 28 October 2026. This is an activity test, not a service-level promise or assurance that the latest release works.
- **Maintained N:** the reviewed history or push metadata places the last evidenced activity before that window. The date field identifies the evidence basis; an indexed page can lag current activity.
- **Maintained Unclear / UNVERIFIED:** no sufficiently reliable recent commit date was established. Release dates, issue activity, creation dates and copyright years are not substitutes for commits.
- **Last commit:** often the latest *verified* commit, not a guaranteed live head. A recent commit can establish Y even when the newest commit is UNVERIFIED.
- **Stars:** approximate developer-page snapshots, not a simultaneous live census. They are weak adoption signals, not correctness scores.
- **Confidence:** confidence in the repository identification and description, not investment performance or execution quality.
- **Installation:** the requested `install_cmd` column records the upstream installation route rather than executable commands. No package was installed. Python 3.11+, version compatibility and 8 GB suitability are not certified.
- **Citations:** supporting citations stay within descriptive cells and in `source_citation`. Exact GitHub addresses are kept clean in `github_url` so the file remains machine-readable.

For an 8 GB laptop, the recommended scope is daily observations, a restricted healthcare universe and batched pair tests. Avoid retaining every pair × threshold × date tensor, restoring a complete trial database or installing every textbook dependency. These are engineering recommendations, not measured memory claims.

## Research design for this overlay

### Make the tracking-error definition explicit

**Recommended interpretation:** hold a benchmark core and add a self-financing pairs sleeve. For benchmark weights b and active overlay weights a, total weights are w = b + a and the sleeve has 1′a = 0. Impose market-beta neutrality separately; dollar neutrality alone does not establish it. A standalone market-neutral portfolio should not be assumed to track a long-equity benchmark.

Using an annualised, positive-semidefinite total-return covariance matrix Σ, impose a′Σa ≤ τ², where τ is the selected annual limit between 0.03 and 0.04. If the core differs from the benchmark, constrain the **total active weights** w − b, including the covariance between core tracking error and the overlay. This is a proposed formulation, not a native cvxpy finance feature.

Where only benchmark returns are available, estimate active returns Rw − r_b directly and constrain their centred sample standard deviation. For daily observations, 3–4% annual TE corresponds to approximately **0.189–0.252% daily**, calculated using √252 and the usual no-serial-correlation scaling assumption. State this assumption and also report realised rolling TE. Treat the budget as a ceiling; do not force weak signals to consume the entire budget.

**Library definitions require care.** PyPortfolioOpt's `ex_ante_tracking_error` returns a variance-like squared TE, so its bound must be squared. [![pyportfolioopt.readthedocs.io](https://www.google.com/s2/favicons?domain=pyportfolioopt.readthedocs.io&sz=64) pyportfolioopt.readthedocs.io \[29\]](https://pyportfolioopt.readthedocs.io/en/latest/MeanVariance.html) Riskfolio-Lib documents a historical active-return norm divided by √(T−1), whereas skfolio documents RMSE against target returns. [![riskfolio-lib.readthedocs.io](https://www.google.com/s2/favicons?domain=riskfolio-lib.readthedocs.io&sz=64) riskfolio-lib.readthedocs.io \[28\]](https://riskfolio-lib.readthedocs.io/en/latest/_modules/Portfolio.html)[![skfolio.org](https://www.google.com/s2/favicons?domain=skfolio.org&sz=64) skfolio.org \[30\]](https://skfolio.org/generated/skfolio.optimization.MeanRisk.html) An uncentred active-return norm is not identical to centred tracking-error volatility when mean active return is nonzero; define and reconcile the statistic independently.

Add gross-exposure, per-name, industry, country/FX and turnover limits. Dollar neutrality and an FF5 residual signal do not remove the need to measure realised portfolio factor exposures. Do not size the overlay using residual covariance alone unless all omitted factor exposures are explicitly constrained and included in stress tests.

### Separate signal construction from inference

The Ken French library lists daily developed-market five-factor files as well as US datasets. [![mba.tuck.dartmouth.edu](https://www.google.com/s2/favicons?domain=mba.tuck.dartmouth.edu&sz=64) mba.tuck.dartmouth.edu \[31\]](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) For a global healthcare universe, choose geography, reporting currency and return frequency deliberately rather than accepting a US default. Build a custom, lagged healthcare sub-industry factor panel if the desired industry definitions are unavailable; test rank and collinearity before combining it with FF5.

Estimate the time-series regression r_i − r_f = α_i + β_i′FF5 + γ_i′Industry + ε_i using only information available before the trading decision. Fit betas, pair selection, spread parameters and entry thresholds inside each training window; evaluate the following window out of sample. HAC standard errors change inference, not the OLS coefficient estimates or residuals.

`RollingOLS.fit` supports nonrobust and White-style HC0/HCCM covariance, not a direct HAC option; use separate windowed OLS fits with Newey–West covariance where inference is needed. [![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[32\]](https://www.statsmodels.org/stable/generated/statsmodels.regression.rolling.RollingOLS.fit.html)[![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[4\]](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html) Engle–Granger's documented assumption is that its inputs are I(1), so applying it to already-stationary residual returns is not a valid default. [![statsmodels.org](https://www.google.com/s2/favicons?domain=statsmodels.org&sz=64) statsmodels.org \[5\]](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html) Keep two separate research branches: cointegration on appropriate price-level series, and residual-return mean reversion on a clearly defined spread or cumulative residual process.

For OU-style half-life, use an explicit AR(1) convention. Under S(t+1) = c + φS(t) + ε(t), the discrete half-life in observation intervals is −ln(2)/ln(φ) when 0 < φ < 1. Values outside that range require different interpretation, rather than an automatic positive half-life. Fit z-score mean and volatility on training data and lag trades.

Kalman hedge ratios are an optional extension supported by pykalman's filtering/smoothing tools. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[25\]](https://github.com/pykalman/pykalman) For a historical trading simulation use filtered, information-available estimates; a full-sample smoother leaks future observations. Copula, OU and distance approaches are documented in ArbitrageLab, but its installation issues make it a secondary reference. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[33\]](https://github.com/hudson-and-thames/arbitragelab/commit/b20d9da88595a017f6f5e5edcb69bd374eae326b)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[34\]](https://github.com/hudson-and-thames/arbitragelab/issues)

### Backtesting and costs

| Engine | What is evidenced | What the team must validate or add |
|---|---|---|
| bt | Negative target weights, callable transaction costs and scheduled rebalancing. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[10\]](https://github.com/pmorissette/bt/issues/158)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[11\]](https://github.com/pmorissette/bt/blob/master/bt/backtest.py)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[35\]](https://github.com/pmorissette/bt) | Equity stock borrow, financing, margin liquidation, gross leverage limits and global calendars. Its cost_short documentation refers to coupon-paying securities; do not assume it charges ordinary equities correctly. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[11\]](https://github.com/pmorissette/bt/blob/master/bt/backtest.py) |
| zipline-reloaded | Negative orders, commissions and slippage models; maintained on a compatibility-fix basis. [![zipline.ml4trading.io](https://www.google.com/s2/favicons?domain=zipline.ml4trading.io&sz=64) zipline.ml4trading.io \[36\]](https://zipline.ml4trading.io/api-reference.html)[![zipline.ml4trading.io](https://www.google.com/s2/favicons?domain=zipline.ml4trading.io&sz=64) zipline.ml4trading.io \[37\]](https://zipline.ml4trading.io/appendix.html)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[38\]](https://github.com/stefan-jansen/zipline-reloaded/) | Borrow and custom international bundles/calendars; heavier setup and pandas below 3 in reviewed requirements. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[39\]](https://github.com/stefan-jansen/zipline-reloaded/blob/main/pyproject.toml)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[40\]](https://github.com/quantopian/zipline/blob/master/zipline/algorithm.py) |
| backtrader | Native annualised short-interest charging and a leverage parameter. [![backtrader.com](https://www.google.com/s2/favicons?domain=backtrader.com&sz=64) backtrader.com \[41\]](https://www.backtrader.com/docu/commission-schemes/commission-schemes/) | GPL review and an old dependency environment; latest reviewed commit is April 2023. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[42\]](https://github.com/mementum/backtrader/blob/master/LICENSE)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[43\]](https://github.com/mementum/backtrader/commits/master/) |
| vectorbt | Long/short direction controls, percentage/fixed fees and slippage. [![vectorbt.dev](https://www.google.com/s2/favicons?domain=vectorbt.dev&sz=64) vectorbt.dev \[44\]](https://vectorbt.dev/api/portfolio/enums/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[45\]](https://github.com/polakowo/vectorbt/blob/master/vectorbt/portfolio/base.py) | Excluded from the open-source starter because of Commons Clause; financing and leverage features must be checked against the exact edition. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[46\]](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[47\]](https://github.com/polakowo/vectorbt/) |

Charge short borrow from each name's **daily short market value**, not net portfolio exposure. Separately account for trade costs, cash interest, debit financing, dividends owed on shorts, FX and forced close-outs. Use time-varying borrow assumptions and stress hard-to-borrow names. Do not merely deduct total borrow cost after the simulation if it should affect subsequent cash, leverage or liquidation.

Report TE as annualised standard deviation of net active returns and information ratio as annualised arithmetic mean active return divided by that TE. Define turnover explicitly—for example one-way turnover as half the sum of absolute traded weight changes, using drifted pre-trade weights. Report drawdown on the total strategy and cumulative active wealth separately. Holdings-based attribution needs time-aligned factor loadings and positions: pyfolio-reloaded accepts returns, positions, factor returns and loadings, while Alphalens analyses predictive signals and forward returns. [![pyfolio.ml4trading.io](https://www.google.com/s2/favicons?domain=pyfolio.ml4trading.io&sz=64) pyfolio.ml4trading.io \[26\]](https://pyfolio.ml4trading.io/api-reference.html)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[48\]](https://github.com/stefan-jansen/alphalens-reloaded)

### Healthcare event and data gaps

No maintained, permissively licensed, healthcare-specific pairs implementation or comprehensive forward PDUFA calendar was verified in this review. No exact Python replication of Do & Faff (2010) or the requested Krauss (2017) work was verified; do not label general notebooks as such.

FDA/openfda supplies the developer infrastructure behind public FDA endpoints and includes Drugs@FDA processing; use it as a lead for historical approval records, not a forward event calendar. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[49\]](https://github.com/FDA/openfda/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[50\]](https://github.com/FDA/openfda/tree/master/openfda) AACT publishes ClinicalTrials.gov data in PostgreSQL snapshots, while pytrials provides a Python wrapper. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[51\]](https://github.com/ctti-clinicaltrials/aact)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[52\]](https://github.com/jvfe/pytrials) Treat estimated trial-completion dates as registry estimates, not confirmed readout dates. Create a dated event register from company announcements, filings and regulatory records; SEC 8-K support is available through edgartools. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[13\]](https://github.com/dgunning/edgartools/) For non-US names, plan equivalent issuer and local-regulator evidence rather than relying on SEC coverage alone.

Store both the event date and the timestamp when that date became public. Apply predeclared exclusion windows to both legs and reassess the pair if either leg undergoes a material event. Historical filters must use the calendar known at that time, not a retrospectively completed calendar.

ETF-Scraper offers issuer holdings access but explicitly warns that not every fund works. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[53\]](https://github.com/nikulpatel3141/ETF-Scraper) Do not equate an ETF's holdings or returns with the specified MSCI index. Availability and redistribution permission for the exact MSCI World Health Care total-return benchmark and point-in-time constituents remain **UNVERIFIED** here; an ETF proxy must be labelled as a proxy. Likewise, this repository screen does not establish a complete public, survivorship-bias-free global adjusted-price and corporate-action dataset.

## Avoid, isolate or obtain permission

These are specific reuse decisions, not claims that the methods are unsuitable.

| Repository | Recommendation and reason |
|---|---|
| polakowo/vectorbt | Exclude from an unrestricted open-source starter. Current license is Apache 2.0 plus Commons Clause; permissive Apache alone is an incomplete description. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[46\]](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md) |
| mementum/backtrader | Avoid as the default dependency for a new permissive project: GPL-3.0 and latest reviewed commit 19 April 2023, although its short-interest model is useful to study. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[42\]](https://github.com/mementum/backtrader/blob/master/LICENSE)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[43\]](https://github.com/mementum/backtrader/commits/master/)[![backtrader.com](https://www.google.com/s2/favicons?domain=backtrader.com&sz=64) backtrader.com \[41\]](https://www.backtrader.com/docu/commission-schemes/commission-schemes/) |
| LemaireJean-Baptiste/eventstudy | GPL-3.0; use only if the team's distribution plans accommodate copyleft. Recent maintenance remains UNVERIFIED. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[54\]](https://github.com/LemaireJean-Baptiste/eventstudy) |
| rubetron/Pairs_trading | Reading-only Gatev replication lead until permission is resolved: no license was verified in the reviewed repository evidence, and the example uses CRSP/WRDS data. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[55\]](https://github.com/rubetron/Pairs_trading) |
| jerrytigerxu/Pairs-Trading | Reading-only tutorial until a reuse license is verified; example code contains Colab Drive paths. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[56\]](https://github.com/jerrytigerxu/Pairs-Trading) |
| hudson-and-thames/arbitragelab | Keep outside the starter environment. Latest reviewed history is May 2024 and open installation issues persist; current master shows BSD-3, but an older license carried an all-rights-reserved notice. Check the exact revision. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[57\]](https://github.com/hudson-and-thames/arbitragelab/commits/5b2f49818945950d6c28531133018aa6ab35c768/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[34\]](https://github.com/hudson-and-thames/arbitragelab/issues)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[58\]](https://github.com/hudson-and-thames/arbitragelab/blob/master/pyproject.toml)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[59\]](https://github.com/hudson-and-thames/arbitragelab/blob/93ec104a220cc563bbcf2997c65c195d64816911/LICENSE.txt) |
| stefan-jansen/machine-learning-for-trading | Use selected textbook notebooks rather than the whole environment. Current main specifies Python 3.14 rather than 3.11; the cointegration examples discussed here are from the second-edition material. Code is MIT, with separate book/data exclusions. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[60\]](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/pyproject.toml)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[61\]](https://github.com/stefan-jansen/machine-learning-for-trading/tree/main/09_time_series_models)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[62\]](https://github.com/stefan-jansen/machine-learning-for-trading) |
| stefan-jansen/zipline-reloaded and pyfolio-reloaded | Both are alternatives, not the default integrated environment. Reviewed requirements exclude pandas 3; maintainers describe maintenance-only scope. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[39\]](https://github.com/stefan-jansen/zipline-reloaded/blob/main/pyproject.toml)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[63\]](https://github.com/stefan-jansen/pyfolio-reloaded/blob/main/pyproject.toml)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[38\]](https://github.com/stefan-jansen/zipline-reloaded/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[64\]](https://github.com/stefan-jansen/pyfolio-reloaded) |
| vashOnGitHub/getFamaFrenchFactors | Prefer pandas-datareader. Its documented convenience interface is monthly/annual, and the latest reviewed package release is from 2019; actual repository maintenance is UNVERIFIED. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[65\]](https://github.com/vashOnGitHub/getFamaFrenchFactors)[![pypi.org](https://www.google.com/s2/favicons?domain=pypi.org&sz=64) pypi.org \[66\]](https://pypi.org/project/getFamaFrenchFactors/) |
| FDA/openfda and ctti-clinicaltrials/aact | Use public endpoints or selected data extracts rather than self-hosting the application stacks on the student laptop: openfda requires Elasticsearch/Node components and AACT is a Ruby/PostgreSQL application. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[49\]](https://github.com/FDA/openfda/)[![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[51\]](https://github.com/ctti-clinicaltrials/aact) |

Do not mix every library into one environment. Freeze a minimal numerical/backtesting environment first; keep optional legacy notebooks and alternative tear-sheet tools separate. Test a small deterministic long–short ledger before trusting a large backtest. No dependency resolver or execution test was performed for this review.

## Licensing for a university deliverable

This is practical guidance, not a legal opinion. Ask the university's licensing office about the intended distribution of your final code, especially if it will be public or used beyond class.

- **MIT:** preserve copyright and license notices in reused code and distributions; MIT permits modifications and larger works under different terms. [![choosealicense.com](https://www.google.com/s2/favicons?domain=choosealicense.com&sz=64) choosealicense.com \[67\]](https://choosealicense.com/licenses/mit/)
- **BSD-3-Clause:** retain the copyright, conditions and disclaimer; binary redistribution must reproduce them in accompanying materials, and the authors' names cannot be used for endorsement without permission. [![choosealicense.com](https://www.google.com/s2/favicons?domain=choosealicense.com&sz=64) choosealicense.com \[68\]](https://choosealicense.com/licenses/bsd-3-clause/)
- **Apache-2.0:** include the license, retain applicable notices and mark modifications; check the exact repository's notice obligations. [![choosealicense.com](https://www.google.com/s2/favicons?domain=choosealicense.com&sz=64) choosealicense.com \[69\]](https://choosealicense.com/es/licenses/apache-2.0/)
- **GPL/AGPL:** these are open-source licenses, not blanket bans on university use. The GPL permits private modifications, but distributing a covered modified version brings source and license obligations; AGPL adds a source-offer obligation for users interacting with modified software over a network. [![gnu.org](https://www.google.com/s2/favicons?domain=gnu.org&sz=64) gnu.org \[70\]](https://www.gnu.org/licenses/gpl-faq.en.html) Do not assume that a public class submission or hosted demo is private use.
- **No license:** public visibility does not grant general permission to copy, modify or redistribute. GitHub's view/fork permissions are narrower; until permission is clarified, exclude such code from the submitted project. [![docs.github.com](https://www.google.com/s2/favicons?domain=docs.github.com&sz=64) docs.github.com \[71\]](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)[![choosealicense.com](https://www.google.com/s2/favicons?domain=choosealicense.com&sz=64) choosealicense.com \[72\]](https://choosealicense.com/no-permission/)
- **Source-available is different:** Commons Clause restrictions must be reviewed even where the underlying license text is Apache-2.0. [![github.com](https://www.google.com/s2/favicons?domain=github.com&sz=64) github.com \[46\]](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md)

For submission, maintain a dependency inventory containing repository URL, exact version or revision, license and a note identifying any copied or modified files. Keep third-party notices with the deliverable and cite the papers separately from the code. Academic attribution does not replace license compliance. Verify dataset, benchmark, issuer-download and redistribution rights separately from the software license; use retrieval scripts or instructions instead of bundling restricted datasets.

## References

[\[1\]](https://github.com/pydata/pandas-datareader) github.com  
[\[2\]](https://github.com/statsmodels/statsmodels) github.com  
[\[3\]](https://www.statsmodels.org/stable/examples/notebooks/generated/rolling_ls.html) statsmodels.org  
[\[4\]](https://www.statsmodels.org/stable/generated/statsmodels.stats.sandwich_covariance.cov_hac.html) statsmodels.org  
[\[5\]](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html) statsmodels.org  
[\[6\]](https://github.com/statsmodels/statsmodels/issues/448) github.com  
[\[7\]](https://github.com/scikit-learn/scikit-learn/blob/master/sklearn/covariance/_shrunk_covariance.py) github.com  
[\[8\]](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.LedoitWolf.html) scikit-learn.org  
[\[9\]](https://github.com/cvxpy/cvxpy) github.com  
[\[10\]](https://github.com/pmorissette/bt/issues/158) github.com  
[\[11\]](https://github.com/pmorissette/bt/blob/master/bt/backtest.py) github.com  
[\[12\]](https://github.com/stefan-jansen/empyrical-reloaded) github.com  
[\[13\]](https://github.com/dgunning/edgartools/) github.com  
[\[14\]](https://github.com/pydata/pandas-datareader/blob/main/LICENSE.md) github.com  
[\[15\]](https://github.com/scikit-learn/scikit-learn) github.com  
[\[16\]](https://github.com/pmorissette/bt/blob/master/LICENSE) github.com  
[\[17\]](https://pypi.org/project/cvxpy/1.9.3/) pypi.org  
[\[18\]](https://github.com/pydata/pandas-datareader/commits/main/) github.com  
[\[19\]](https://github.com/statsmodels/statsmodels/commits) github.com  
[\[20\]](https://github.com/scikit-learn/scikit-learn/commits) github.com  
[\[21\]](https://github.com/cvxpy/cvxpy/commits/master/) github.com  
[\[22\]](https://github.com/pmorissette/bt/commits) github.com  
[\[23\]](https://api.github.com/repos/stefan-jansen/empyrical-reloaded/commits?per_page=1) api.github.com  
[\[24\]](https://github.com/dgunning/edgartools/commits/main/) github.com  
[\[25\]](https://github.com/pykalman/pykalman) github.com  
[\[26\]](https://pyfolio.ml4trading.io/api-reference.html) pyfolio.ml4trading.io  
[\[27\]](https://github.com/ranaroussi/quantstats/) github.com  
[\[28\]](https://riskfolio-lib.readthedocs.io/en/latest/_modules/Portfolio.html) riskfolio-lib.readthedocs.io  
[\[29\]](https://pyportfolioopt.readthedocs.io/en/latest/MeanVariance.html) pyportfolioopt.readthedocs.io  
[\[30\]](https://skfolio.org/generated/skfolio.optimization.MeanRisk.html) skfolio.org  
[\[31\]](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) mba.tuck.dartmouth.edu  
[\[32\]](https://www.statsmodels.org/stable/generated/statsmodels.regression.rolling.RollingOLS.fit.html) statsmodels.org  
[\[33\]](https://github.com/hudson-and-thames/arbitragelab/commit/b20d9da88595a017f6f5e5edcb69bd374eae326b) github.com  
[\[34\]](https://github.com/hudson-and-thames/arbitragelab/issues) github.com  
[\[35\]](https://github.com/pmorissette/bt) github.com  
[\[36\]](https://zipline.ml4trading.io/api-reference.html) zipline.ml4trading.io  
[\[37\]](https://zipline.ml4trading.io/appendix.html) zipline.ml4trading.io  
[\[38\]](https://github.com/stefan-jansen/zipline-reloaded/) github.com  
[\[39\]](https://github.com/stefan-jansen/zipline-reloaded/blob/main/pyproject.toml) github.com  
[\[40\]](https://github.com/quantopian/zipline/blob/master/zipline/algorithm.py) github.com  
[\[41\]](https://www.backtrader.com/docu/commission-schemes/commission-schemes/) backtrader.com  
[\[42\]](https://github.com/mementum/backtrader/blob/master/LICENSE) github.com  
[\[43\]](https://github.com/mementum/backtrader/commits/master/) github.com  
[\[44\]](https://vectorbt.dev/api/portfolio/enums/) vectorbt.dev  
[\[45\]](https://github.com/polakowo/vectorbt/blob/master/vectorbt/portfolio/base.py) github.com  
[\[46\]](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md) github.com  
[\[47\]](https://github.com/polakowo/vectorbt/) github.com  
[\[48\]](https://github.com/stefan-jansen/alphalens-reloaded) github.com  
[\[49\]](https://github.com/FDA/openfda/) github.com  
[\[50\]](https://github.com/FDA/openfda/tree/master/openfda) github.com  
[\[51\]](https://github.com/ctti-clinicaltrials/aact) github.com  
[\[52\]](https://github.com/jvfe/pytrials) github.com  
[\[53\]](https://github.com/nikulpatel3141/ETF-Scraper) github.com  
[\[54\]](https://github.com/LemaireJean-Baptiste/eventstudy) github.com  
[\[55\]](https://github.com/rubetron/Pairs_trading) github.com  
[\[56\]](https://github.com/jerrytigerxu/Pairs-Trading) github.com  
[\[57\]](https://github.com/hudson-and-thames/arbitragelab/commits/5b2f49818945950d6c28531133018aa6ab35c768/) github.com  
[\[58\]](https://github.com/hudson-and-thames/arbitragelab/blob/master/pyproject.toml) github.com  
[\[59\]](https://github.com/hudson-and-thames/arbitragelab/blob/93ec104a220cc563bbcf2997c65c195d64816911/LICENSE.txt) github.com  
[\[60\]](https://github.com/stefan-jansen/machine-learning-for-trading/blob/main/pyproject.toml) github.com  
[\[61\]](https://github.com/stefan-jansen/machine-learning-for-trading/tree/main/09_time_series_models) github.com  
[\[62\]](https://github.com/stefan-jansen/machine-learning-for-trading) github.com  
[\[63\]](https://github.com/stefan-jansen/pyfolio-reloaded/blob/main/pyproject.toml) github.com  
[\[64\]](https://github.com/stefan-jansen/pyfolio-reloaded) github.com  
[\[65\]](https://github.com/vashOnGitHub/getFamaFrenchFactors) github.com  
[\[66\]](https://pypi.org/project/getFamaFrenchFactors/) pypi.org  
[\[67\]](https://choosealicense.com/licenses/mit/) choosealicense.com  
[\[68\]](https://choosealicense.com/licenses/bsd-3-clause/) choosealicense.com  
[\[69\]](https://choosealicense.com/es/licenses/apache-2.0/) choosealicense.com  
[\[70\]](https://www.gnu.org/licenses/gpl-faq.en.html) gnu.org  
[\[71\]](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) docs.github.com  
[\[72\]](https://choosealicense.com/no-permission/) choosealicense.com
