# Reproducing the QMIM health care data layer

The snapshot `qmim_hc_snapshot_<date>.zip` contains the code, `config.yaml`, pinned requirements, every dataset
(raw vendor series, public data, AlphaSense tables, derived panels) and `manifest.yaml` with a SHA-256 hash, source,
identifier, pull time and license tag for each file. No vendor access is needed to reproduce the results.
Foolproof step-by-step instructions for macOS / Linux and Windows, with expected output and fixes: `README.md` → How to run.

## Three steps (offline, no vendor access)

```bash
unzip qmim_hc_snapshot_2026-10-28.zip && cd qmim_hc_snapshot_2026-10-28
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-lock.txt   # Python 3.12 (built with 3.12.16, arm64)
.venv/bin/python -m qmim.reproduce --from-snapshot .
```

Step 3 checks every file against its hash in `manifest.yaml`. It then re-runs the Fama-French demo on the snapshot
(`scripts/ff_demo.py`) and recomputes the universe, benchmark-validation and futures summaries and the FF5 residuals.
Every table is compared with the frozen copy in `derived/results/`. Output goes to `outputs/reproduced/<snapshot>/`,
including `verification_report.csv`. The command ends with `REPRODUCED OK` (exit code 0); exit code 2 means a hash or
a table differs.

In the shared GitHub repository the licensed raw vendor files (`raw/gs`, `raw/jpm`, `raw/lseg`) are not included
(see `.gitignore`). Step 3 lists them as skipped rather than failing: the derived panels built from them are still
hash-checked and every table is recomputed, so the command still ends with `REPRODUCED OK` without vendor access.

All research parameters live in `config.yaml`: universe screens, dates, factor models, Newey-West rule, rolling and
residual windows, the TE budget and the cost / borrow assumption grids (`costs`). To try a variant, copy it and run
`.venv/bin/python -m qmim.reproduce --demo . --config my.yaml` (outputs in `outputs/demo_runs/<timestamp>/`; the
snapshot itself is not changed).

## Where things are

| folder | contents | license tag |
|---|---|---|
| `raw/gs`, `raw/jpm`, `raw/lseg` | GS Marquee, JPM DataQuery and LSEG series as pulled | raw-licensed (shared for this class project with Ribo's confirmation) |
| `raw/public` | Yahoo (US and intl), Ken French, SSGA XLV holdings | public |
| `raw/alphasense` | AlphaSense A1-A14 CSV packs | third-party research, cited per row |
| `derived/processed` | analysis-ready panels (Parquet, plus CSV for small tables) | derived |
| `derived/results` | FF tables and charts, QA, cross-checks, `coverage_table.csv` | derived |

Key panels: `security_master` (GICS sub-industry tags), `universe_monthly` (point-in-time screens), `ret_daily`,
`residual_ff5_daily`, `benchmark_returns_daily`, `rates_daily`, `fx_returns_daily`, `futures_{xav,fsth}_daily`,
`intl_ret_daily_usd`, `event_calendar` (confirmed / estimated / undated) and `pair_candidates_alphasense`.

## Refreshing from vendors (Ribo / anyone with access): two environments

The vendor clients (GS Marquee and JPM DataQuery through the monitor hub's `alt_sources`, the LSEG governor and the
source router) live on the shared monitors venv and are not installed in the project venv. The pull step therefore
runs there, and everything after it runs offline in the project venv:

```
vendor env (~/Downloads/dash-m15-bond-monitoring/_tools/.venv_arm64)   ->  data/raw_licensed, data/processed
project env (~/Downloads/qmim-hc-pairs/.venv)                          ->  integrate_alphasense, ff_demo, snapshot
```

```bash
.venv/bin/python -m qmim.reproduce --refresh                 # GS > JPM > LSEG > public, then snapshot (+ --lseg for LSEG backfills)
.venv/bin/python -m qmim.reproduce --refresh --public-only   # Yahoo / FRED / Ken French only (needs the LSEG universe cache)
.venv/bin/python -m qmim.reproduce --build-snapshot          # re-freeze current data (licensed raw included)
.venv/bin/python -m qmim.reproduce --build-snapshot --exclude-licensed-raw   # list GS/JPM/LSEG raw by identifier only
```

LSEG pulls go through the governor client `qmim-research` (300 units per UTC day; resets 00:00 UTC). Never raise the
budget from code.
