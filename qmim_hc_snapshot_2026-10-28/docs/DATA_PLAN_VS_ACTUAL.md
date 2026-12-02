# Data plan vs actual (2026-10-28)

Planned = the CRSP / Compustat-style field list in the original brief. Actual = what the pipeline delivers today and
from which vendor. Source priority: GS Marquee > JPM DataQuery > LSEG > public. Entitlements were verified by probe
(`data/_probes/gs_stocks_2026-10-28.json`, `gs_stocks2_…`, `gs_s3_factors_…`).

| Planned field (CRSP / Compustat analogue) | Actual source | Status |
|---|---|---|
| Daily total return, live US names (CRSP RET) | Yahoo adjusted close | done; GS TREOD has closes for live names but no dividends, so Yahoo stays primary for TR |
| Daily total return, delisted US names | LSEG TR (governor `qmim-research`) | 255 of 259 pulled, 242 validated OK, 13 flagged, 3 without data (WLP^L04, Aw^K06, one more) |
| GS cross-check for delisted names | GS TREOD by RIC root / CUSIP | 26 of 259 resolve (20 by RIC root, 6 by CUSIP); price only |
| Delisting return (CRSP DLRET) | none | approximation: last trade + A2 / A9 deal terms |
| Closing bid / ask (CRSP BIDLO/ASKHI, BID/ASK) | GS TREOD bidPrice / askPrice | not used: Ribo chose a fixed spread assumption grid (`config.yaml` costs.half_spread_bp); TREOD bid/ask kept only for the 26 GS-resolved delisted names |
| Adjustment factor (Compustat AJEXDI) | GS TREOD adjusted / unadjusted close | derivable from the same fields; not built |
| Shares outstanding / market cap | LSEG | done; S3 shares-out cross-check NOT ENTITLED |
| Volume / ADV | Yahoo, LSEG | done |
| GICS sub-industry, point-in-time | LSEG current GICS | current only; LSEG ignores SDate; Barra / Axioma exposures NOT ENTITLED |
| Benchmark MSCI World HC NR / PR / GR | GS TREOD (2013+), LSEG | done; A10 factsheet 1Y / 3Y / 5Y match within 0.01 pp |
| Risk-free, repo, SOFR | JPM DataQuery, FRED / router | done |
| FX | JPM DataQuery | done |
| Futures (XAV, FSTH) | LSEG + GS index + DQ rates | done |
| Fama-French factors incl. regional monthly | Ken French library | done |
| Implied vol | GS EDRVOL | 6 names |
| Borrow fees | GS SLAS | NOT ENTITLED (403); fixed grid 30 / 100 / 300 bp p.a. (`config.yaml` costs.borrow_bp_pa), no new entitlement requested |
| Long / short interest | GS S3 Partners | NOT ENTITLED (403) |
| Risk-model factor returns / exposures | GS Barra / Axioma / Wolfe | factor lists only; data endpoint 403; decision: FF5 only |
| Index constituents history | LSEG weights (names masked) + AlphaSense A2 / A9 + US PIT approximation | approximation; see constituent_history_approximation.json |
