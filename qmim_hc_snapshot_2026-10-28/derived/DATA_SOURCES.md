# Data sources: retrieval instructions and licensing

For graders and readers without our vendor access. Licensed data (LSEG, MSCI, JPM DataQuery, GS Marquee, WRDS) is
**not** included in this repository and must not be redistributed; only code, derived statistics and the public
Ken French files' URLs are shared. Each stored dataset has a `<name>.prov.json` sidecar recording source, series
ID / RIC, fields and pull time, so any number in the paper can be traced to a pull.

## 1. Kenneth R. French Data Library (public)

- URL: <https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html>
- Files (daily, CSV zip): `F-F_Research_Data_5_Factors_2x3_daily_CSV.zip`, `F-F_Momentum_Factor_daily_CSV.zip`,
  `{North_America,Europe,Japan,Asia_Pacific_ex_Japan,Developed}_5_Factors_Daily_CSV.zip`,
  `{North_America,Europe,Japan,Developed}_Mom_Factor_Daily_CSV.zip`, `Asia_Pacific_ex_Japan_MOM_Factor_Daily_CSV.zip`,
  `49_Industry_Portfolios_daily_CSV.zip`.
- Reproduce: `python scripts/fetch_french.py` (values stored as decimals; −99.99 / −999 treated as missing).
- Licence: free for research; cite Fama and French and the library. The library revises history occasionally, so
  record the pull date (stored in provenance).

## 2. LSEG Workspace / Refinitiv (Columbia library licence)

- Access: Columbia Business School library / Watson Library Workspace terminals, or the Workspace desktop app with a
  university login. Python: `lseg-data` 2.1.1 desktop session.
- Datasets (RICs / fields to be confirmed by `scripts/probe_lseg.py`; nothing is verified yet, see FEASIBILITY.md):
  MSCI World Health Care index (net and price, USD) levels; index constituents as of date
  (`TR.IndexConstituentRIC`, `SDate`); daily prices (`TRDPRC_1`, `BID`, `ASK`, `ACVOL_UNS`); total return and market
  cap (`TR.TotalReturn1D`, `TR.CompanyMarketCap`); GICS industry as of date (`TR.GICSIndustryCode`, `SDate`);
  I/B/E/S earnings report dates (`TR.EPSActReportDate`).
- Without access: CRSP/Compustat via WRDS (section 5) cover the US design; MSCI index levels are available to MSCI
  licensees at msci.com (end-of-day index data, "Net" variant).
- Licence: internal academic research only; no redistribution of raw data or MSCI index levels.

## 3. JPM DataQuery

- Access: JPMorgan Markets DataQuery API (OAuth client credentials) or the DataQuery web UI.
- Series used (verified ENTITLED 2026-10-22):
  - USD Treasury GC repo overnight: instrument `1fc547d47e6d9687e7d6e82f89c4ee88-DQGNMTMMTFIM`, attribute `MMKT_RATE`, from 2000-01-03.
  - SOFR: `16e21fdc67c1805c528caf96ada02b6e-DQCBNKIRTFIM`, `LEVEL`, from 2018-04-02.
  - Fed funds effective: `086b77d2c39f4afbe5dc5dc3730e6e20-DQCBNKIRTFIM`, `LEVEL`, from 2016-03-01.
  - GBP OIS (SONIA) 1D: `013857d7b1a16981cf9bcd611931a68d-DQOISSSWPFIM`, `rate`, from 2007-03-30.
  - EUR OIS (ESTR) 1D: `eb9bf990c7122b67e971aedbb52dd0b0-DQOISSSWPFIM`, `rate`, from 2020-08-03.
- Without access: public equivalents are FRED (`SOFR`, `EFFR`, `DTB3`), ECB SDW (€STR), Bank of England (SONIA).
- Licence: JPM client terms; internal use, no redistribution.

## 4. GS Marquee

- Access: Marquee API / `gs_quant`. Risk-model metadata is visible to us but numeric risk-model data and the
  `SLAS` stock-loan dataset return HTTP 403, so **no Marquee data is used**. Recorded for completeness.

## 5. WRDS (CRSP, Compustat) – to be confirmed with the teaching team

- CRSP daily stock file (returns incl. delisting returns, bid/ask, shares), Compustat (`rdq` earnings dates,
  historical GICS `co_hgic`, short interest). Access via Columbia WRDS account; Python `wrds` package.
- Not set up on this machine (no package, no `~/.pgpass`).
- Licence: WRDS subscriber terms; no redistribution.

## 6. Assumptions in place of data

- Decision (Ribo, 2026-10-28): trading costs and borrow use fixed assumption grids (`config.yaml` → `costs`); no GS
  bid/ask pull and no new GS entitlements (SLAS, S3, risk models). Factor set is FF5 only.
- Spread: one-way half-spread 2 / 5 / 10 bp (large cap), 5 / 10 / 20 bp (small / mid cap).
- Borrow cost: 30 bp/yr general collateral, 100 bp warm, 300 bp hard to borrow (no entitled borrow data).
- Impact: ~9 bp (large cap) / ~19 bp (small cap) per trade (Frazzini, Israel and Moskowitz).

## 7. Source priority and what each vendor serves (2026-10-28)

Routing: GS Marquee first for equity-side series (index levels, implied vol, baskets, positioning); JPM DataQuery
first for rates, financing, FX and macro; LSEG (governor client `qmim-research`) only for what neither serves
(single-stock prices / TR, volume, market cap, GICS, constituents, corporate actions); public last. Every entitlement
was verified by probe: `scripts/probe_vendor_hc.py`, `probe_marquee_hc2.py`, `probe_marquee_hc3.py`,
`probe_futures.py`, `probe_vol_fx.py` (results in `data/_probes/`).

| series | served by | identifier (verified by vendor search / probe) | cross-check |
|---|---|---|---|
| MSCI World HC NR / price (USD) | GS TREOD (from 2013), LSEG before | GS asset `MAT1R4S2KK1BBFVT` (M1WO0HC), `MAS85CFVE1FD1QED` (MXWO0HC); LSEG `.dMIWO0HC00NUS/PUS` | router validation PASS (MAE 0.07 / 0.09 bp) |
| MSCI World HC gross, S&P 500 HC TR / NR | LSEG | `.dMIWO0HC00GUS`, `.TRGSPA`, `.NTRGSPA` | XLV, FF12 Hlth |
| S&P 500 HC price, SPX, IXV, STOXX 600 HC price / NR / gross | GS TREOD | `MANW3BN73RX9RYDG`, `MA4B66MW5E27U8P32SB`, `MA4B66MW5E27U8P32CA`, `MA4B66MW5E27U8P32UM`, `MANG6AYBJKYG5SG6`, `MA2RSE5TTB285YW3` | futures basis |
| USD GC repo, SOFR, EFFR | JPM DataQuery | see `qmim/data/rates.py::DQ_IDS` | router SOFR (0.0 bp) |
| EUR STR, SONIA | source router (ECB, BoE) | `eur.estr`, `gbp.sonia` | – |
| FX spot EURUSD, USDCHF, USDDKK, GBPUSD, USDJPY (2000→) | JPM DataQuery | `DB(CFX,EUR,)` etc., `qmim/data/rates.py::FX_EXPR` | – |
| Single-name implied vol, 1m / 3m, relative strike 1.0 (2022-10→) | GS `EDRVOL_PERCENT_V1_STANDARD` | bbid `JNJ UN`, `LLY UN`, `PFE UN`, `TMO UN`, `UNH UN`, `AZN LN` (all HC names in its 74-name coverage) | – |
| HC sector futures | LSEG | `XAVc1/c2` (underlying `.IXV`), `FSTHc1/c2` (`.SXDP`) | GS underlyings |
| Stock universe, market cap, GICS, delisted-name prices | LSEG | searches in `qmim/data/lseg_hc.py` | Yahoo (JNJ, MDT daily TR) |
| Listed-name prices / volume, ETFs | Yahoo (public) | tickers | LSEG |
| XLV holdings (IXV weights) | SSGA public file | – | our cap weights |
| Fama-French factors, industries | Ken French library | – | – |
| Non-US HC large caps (Novo, Roche, Novartis, AZ, Sanofi, GSK, ... 38 names), ADRs, XDWH.L / XDWH.DE | Yahoo (public) | symbols returned by Yahoo search (`raw_public/yahoo_intl/symbols.parquet`) | AlphaSense A8 quotes (same feed, not independent) |
| Roche non-voting equity | Yahoo `ROP.SW` (continuous history; ROG -> ROP on 2026-03-17) | `docs/security_history_corrections.csv` | bearer `RO.SW` (different class, never spliced) |
| AlphaSense A1-A8 (benchmark proxies, corporate actions, events, pair candidates, research) | AlphaSense pack 2026-10-28 | cited document / date per row | vendor data where numeric |

Not available (403 / denied / no data): GS single-stock assets (ticker lookup returns Company / CDS only), FactSet ETF
holdings / NAV / reference, SLAS borrow, PBFF positioning, SEDOL lookup, single-stock market impact,
FactSet capital structure, risk-model numbers, futures assets; implied vol for XLV / IXV / MSCI / S&P 500 HC (not in
GS coverage); DataQuery equity indices, QDS factor performance, JPM SIFT sector-factor indices, HC futures.
Not queried: S3 short interest (keyed by SEDOL, which is denied) and PBFA (keyed by client strategy). No GS / JPM
factor baskets could be queried, so Ken French factors stand alone (no vendor comparison).

LSEG checks (2026-10-28): MSCI World HC constituent lists return weights only (RICs and names masked: 114 names now,
127 at 2015-12-31), so point-in-time MSCI constituents are not available from LSEG; GS index constituents are 403.
LSEG gross MSCI World HC levels reproduce the MSCI factsheet exactly (1Y 13.89 %, 5Y 11.60 % p.a., 5Y sd 14.34 % to
2024-07-31; `outputs/data/A8_factsheet_check.csv`); GS and LSEG levels agree within 0.16 bp on the A8 dates.
The daily return series `MSCI_World_HC_GR` in `benchmark_returns_daily` has missing days (compounding understates);
use NR (primary) or GR levels.
