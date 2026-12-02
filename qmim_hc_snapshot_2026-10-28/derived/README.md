# QMIM: factor-residual pairs overlay on developed-market health care

A market-neutral pairs overlay on health care stocks (Fama-French-residual pairs within GICS industries), run as a
portable-alpha overlay on an MSCI World Health Care benchmark position with a 3–4 % tracking-error budget.

Team: Shinan Chen, Weiming Hao, Ruibo Li (Columbia QMIM). Data and Fama-French module: Ruibo Li.
Development period 2002–2014; frozen holdout 2015–2025. Status (2026-10-28): data layer, Fama-French module and
frozen snapshot done; no strategy specification has been run on the holdout.

**Start here:** unzip the snapshot, follow [How to run](#how-to-run-step-by-step), and check that the last line says `REPRODUCED OK`.

| Document | What it answers |
|---|---|
| [REPRODUCE.md](REPRODUCE.md) | short reproduction recipe and the two-environment vendor refresh |
| [docs/DATA_PLAN_VS_ACTUAL.md](docs/DATA_PLAN_VS_ACTUAL.md) | planned CRSP / Compustat fields vs what we actually have, by vendor |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | every panel and column |
| [DATA_SOURCES.md](DATA_SOURCES.md) | where each series comes from, how to get it without our access, assumptions |
| `manifest.yaml` (snapshot root) | every file: SHA-256, source, identifiers, pull time, license tag, description |
| [CHANGELOG.md](CHANGELOG.md) | every change and specification tried (feeds the deflated Sharpe ratio count) |

## What is in the snapshot

`qmim_hc_snapshot_2026-10-28.zip` (about 151 MB zipped, 179 MB unzipped, 635 files) contains code, data and docs.
No vendor account and no internet are needed to reproduce the results (internet is needed once, to install packages).

```
qmim_hc_snapshot_2026-10-28/
  README.md  REPRODUCE.md  DATA_SOURCES.md  CHANGELOG.md
  manifest.yaml            one entry per file (hash, source, identifiers, license, description)
  config.yaml              every research parameter (dates, screens, factor models, windows, TE budget, cost grids)
  requirements-lock.txt    exact package versions (Python 3.12)
  qmim/                    the Python package (data, universe, models, reproduce)
  scripts/                 ff_demo.py, build_data.py, integrate_alphasense.py, fetch_french.py
  tests/                   targeted tests (Fama-French, no-look-ahead, environment smoke test)
  raw/gs/                  GS Marquee series as pulled (index levels, MSCI World, implied vol, TREOD stock closes)
  raw/jpm/                 JPM DataQuery series (repo, SOFR, EFFR, FX)
  raw/lseg/                LSEG series (universe, market caps, GICS, delisted-name prices, futures, benchmarks)
  raw/public/              Ken French factors (french/), Yahoo (yahoo/, yahoo_intl/), SSGA XLV holdings
  raw/alphasense/          AlphaSense research pack A1–A14 (CSV, cited per row)
  derived/processed/       analysis-ready panels (Parquet; CSV copies of small tables); alphasense/ = cleaned tables
  derived/results/         frozen outputs: ff_demo/ (FF tables, charts) and data/ (QA, cross-checks, coverage_table.csv)
  docs/                    data dictionary, plan vs actual, dependencies, AlphaSense verification notes
```

## Quick start (3 commands, macOS / Linux, Python 3.12 installed)

```bash
cd ~/qmim/qmim_hc_snapshot_2026-10-28
python3.12 -m venv .venv && .venv/bin/python -m pip install -r requirements-lock.txt
.venv/bin/python -m qmim.reproduce --from-snapshot .
```

Last line: `REPRODUCED OK -> …`. Windows and detailed steps are below.

## Data coverage

From `derived/results/data/coverage_table.csv`; % = share of weekdays with data between first and last observation.

| Item | Source | Dates | % complete |
|---|---|---|---|
| US stocks, live (498 names) | Yahoo (adjusted close = total return) | 2000-01 – 2026-10-28 | 97.7 (median per name) |
| US stocks, delisted (255 names) | LSEG total return (GS TREOD cross-check for 26) | 2000-12 – 2026-09 | 99.9 within each name's life; 3 names missing |
| Ex-US stocks (46 lines) | Yahoo × JPM DataQuery FX, in USD | 2000-01 – 2026-10-28 | 95.4 (median) |
| Benchmark MSCI World HC net / price / gross (USD) | GS Marquee TREOD (2013+), LSEG | 1999-01 – 2026-10-27 | 99.7 / 99.9 / 99.6 |
| Other benchmarks (S&P 500 HC, STOXX 600 HC, IXJ, XLV, XDWH, …) | GS TREOD, LSEG, Yahoo | 1999–2026 | 92–97 |
| Benchmark cross-check vs MSCI factsheet (msci.com, via AlphaSense A10) | MSCI | 2024-07-31 | 1Y / 3Y / 5Y net returns match within 0.01 pp |
| Rates (GC repo, SOFR, EFFR, €STR, SONIA, FF risk-free) | JPM DataQuery, FRED / ECB / BoE, Ken French | 2000 – 2026-10 | 95.6 – 99.0 |
| FX (6 currencies) | JPM DataQuery | 2000-01 – 2026-10-27 | 99.9 |
| Futures XAV (S&P HC sector) / FSTH (STOXX 600 HC) | LSEG, with GS index levels and rates | 2016-11 / 2019-10 – 2026-10 | 88.8 – 97.6 |
| Fama-French FF3 / FF5 / momentum, US daily | Ken French library | 1963-07 – 2026-09 | 100 |
| Fama-French FF5 / momentum, regional monthly (Developed, N. America, Europe, Japan, Asia Pac. ex Japan) | Ken French library | 1990-07 – 2026-09 | 100 |
| Implied vol, 3-month ATM (6 names) | GS EDRVOL | 2022-10 – 2026-10 | 96.1 |
| Universe: market cap, ADV, GICS sub-industry (monthly) | LSEG, Yahoo | 2000 – 2026-10 | 100 (months) |
| Borrow fees | GS SLAS | – | 0 (not entitled; assumption grid) |
| Long / short interest | GS S3 Partners | – | 0 (not entitled) |
| Risk-model factors (Barra, Axioma, Wolfe US HC) | GS Marquee | – | 0 (factor names only; data not entitled) |
| GICS point-in-time history | LSEG | current only | 0 |

## Key design choices

- **Benchmark:** MSCI World Health Care net total return in USD. Benchmark exposure via XAV / FSTH sector futures
  (or ETFs); the pairs book is the overlay.
- **Tracking-error budget:** 3–4 % (example target 3.5 %) applies to **total active risk** = benchmark-replication
  error of the futures / ETF leg + the overlay, not to the overlay alone (`ff_demo` shows the split).
- **Factors:** FF5 (Ken French) is the model; US daily for stocks, regional monthly for the global benchmark;
  FF5+MOM, FF3 and CAPM as robustness. Newey-West t-stats; rolling 252-day betas.
- **Pairs:** formed on FF5 residual returns (rolling 252-day, point-in-time, beta shrinkage 0.3) within GICS
  industry groups; universe screened point-in-time (size, price, liquidity) incl. delisted names.
- **Costs and borrow (Ribo, 2026-10-28):** fixed assumption grids in `config.yaml` → `costs`, no vendor spread or
  borrow data:

  | Parameter | Large cap | Small / mid cap |
  |---|---|---|
  | One-way half-spread (bp per trade) | 2 / 5 / 10 | 5 / 10 / 20 |
  | Market impact (bp per trade) | 9 | 19 |
  | Borrow (bp per year) | 30 general collateral / 100 warm / 300 hard to borrow | same |

  The factor set stays FF5 only (no new GS entitlements requested).

## Known limitations

- No point-in-time GICS: current classification is used for history (LSEG ignores as-of dates; Barra / Axioma
  exposures are not entitled).
- Delisting returns are approximated (last trade + deal terms from AlphaSense A2 / A9); 3 delisted names have no
  prices (incl. Wellpoint, the Agilent when-issued line) and 13 are flagged in
  `derived/results/data/delisted_backfill_validation.csv`.
- Ex-US history covers today's large caps only (survivorship bias outside the US); US is point-in-time.
- No borrow, short-interest or risk-model data (GS SLAS / S3 / Barra / Axioma / Wolfe not entitled).
- MSCI constituent history is approximated (LSEG weights with masked names + AlphaSense A2 / A9 + US PIT universe).

## Data and licensing

Raw vendor data (GS Marquee, JPM DataQuery, LSEG) is included in the snapshot with Ribo's confirmation, for this
class project only: do not post it publicly. Cite sources when you use a number: MSCI, LSEG, Goldman Sachs Marquee,
J.P. Morgan DataQuery, Kenneth R. French Data Library, Yahoo Finance, SSGA, AlphaSense (cited per row). Each file's
source and license tag are in `manifest.yaml`.

---

## How to run (step by step)

### For AI agents (read first)

- Work **only** inside the project virtual environment `.venv` in the snapshot folder. Never `pip install` into
  system Python, Homebrew Python or conda base. Never use `sudo`.
- Do **not** run `--refresh`: it needs Ribo's GS / JPM / LSEG credentials and machine. Use `--from-snapshot` and `--demo`.
- Never edit, move or delete anything under `raw/`, `derived/` or `manifest.yaml` (hashes will fail). To change
  parameters, copy `config.yaml` and use `--demo --config <copy>`.
- File meanings: read `manifest.yaml` (`description`, `source`, `identifiers`) and `docs/DATA_DICTIONARY.md`.
- Tests: only targeted ones, with a temp dir, e.g. `python -m pytest tests/test_ff.py -q --basetemp "$(mktemp -d)"`.
  Never run the full suite.
- Success criterion: `python -m qmim.reproduce --from-snapshot .` ends with `REPRODUCED OK` and exit code 0.

### macOS / Linux

**Step 0. Check prerequisites.** You need Python **3.12** (built and tested with 3.12.16; 3.11 / 3.13 are untested),
about **1.5 GB** free disk (≈ 0.9 GB packages + 0.2 GB zip + 0.2 GB unzipped + outputs), and internet for step 5.

```bash
python3.12 --version
```

What you should see: `Python 3.12.x`.
If you see `command not found`: install Python 3.12 from <https://www.python.org/downloads/> (macOS 64-bit universal
installer), then open a **new** Terminal and re-run. On Linux: `sudo apt install python3.12 python3.12-venv`
(Ubuntu; `deadsnakes` PPA if missing). Check disk with `df -h ~` (column `Avail` ≥ 2 GB).

**Step 1. Put the zip in a folder without spaces and unzip it.**

```bash
mkdir -p ~/qmim && mv ~/Downloads/qmim_hc_snapshot_2026-10-28.zip ~/qmim/ && cd ~/qmim
unzip -q qmim_hc_snapshot_2026-10-28.zip && cd qmim_hc_snapshot_2026-10-28 && ls
```

What you should see: `CHANGELOG.md  DATA_SOURCES.md  README.md  REPRODUCE.md  config.yaml  derived  docs  manifest.yaml  qmim  raw  requirements-lock.txt  requirements.txt  scripts  tests`.
If Safari already unzipped it into `~/Downloads/qmim_hc_snapshot_2026-10-28/`: `mv ~/Downloads/qmim_hc_snapshot_2026-10-28 ~/qmim/`.
If you see `No such file or directory`: the zip is elsewhere; find it with `ls ~/Downloads/*.zip`.
Avoid folders with spaces or cloud sync (iCloud "Desktop & Documents", Dropbox): quote paths (`"…"`) if you must.

**Step 2. Get the code.** Nothing to do: the code (`qmim/`, `scripts/`, `tests/`), `config.yaml` and
`requirements-lock.txt` are inside the zip. All commands below run from the snapshot folder.

**Step 3. Create the virtual environment.**

```bash
python3.12 -m venv .venv
```

What you should see: no output; a new `.venv` folder (`ls -a`).
If you see `ensurepip is not available` (Linux): `sudo apt install python3.12-venv`, delete `.venv`, retry.

**Step 4. Activate it.**

```bash
source .venv/bin/activate
python --version && which python
```

What you should see: the prompt starts with `(.venv)`, `Python 3.12.x`, and a path ending in
`qmim_hc_snapshot_2026-10-28/.venv/bin/python`. Every new Terminal window needs step 4 again
(or call `.venv/bin/python` directly, as in the Quick start).

**Step 5. Install the pinned packages (2–5 minutes, ≈ 0.9 GB).**

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements-lock.txt
```

What you should see: a long list, ending with `Successfully installed … yfinance-1.7.0 …`.
If you see:
- `SSL: CERTIFICATE_VERIFY_FAILED`: python.org installs on macOS need certificates: run
  `open "/Applications/Python 3.12/Install Certificates.command"`, then retry. Behind a corporate proxy:
  `export HTTPS_PROXY=http://proxy:port`; if your network uses its own certificate, `python -m pip install --cert company-ca.pem -r requirements-lock.txt` (ask IT for the file).
- `ResolutionImpossible` / version conflicts: you are not in a fresh `.venv` or not on Python 3.12. `deactivate`,
  `rm -rf .venv`, redo steps 3–5 with `python3.12`.
- `Building wheel for cvxpy` / `scikit-learn` / `scs` … `error`: pip found no prebuilt wheel, usually a wrong
  Python (3.13 / 3.10) or an Intel Python on Apple Silicon. Check `python -c "import platform,sys; print(platform.machine(), sys.version)"`:
  on an M-series Mac it should say `arm64`; install the python.org *universal* 3.12 and redo steps 3–5.
- `No space left on device`: free ≥ 2 GB; `python -m pip cache purge` frees pip's cache.
- `Permission denied`: you are outside your home folder or used `sudo` earlier. Move the snapshot under `~/qmim`
  and recreate `.venv` (never use `sudo pip`).

**Step 6. Reproduce everything offline (about 1–2 minutes).**

```bash
python -m qmim.reproduce --from-snapshot .
```

What you should see (abridged):

```
verifying hashes ...
hashes: all OK
running ff_demo on the snapshot ...
              ff_demo/benchmark_ff_regressions.csv       MATCH
                 ff_demo/stock_ff5mom_by_group.csv       MATCH
...
                   residual_ff5_daily (recomputed)       MATCH
REPRODUCED OK -> …/qmim_hc_snapshot_2026-10-28/outputs/reproduced/qmim_hc_snapshot_2026-10-28
```

If you see `hash mismatch`: a file under `raw/` / `derived/` was changed or the unzip was incomplete; delete the
folder and unzip again. `DIFFERENCES FOUND` with every hash OK: a package version differs from the lock file;
recreate `.venv` (step 3–5). `ModuleNotFoundError: No module named 'qmim'`: you are not in the snapshot folder (`cd` into it).

**Step 7. Where the outputs are.** `outputs/reproduced/qmim_hc_snapshot_2026-10-28/`:

| File | What it is |
|---|---|
| `verification_report.csv` | MATCH / differs per output |
| `ff_demo/benchmark_ff_regressions.csv` | CAPM / FF3 / FF5 / FF5+MOM loadings, Newey-West t-stats, R² for each benchmark |
| `ff_demo/stock_ff5mom_by_group.csv`, `stock_ff5mom_dev_period.csv` | stock-level loadings 2002–2014, by GICS group |
| `ff_demo/within_group_corr_raw_vs_resid.csv` | within-industry correlation of raw vs FF5-residual returns |
| `ff_demo/te_budget_decomposition_example.csv`, `total_active_risk_futures_plus_overlay.csv` | TE budget: factor vs residual risk; futures leg + overlay |
| `ff_demo/*.png` | cumulative benchmarks, rolling betas, within-group correlation charts |
| `universe_summary_yearend.csv`, `benchmark_validation_monthly.csv`, `futures_summary_by_year.csv` | recomputed data summaries |

Frozen originals (for comparison) are in `derived/results/`.

**Step 8. Load the data in Python (copy-paste, run from the snapshot folder with `.venv` active).**

```python
import pandas as pd
ret = pd.read_parquet("derived/processed/ret_daily.parquet")                     # daily total returns, one column per stock id
bench = pd.read_parquet("derived/processed/benchmark_returns_daily.parquet")     # daily benchmark returns (e.g. MSCI_World_HC_NR)
ff5 = pd.read_parquet("raw/public/french/us_ff5.parquet")                         # daily FF5 factors + RF, decimals
resid = pd.read_parquet("derived/processed/residual_ff5_daily.parquet")          # point-in-time FF5 residual returns
print(ret.shape, resid.shape); print(bench["MSCI_World_HC_NR"].dropna().tail(3)); print(ff5.tail(3))
```

Stock names and GICS tags: `derived/processed/security_master.parquet`; monthly universe: `universe_monthly.parquet`.

**Step 9. Run the Fama-French demo with your own parameters.**

```bash
cp config.yaml my_config.yaml
```

Edit `my_config.yaml`, e.g. under `overlay:` change `te_example_target: 0.035` to `te_example_target: 0.03`, or
under `regression:` change `residuals: {model: FF5, window: 252, …}` to `window: 126`. Then:

```bash
python -m qmim.reproduce --demo . --config my_config.yaml
```

What you should see: the demo's printout, then `DEMO DONE -> …/outputs/demo_runs/<timestamp>`. Results go there; the
frozen snapshot is untouched. (Do not edit `config.yaml` itself: step 6 would then report differences.)

**Step 10. Optional, vendor access only: `--refresh`.** Teammates without GS Marquee, JPM DataQuery and LSEG
Workspace access must **not** run this. It re-pulls vendor data on Ribo's machine (vendor venv, LSEG governor client
`qmim-research`, 300 units per UTC day) and rebuilds the snapshot; see [REPRODUCE.md](REPRODUCE.md).

```bash
python -m qmim.reproduce --refresh            # Ribo only
```

**Step 11. Finish / clean up.**

```bash
deactivate                                   # leave the venv
rm -rf .venv outputs                          # optional: remove packages and your outputs (data stays)
```

To remove everything: `rm -rf ~/qmim/qmim_hc_snapshot_2026-10-28`.

### Windows (PowerShell)

**Step 0. Prerequisites.**

```powershell
py -3.12 --version
```

What you should see: `Python 3.12.x`. If you see `No suitable Python runtime found`: install Python 3.12
(64-bit) from <https://www.python.org/downloads/windows/>, tick **"Add python.exe to PATH"**, open a new PowerShell.
Free disk ≥ 2 GB (`Get-PSDrive C`).

**Step 1. Unzip into a short path without spaces** (Windows has a 260-character path limit; avoid OneDrive folders).

```powershell
New-Item -ItemType Directory -Force C:\qmim | Out-Null
Expand-Archive "$HOME\Downloads\qmim_hc_snapshot_2026-10-28.zip" -DestinationPath C:\qmim
cd C:\qmim\qmim_hc_snapshot_2026-10-28; dir
```

What you should see: `qmim`, `raw`, `derived`, `manifest.yaml`, `config.yaml`, `requirements-lock.txt`, … .
If you see `Path too long` / missing files: use `C:\qmim` exactly as above.

**Step 2. Get the code.** Already inside the zip (`qmim\`, `scripts\`, `tests\`).

**Step 3. Create the virtual environment.**

```powershell
py -3.12 -m venv .venv
```

**Step 4. Activate it.**

```powershell
.\.venv\Scripts\Activate.ps1
python --version
```

What you should see: prompt starts with `(.venv)`, `Python 3.12.x`.
If you see `running scripts is disabled on this system`: run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (answer `Y`), or skip activation and write
`.\.venv\Scripts\python.exe` instead of `python` in every command below.

**Step 5. Install the pinned packages (3–6 minutes).**

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements-lock.txt
```

What you should see: `Successfully installed …`. pip may add `colorama` (a Windows-only helper): that is fine.
If you see `Microsoft Visual C++ 14.0 or greater is required`: pip found no wheel, usually because Python is not
3.12 64-bit; reinstall Python 3.12 (64-bit) and redo steps 3–5. SSL / proxy errors:
`$env:HTTPS_PROXY="http://proxy:port"`; with a company certificate, `python -m pip install --cert company-ca.pem -r requirements-lock.txt`.

**Step 6. Reproduce.**

```powershell
python -m qmim.reproduce --from-snapshot .
```

Expected final line: `REPRODUCED OK -> …`. (On Windows without Developer Mode the data folders are copied instead
of linked; this needs ~200 MB extra temp space and is handled automatically.)

**Steps 7–9.** Same as macOS (paths use `\`; the Python snippet works unchanged).
Step 9: `Copy-Item config.yaml my_config.yaml`, edit in Notepad, then
`python -m qmim.reproduce --demo . --config my_config.yaml`.

**Step 10.** Do not run `--refresh` (vendor access only).

**Step 11. Clean up.**

```powershell
deactivate
Remove-Item -Recurse -Force .venv, outputs
```

### Troubleshooting FAQ

| Symptom | Fix |
|---|---|
| `python3.12: command not found` / `py -3.12` not found | install Python 3.12 from python.org; open a new terminal |
| prompt has no `(.venv)` | run step 4 again (each new terminal) |
| `No module named qmim` | `cd` into the snapshot folder first |
| `No module named pandas` (or numpy, yaml) | venv not active or step 5 skipped |
| `hash mismatch` | re-unzip; never edit `raw/`, `derived/`, `manifest.yaml`, `config.yaml` |
| `DIFFERENCES FOUND` with hashes OK | packages differ from `requirements-lock.txt`; recreate `.venv` |
| pip builds cvxpy / scikit-learn from source | wrong Python version or architecture; use python.org 3.12 (64-bit / universal) |
| SSL certificate errors | macOS: run "Install Certificates.command"; proxy: set `HTTPS_PROXY`; company certificate: `pip install --cert <file>` |
| out of disk | need ~1.5 GB; `python -m pip cache purge` |
| matplotlib / font warnings | harmless |

### Glossary

| Term | Meaning |
|---|---|
| venv (virtual environment) | a private folder (`.venv`) holding Python packages for this project only |
| Parquet | compressed column file format for tables; read with `pandas.read_parquet` |
| snapshot | the frozen zip of code + data + docs from one date, so everyone gets identical results |
| manifest | `manifest.yaml`: list of every file with its SHA-256 hash, source and license |
| NR / TR / GR / PR | net / total / gross / price return (NR = dividends reinvested after withholding tax) |
| FF5 | Fama-French five factors: market, size (SMB), value (HML), profitability (RMW), investment (CMA) |
| residual return | stock return minus what its FF5 betas explain; pairs are formed on these |
| TE (tracking error) | annualised volatility of portfolio minus benchmark return |
