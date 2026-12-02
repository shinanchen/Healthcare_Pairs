# Data dictionary

All files are parquet unless noted, with a `.prov.json` sidecar (sources, identifiers, pull times, method).
`data/` is local only (git-ignored). `data/MANIFEST.json` / `.md` list every file with rows, date range, licence
class and provenance; regenerate with `python scripts/build_data.py`.

Identifiers: `id` is the LSEG RIC of the security's primary quote (delisted names keep their `^`-suffixed RIC);
`yahoo` is the matching Yahoo symbol for listed names. Returns are decimal total returns per trading day.

## Processed (`data/processed/`, derived; local only)

| file | shape / key | columns | source and method |
|---|---|---|---|
| `security_master` (+ `.csv`) | one row per security (`id`) | `name, status (active/delisted), gics8, class_source (gics/trbc), retire_date, cusip, isin, yahoo, exchange, gics_industry, gics_sub_industry, hc_group, gics8_2008, gics8_2016, price_source` | LSEG search (active GICS 35 US listings; delisted TRBC Healthcare US ordinary shares ever >= USD 2bn), LSEG GICS; `hc_group` in {pharma, biotech, medtech, services, tools, hctech, unclassified} |
| `ret_daily` | date x id | daily total return | Yahoo adjusted close (listed names); LSEG `TR.TotalReturn1D` (delisted) |
| `price_raw_daily` | date x id | unadjusted close (USD) | Yahoo close x later split factors undone; LSEG `TR.PriceClose` |
| `dollar_volume_daily` | date x id | close x shares traded | Yahoo / LSEG `TR.Volume` |
| `mcap_daily` | date x id | market cap (USD) | LSEG quarter-end `TR.CompanyMarketCap` -> implied shares x unadjusted close; blank if the last cap is > 120 days old |
| `universe_monthly` | long: month end x id | `mcap_usd, price, adv_usd (63-day median dollar volume), ret_obs_252, elig_core, elig_wide, hc_group, status, ...` | point-in-time screens: core = mcap >= 2bn, price >= 5, ADV >= 10m; wide = 1bn / 5 / 5m |
| `benchmark_weights_monthly` | long: month end x id | `mcap_usd, name, hc_group, weight` | cap weights of core-eligible names (proxy for US HC benchmark weights; long-only variant) |
| `benchmark_returns_daily` | date x series | MSCI_World_HC_NR/GR/PR, SP500_HC_TR/NR/PR, SP500_PR, HC_Select_Sector_PR, STOXX600_HC_PR/NR/GR_EUR, ETFs (XLV, IXJ, IYH, VHT, XDWH.L, HLTW.L, WHEA.L, IBB, XBI, PPH, IHI, IHF, SPY, URTH), FF12_Hlth, FF49_Hlth/MedEq/Drugs, HC_US_CW | index levels: GS Marquee TREOD from 2013 (where within 5 bp of LSEG) else LSEG; ETFs Yahoo; French industries; HC_US_CW = core-eligible cap-weighted with previous-day caps |
| `rates_daily` | date | `dq_usd_gc_repo_on, dq_usd_sofr, dq_usd_effr` (JPM DataQuery), `router_usd.sofr, router_eur.estr, router_gbp.sonia` (source router), `fred_*` (when reachable), `rf_ff_daily` (Ken French RF, decimal per day), `cash_rate_pa, cash_rate_source` | % p.a. as published except `rf_ff_daily` |
| `futures_xav_daily`, `futures_fsth_daily` | date | `F_c1/_c2, days_c1/_c2, r_c1, div_est_c1, basis_bp_c1, fair_c1, mispricing_bp_c1, impl_fin_c1, fin_spread_bp_c1, carry_ann_pct_c1, ... , S, expiry_c1/_c2, roll_impl_fin, roll_spread_bp, roll_cost_bp, fut_ret, fut_tr, nr_ret` | LSEG `XAVc1/c2`, `FSTHc1/c2` settlements; GS underlyings (IXV, SXDP); financing SOFR (DQ; GC repo before 2018-04) / EUR STR (router, from 2019-10); realised dividends from TR/PR index pairs; ACT/360; formulas of `delta-one-monitor/d1/calc/basis.py` |
| `alphasense_A1..A8` | as delivered | columns of the prompt's CSV spec | `data/incoming/alphasense/` via `qmim/data/alphasense.py` (cited rows only) |

## Raw

| folder | licence | content |
|---|---|---|
| `data/raw_licensed/marquee/` | licensed | `treod_index_levels` (GS TREOD closes), probe JSON |
| `data/raw_licensed/dataquery/` | licensed | `usd_funding_rates` |
| `data/raw_licensed/lseg/` | licensed | searches, quarterly market caps, GICS, delisted daily data (`dead_daily/`), `index_levels`, `futures_hc_continuations`, `pull_log.jsonl` (unit cost per pull) |
| `data/raw_public/yahoo/` | public (no redistribution) | `close, adj_close, volume, events` |
| `data/raw_public/holdings/` | public | dated XLV holdings snapshots (SSGA) |
| `data/raw_public/fred/` | public | FRED series cache |
| `data/french/` | public (cite) | FF3 / FF5 / momentum (US, Developed, regions), 12 / 49 industries, daily and monthly |

## Shareable outputs (`outputs/`, derived statistics only)

`outputs/data/`: `universe_summary_yearend.csv`, `survivorship_gap_by_year.csv`, `benchmark_validation_monthly.csv`,
`benchmark_index_source_days.csv`, `rates_cross_check.json`, `futures_summary_by_year.csv`,
`weights_xlv_vs_capweight_latest.csv`, `msci_world_hc_weight_profile.json`, `qa_*.csv`, `qa_summary.json`,
`alphasense_ingest_status.json`. `outputs/ff_demo/`: regression tables and charts from `scripts/ff_demo.py`.

## Added 2026-10-28 (AlphaSense pack, intl, snapshot)

| dataset | grain / units | notes |
|---|---|---|
| `processed/alphasense/<table>.parquet` | one row per AlphaSense record | `cited`, `verified`, `cite_ids`, `cited_document`, `cited_date`, `<col>_raw`; NOT FOUND -> missing |
| `processed/event_calendar.parquet` | event rows | `date_status` confirmed / estimated / undated; `ticker_norm` = our symbol |
| `processed/pair_candidates_alphasense.parquet` | 31 candidate pairs | legs mapped to `security_master.id` / intl symbol; not validated |
| `processed/intl_ret_daily_usd.parquet` | daily, decimal USD total return | 46 non-US lines; local adj close x JPM FX |
| `processed/intl_dollar_volume_daily.parquet` | daily, USD | close x volume x FX |
| `processed/intl_master.parquet` | per symbol | Yahoo-search verification, currency, first / last date |
| `processed/residual_ff5_daily.parquet` | daily, decimal | FF5 residuals, t-1 rolling loadings (config.yaml) |
| `processed/fx_returns_daily.parquet` | daily, decimal | USD return of holding one unit of EUR, GBP, AUD, CHF, DKK, JPY |
| `raw_licensed/dataquery/fx_spot.parquet` | daily | EURUSD, GBPUSD, AUDUSD (USD per unit); USDCHF, USDDKK, USDJPY |
| `raw_licensed/marquee/edrvol_hc_atm.parquet` | daily, decimal vol | GS EDRVOL 1m / 3m, relative strike 1.0, three strike references |
| `outputs/data/coverage_table.csv` | series x source | date range, % non-missing |
