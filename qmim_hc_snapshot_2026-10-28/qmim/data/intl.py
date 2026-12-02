"""Non-US health care large caps and the investable MSCI World HC proxy (public Yahoo data, USD via JPM FX).

The LSEG universe is US-listed only, while MSCI World Health Care is roughly a third non-US. This module adds
the main non-US constituents and the benchmark ETF lines with Yahoo symbols verified through Yahoo's own search
(``verify_symbols``; nothing typed in is used unless search returns it), then converts local total returns to USD
with JPM DataQuery London-close FX (``raw_licensed/dataquery/fx_spot.parquet``).

Security-history corrections (``CORRECTIONS``) splice share-class / symbol changes so no wrong-class history is used:
Roche's non-voting securities (SIX ``ROG``) last traded 2026-03-16; replacement participation certificates (``ROP``)
trade from 2026-03-17 (Roche H1 2026 interim report, via AlphaSense A2/A4). The bearer share (``RO.SW``) is a
different class and is never spliced in.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from qmim import DATA
from qmim.data import yahoo

RAW = DATA / "raw_public" / "yahoo_intl"
PROC = DATA / "processed"
FX_FILE = DATA / "raw_licensed" / "dataquery" / "fx_spot.parquet"

# (Yahoo search query, required symbol suffix, name check) - main non-US MSCI World HC names, ETF lines, ADRs
SEARCH = [
    ("Novo Nordisk", ".CO", "Novo"), ("Roche Holding", ".SW", "Roche"), ("Novartis", ".SW", "Novartis"),
    ("AstraZeneca", ".L", "AstraZeneca"), ("Sanofi", ".PA", "Sanofi"), ("GSK", ".L", "GSK"),
    ("Siemens Healthineers", ".DE", "Siemens"), ("Fresenius Medical Care", ".DE", "Fresenius Medical"),
    ("Fresenius SE", ".DE", "Fresenius SE"), ("Sandoz", ".SW", "Sandoz"), ("Lonza", ".SW", "Lonza"),
    ("Alcon", ".SW", "Alcon"), ("EssilorLuxottica", ".PA", "Essilor"), ("Bayer AG", ".DE", "Bayer"),
    ("Merck KGaA", ".DE", "Merck"), ("argenx", ".BR", "argenx"), ("UCB SA", ".BR", "UCB"),
    ("Smith & Nephew", ".L", "Smith"), ("Coloplast", ".CO", "Coloplast"), ("Sonova", ".SW", "Sonova"),
    ("Straumann", ".SW", "Straumann"), ("Grifols", ".MC", "Grifols"), ("Genmab", ".CO", "Genmab"),
    ("Sartorius Stedim", ".PA", "Sartorius"), ("Qiagen", ".DE", "Qiagen"), ("Galderma", ".SW", "Galderma"),
    ("CSL Limited", ".AX", "CSL"), ("Cochlear", ".AX", "Cochlear"), ("Chugai Pharmaceutical", ".T", "Chugai"),
    ("Daiichi Sankyo", ".T", "Daiichi"), ("Takeda Pharmaceutical", ".T", "Takeda"), ("Hoya Corporation", ".T", "Hoya"),
    ("Terumo", ".T", "Terumo"), ("Astellas Pharma", ".T", "Astellas"), ("Otsuka Holdings", ".T", "Otsuka"),
    ("Olympus Corporation", ".T", "Olympus"), ("Eisai", ".T", "Eisai"), ("Shionogi", ".T", "Shionogi"),
    ("Xtrackers MSCI World Health Care", ".L", "Xtrackers"), ("Xtrackers MSCI World Health Care", ".DE", "Xtrackers"),
    ("Novo Nordisk", "", "Novo"), ("AstraZeneca", "", "AstraZeneca"), ("Novartis", "", "Novartis"),
    ("Sanofi", "", "Sanofi"), ("GSK", "", "GSK"), ("Roche Holding", "", "Roche"),
]
CCY = {".CO": "DKK", ".SW": "CHF", ".L": "GBp", ".PA": "EUR", ".DE": "EUR", ".BR": "EUR", ".MC": "EUR",
       ".AX": "AUD", ".T": "JPY", "": "USD"}
ETF_USD_LINES = {"XDWH.L"}  # London ETF line quoted in USD (not GBp)
CORRECTIONS = [
    {"entity": "Roche Holding AG non-voting equity", "old_symbol": "ROG.SW", "new_symbol": "ROP.SW",
     "old_last_trade": "2026-03-16", "new_first_trade": "2026-03-17", "ratio": 1.0,
     "rule": "use ROG.SW history to 2026-03-16 and ROP.SW from 2026-03-17 (economically equivalent replacement "
             "participation certificate); never splice the bearer share RO.SW",
     "source": "Roche H1 2026 interim report (2026-07-23), AlphaSense A2/A4 cite as_search:2520"},
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def verify_symbols(pause: float = 0.3) -> pd.DataFrame:
    """Yahoo search per (query, suffix): every matching symbol returned (all Roche lines kept for the splice)."""
    yf = yahoo._yf()
    rows = []
    for q, sfx, key in SEARCH:
        try:
            quotes = yf.Search(q, max_results=10, news_count=0).quotes
        except Exception as exc:  # noqa: BLE001
            rows.append({"query": q, "suffix": sfx, "error": f"{type(exc).__name__}"})
            continue
        for x in quotes:
            sym, name = x.get("symbol", ""), (x.get("longname") or x.get("shortname") or "")
            ok_sfx = sym.endswith(sfx) if sfx else ("." not in sym and x.get("exchange") in ("NYQ", "NMS", "NGM", "ASE"))
            if ok_sfx and key.lower() in name.lower() and x.get("quoteType") in ("EQUITY", "ETF"):
                rows.append({"query": q, "suffix": sfx, "symbol": sym, "name": name, "exchange": x.get("exchange"),
                             "quote_type": x.get("quoteType"), "verified_by": "yahoo search", "searched_at": _now()})
                if key != "Roche":
                    break
        time.sleep(pause)
    return pd.DataFrame(rows).drop_duplicates("symbol")


def pull(symbols: list[str], start: str = "2000-01-01") -> dict:
    wide, ev, failed = yahoo.download(symbols, start=start)
    RAW.mkdir(parents=True, exist_ok=True)
    for k, w in wide.items():
        w.to_parquet(RAW / f"{k}.parquet")
    ev.to_parquet(RAW / "events.parquet")
    prov = {"vendor": "Yahoo Finance via yfinance", "version": __import__("yfinance").__version__, "pulled_at": _now(),
            "start": start, "requested": len(symbols), "failed": failed, "symbols": symbols,
            "symbol_verification": "data/raw_public/yahoo_intl/symbols.parquet (Yahoo search)"}
    (RAW / "pull.prov.json").write_text(json.dumps(prov, indent=1))
    return prov


def ccy_of(sym: str) -> str:
    if sym in ETF_USD_LINES:
        return "USD"
    sfx = "." + sym.rsplit(".", 1)[1] if "." in sym else ""
    return CCY.get(sfx, "USD")


def fx_usd_per_unit() -> pd.DataFrame:
    """USD value of one unit of each currency (JPM London close)."""
    fx = pd.read_parquet(FX_FILE)
    out = pd.DataFrame({"EUR": fx["EURUSD"], "GBP": fx["GBPUSD"], "AUD": fx["AUDUSD"], "CHF": 1 / fx["USDCHF"],
                        "DKK": 1 / fx["USDDKK"], "JPY": 1 / fx["USDJPY"], "USD": 1.0})
    out["GBp"] = out["GBP"] / 100
    return out


def apply_corrections(adj: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Splice symbol / class changes (CORRECTIONS) into the new symbol's column; returns (frame, check rows)."""
    adj = adj.copy()
    checks = []
    for c in CORRECTIONS:
        o, n = c["old_symbol"], c["new_symbol"]
        if n not in adj:
            checks.append({**c, "status": f"{n} missing"})
            continue
        new = adj[n]
        old = adj[o] if o in adj else pd.Series(dtype=float)
        cut = pd.Timestamp(c["new_first_trade"])
        first_new = new.first_valid_index()
        overlap = pd.concat([old, new], axis=1, keys=["old", "new"]).dropna()
        info = {**c, "new_first_obs": first_new, "old_last_obs": old.last_valid_index() if len(old.dropna()) else None,
                "overlap_days": len(overlap),
                "overlap_max_rel_diff_pct": float(100 * (overlap["new"] / overlap["old"] - 1).abs().max()) if len(overlap) else None}
        if first_new is not None and first_new < cut - pd.Timedelta(days=5):
            info["status"] = "provider already carries continuous history under the new symbol"
        elif len(old.dropna()):
            spliced = pd.concat([old[old.index < cut] * c["ratio"], new[new.index >= cut]])
            spliced = spliced[~spliced.index.duplicated()]
            adj[n] = spliced.reindex(adj.index)
            info["status"] = "spliced old -> new at new_first_trade"
        else:
            info["status"] = "old symbol history not available from provider: series starts at new_first_trade"
        r = adj[n].pct_change(fill_method=None)
        info["ret_on_splice_day_pct"] = float(100 * r.get(r.index[r.index >= cut][0], np.nan)) if (r.index >= cut).any() else None
        checks.append(info)
    return adj, checks


def usd_returns(adj: pd.DataFrame) -> pd.DataFrame:
    """Daily USD total returns: (1 + local TR) x (1 + FX return) - 1, FX at the same calendar date (ffill <= 3d)."""
    fx = fx_usd_per_unit()
    loc = adj.pct_change(fill_method=None)
    out = {}
    for s in adj.columns:
        c = ccy_of(s)
        f = fx[c if c != "GBp" else "GBp"].reindex(adj.index.union(fx.index)).ffill(limit=3).reindex(adj.index)
        fr = f.pct_change(fill_method=None) if c != "USD" else 0.0
        out[s] = (1 + loc[s]) * (1 + fr) - 1
    return pd.DataFrame(out).where(adj.notna())
