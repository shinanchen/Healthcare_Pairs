# licensed vendor data - do not redistribute

Everything under `data/raw_licensed/` was pulled with Polar's vendor entitlements for a Columbia QMIM class
project. It must stay on this machine: do not commit, email, upload or share it, and do not paste raw levels or
prices into reports. Class deliverables use derived statistics and charts only (`outputs/`).

| folder | vendor | what | how it was pulled |
|---|---|---|---|
| `marquee/` | GS Marquee (dataset `TREOD`, LSEG DataScope closes served by GS) | MSCI World HC NR / price, S&P 500 HC, SPX, Health Care Select Sector (IXV), STOXX Europe 600 HC price / NR / gross | `qmim/data/marquee.py` (MSCI series through the shared source router, ids `eq.msci_world_hc_nr`, `eq.msci_world_hc_pr`) |
| `dataquery/` | JPM DataQuery | USD GC repo O/N, SOFR, effective fed funds | `qmim/data/rates.py::pull_dataquery` |
| `lseg/` | LSEG Workspace (governor client `qmim-research`) | US HC security search (active + delisted), quarter-end market caps, GICS, delisted-name daily TR / price / volume, MSCI / S&P HC index levels, HC sector futures continuations, discovery probes | `qmim/data/lseg_hc.py`; every pull and its unit cost is logged in `lseg/pull_log.jsonl` |

Each parquet has a `.prov.json` sidecar or a pull-log entry with vendor, identifier, pull time and request count.
Credentials are never stored here; vendor clients read them from `~/.config/...` and report only SET / MISSING.

Teammates without vendor access run `python scripts/build_data.py --public-only` (Yahoo, FRED, Ken French).
