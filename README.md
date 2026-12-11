# Healthcare Pairs Trading

**Columbia University | Quantitative Methods in Investment Management (QMIM) | 2026**

## Research objective

This project investigates whether mean reversion in Fama–French five-factor (FF5) residual spreads among US healthcare equities can generate positive net active returns as a dollar-neutral pairs trading overlay on the MSCI World Health Care benchmark.

The research combines healthcare universe and benchmark analysis, factor-adjusted returns, statistical pair screening, systematic trading signals, and historical backtesting after trading and stock-borrow costs.

## Methodology

1. **Universe construction:** US healthcare equities, including subsequently delisted names, screened using point-in-time eligibility: market capitalization ≥ $2 billion, share price ≥ $5, and average daily dollar volume ≥ $10 million. The original specification groups stocks by GICS industry; ETF-bucket alternatives are also retained.
2. **Factor adjustment:** Estimate rolling FF5 exposures over 252 trading sessions using lagged coefficients and 30% cross-sectional slope shrinkage. The latest strategy build restricts the shrinkage pool to eligible stocks.
3. **Spread construction:** Form dollar-neutral pairs using the difference between cumulative factor residuals.
4. **Pair selection:** Screen formation-period spreads for stationarity, AR(1) mean reversion, a half-life of 5–63 trading days, and sufficient spread magnitude relative to assumed costs. Rank eligible pairs and impose stock and industry concentration limits, with up to 20 pairs per batch in the original specification.
5. **Trading signals:** Compare weekly signed ranking (5+5) and threshold-based strategies. The threshold specification uses entry at ±2, convergence exit around ±0.5, and a stop at absolute z-score 4, alongside time and other forced-exit rules. Signals are executed at the next eligible close.
6. **Evaluation:** Compare gross and net P&L, risk-adjusted performance, turnover, and cost sensitivity. Distinguish archived specifications from later implementation changes.

See [pair-selection and signal specification](strategy/PAIRS_SIGNAL_SPEC.md) and [strategy changelog](strategy/CHANGELOG.md) for exact rules and revisions.

## Research periods

| Period | Purpose |
|---|---|
| 2002–2018 | Training and strategy development |
| 2019–September 2026 | Historical test period |

The original strategy specification uses 252-session formation windows and semiannual trading windows. The final 2026 window is partial. The test period has already been examined; subsequent revisions should not be interpreted as fresh out-of-sample evidence.

## Repository structure

| Location | Contents |
|---|---|
| [`qmim_hc_snapshot_2026-10-28/`](qmim_hc_snapshot_2026-10-28/) | Data snapshot, factor models, universe construction, data validation, and documentation |
| [`strategy/`](strategy/) | Strategy specifications, signal rules, backtest code, statistics, charts, and historical outputs |
| [`strategy/build/`](strategy/build/) | Residual and spread construction, backtesting, and reporting scripts |
| [`spread_outputs/`](spread_outputs/) | Original pair definitions |
| [`spread_outputs_v2/`](spread_outputs_v2/) | Updated pair definitions |
| [`spread_outputs_v3_etf_buckets/`](spread_outputs_v3_etf_buckets/) | ETF-bucket pair definitions |
| [`haoran_extension/`](haoran_extension/) | Separate FF5+2 healthcare-factor experiment, inputs, results, tests, and reproduction code |
| [`HF_Presentation_Healthcare_Pairs.pptx`](HF_Presentation_Healthcare_Pairs.pptx) | Research presentation |
| [`HF_Presentation_Healthcare_Pairs_5min.pptx`](HF_Presentation_Healthcare_Pairs_5min.pptx) | Short presentation |
| [`HF_Presentation_Healthcare_Pairs_Pitch.pptx`](HF_Presentation_Healthcare_Pairs_Pitch.pptx) | Pitch presentation |

## Data availability

The repository includes committed datasets in CSV and Parquet formats, including analysis-ready stock returns, factor residuals, universe information, benchmark returns, and supporting research data.

### Main data snapshot

Files are located in [`qmim_hc_snapshot_2026-10-28/derived/processed/`](qmim_hc_snapshot_2026-10-28/derived/processed/).

| Dataset | Description |
|---|---|
| `ret_daily.parquet` | Daily stock returns |
| `residual_ff5_daily.parquet` | Daily FF5 residual returns |
| `universe_monthly.parquet` | Monthly point-in-time eligibility screens |
| `security_master.parquet` | Security identifiers and classifications |
| `benchmark_returns_daily.parquet` | Daily benchmark returns |
| `benchmark_weights_monthly.parquet` | Monthly benchmark weights |
| `mcap_daily.parquet` | Daily market capitalization |
| `dollar_volume_daily.parquet` | Daily dollar trading volume |
| `rates_daily.parquet` | Interest-rate data |
| `fx_returns_daily.parquet` | FX returns |
| `futures_xav_daily.parquet`, `futures_fsth_daily.parquet` | Healthcare futures data |

Supporting inputs include [Ken French factor data](qmim_hc_snapshot_2026-10-28/raw/public/french/), [Yahoo Finance data](qmim_hc_snapshot_2026-10-28/raw/public/yahoo/), and [AlphaSense research tables](qmim_hc_snapshot_2026-10-28/raw/alphasense/). Source documentation also describes LSEG, Goldman Sachs Marquee and JPM DataQuery inputs. Commercial raw files should not be assumed to be included in the GitHub snapshot.

See the [data dictionary](qmim_hc_snapshot_2026-10-28/docs/DATA_DICTIONARY.md), [data sources](qmim_hc_snapshot_2026-10-28/derived/DATA_SOURCES.md), and [manifest](qmim_hc_snapshot_2026-10-28/manifest.yaml) for provenance and coverage.

The latest strategy-specific return and residual files are stored separately in [`strategy/build/`](strategy/build/), including `ret_daily_fixed.parquet` and `residual_ff5_daily_fixed.parquet`.

### Extension data

The [`haoran_extension/inputs/`](haoran_extension/inputs/) directory contains frozen return, universe, benchmark, factor, futures, rates and security-master snapshots, plus source and calendar-repair records.

A smaller [worked-example dataset](haoran_extension/reproduction/nov12_reference/data/) contains CSV returns, FF5 residuals, universe information and aggregated half-spreads for a single development-period formation and trading window.

## Reproduction

Clone the repository using an authorized GitHub account:

```bash
git clone https://github.com/shinanchen/Healthcare_Pairs.git
cd Healthcare_Pairs
```

### Main data layer

Follow the [snapshot reproduction guide](qmim_hc_snapshot_2026-10-28/REPRODUCE.md). The documented Python 3.12 workflow for macOS/Linux is:

```bash
cd qmim_hc_snapshot_2026-10-28
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m qmim.reproduce --from-snapshot .
```

This is the documented snapshot verification and data-layer workflow, not a guarantee that every original licensed input is present in this repository. Consult the manifest and obtain authorized access if required. Strategy build scripts and saved results are under `strategy/`; consult the changelog before comparing versions.

### Strategy build

Uses the snapshot environment above (`qmim_hc_snapshot_2026-10-28/.venv`). Run from `strategy/build/`; outputs
overwrite the committed files in `strategy/`, `spread_outputs_v2/` and `spread_outputs_v3_etf_buckets/`, so use a
fresh clone if you want to diff against them. Steps 1–2 take about 30 s and 90 s; the rest take seconds.

```bash
cd strategy/build
PY=../../qmim_hc_snapshot_2026-10-28/.venv/bin/python
$PY step1_residuals.py      # holiday-fixed returns + FF5 residuals (eligible-universe shrinkage)
$PY step2_spreads.py        # GICS-industry pairs -> spread_outputs_v2/
$PY step3_backtest.py       # weekly signed 5+5 ranking book
$PY step3b_threshold.py     # threshold book
```

ETF-bucket universe (4 buckets), same scripts with three environment variables:

```bash
export SPREAD_DIR=spread_outputs_v3_etf_buckets SFX=_etfbuckets \
  INDUSTRIES="Biotechnology|Health Care Equipment & Supplies|Health Care Providers & Services|Life Sciences Tools & Services"
$PY step2_spreads.py && $PY step3_backtest.py && $PY step3b_threshold.py
unset SPREAD_DIR SFX INDUSTRIES
```

Then the statistics, deck numbers and charts:

```bash
for s in step4_stats step5_plot step6_deck_numbers step7_deck_charts step8_signal_stats \
         step9_compare step10_threshold_charts step11_compare_universes; do $PY $s.py; done
```

The `spreads.parquet` panels (over 100 MB) are not committed; step 2 rebuilds them. A December 2026 rerun from a
clean environment reproduced every committed backtest CSV, `deck_numbers.json`, `signal_stats.json` and chart
byte-for-byte, except `cost_sensitivity.csv`, which differs only by floating-point rounding (~1e-15).

### FF5+2 extension

From the repository root:

```bash
cd haoran_extension
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest tests -q
python verify_results.py --compact
python run_data_robustness.py --stage run --output results_reproduced
```

Use a new output directory to preserve frozen results. See the [extension README](haoran_extension/README.md) for detailed instructions and limitations.

## Healthcare factor extension

The separate extension compares FF5 with FF5+2, adding healthcare-relative and industry-relative factors under a matched absolute-z rank-buffer strategy. It is distinct from the team's signed 5+5 headline strategy.

For the calendar-corrected January 2019–September 2026 follow-up, annual net P&L relative to fixed capital was 3.0610% for FF5 and 8.0953% for FF5+2. The paired difference was +5.0343 percentage points, with a conditional 95% bootstrap interval of −5.9571 to +15.9699 percentage points. The interval includes zero, so superiority is not established. These figures are arithmetic P&L statistics, not compounded returns.

See [corrected results](haoran_extension/results/calendar_corrected/) and the [extension documentation](haoran_extension/README.md).

## Limitations and data licensing

- Current or proxy GICS classifications are not fully point-in-time.
- Daily research factors are published with a lag; live implementation assumes timely reconstruction or suitable tradable proxies.
- Transaction-cost and borrow assumptions may differ from realized execution costs.
- The December 2026 residual-shrinkage correction was made after the test period had been viewed; archived presentation figures may predate this correction.
- The included worked example covers only one development window and does not reproduce the entire team backtest.
- Data and research materials retain their original source terms. Access and redistribution are limited to authorized collaborators where permitted. Do not publish restricted vendor data publicly or treat this repository as a license to redistribute it.

## References

- Gatev, E., Goetzmann, W. N., & Rouwenhorst, K. G. (2006). Pairs Trading: Performance of a Relative-Value Arbitrage Rule. *Review of Financial Studies*.
- Avellaneda, M., & Lee, J.-H. (2010). Statistical Arbitrage in the US Equities Market. *Quantitative Finance*.
- [Kenneth R. French Data Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html).

---

Academic research project. Not a live trading system or investment recommendation.