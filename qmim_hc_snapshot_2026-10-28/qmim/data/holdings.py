"""Public ETF holdings snapshots (fallback proxy for benchmark weights).

XLV (Health Care Select Sector SPDR) holds the Health Care Select Sector index (IXV), the underlying of the E-mini
Health Care Select Sector future, so its weights are the futures sleeve's look-through weights. SSGA publishes the
current file only; each run saves a dated snapshot, so point-in-time history accumulates from the first run.
MSCI World Health Care UCITS holdings (SPDR WHEA, iShares) could not be downloaded as data files (HTML / 404 on
2026-10-28); GS FactSet ETF constituents are HTTP 403. Historical MSCI weights: see AlphaSense A2.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone

import pandas as pd
import requests

from qmim import DATA

OUT = DATA / "raw_public" / "holdings"
SOURCES = {"XLV": "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/"
                  "holdings-daily-us-en-xlv.xlsx"}


def fetch(etf: str = "XLV") -> pd.DataFrame:
    r = requests.get(SOURCES[etf], headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    raw = pd.read_excel(io.BytesIO(r.content), header=None)
    hdr = raw.index[raw.apply(lambda row: row.astype(str).str.strip().eq("Ticker").any(), axis=1)][0]
    as_of = next((str(v) for v in raw.iloc[:hdr, :].astype(str).values.ravel() if "As of" in v), "")
    df = raw.iloc[hdr + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[hdr]]
    df = df[df["Ticker"].notna() & df["Weight"].notna()]
    df = df.rename(columns={"Ticker": "ticker", "Name": "name", "Weight": "weight_pct", "Sector": "sector",
                            "Shares Held": "shares", "Identifier": "identifier", "SEDOL": "sedol"})
    df["weight_pct"] = pd.to_numeric(df["weight_pct"], errors="coerce")
    df = df[df["weight_pct"].notna()]
    stamp = pd.Timestamp(as_of.replace("As of", "").strip()).date() if as_of else datetime.now().date()
    df.insert(0, "as_of", pd.Timestamp(stamp))
    df.insert(0, "etf", etf)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{etf.lower()}_{stamp:%Y-%m-%d}.parquet"
    df.astype({c: str for c in df.columns if df[c].dtype == object}).to_parquet(f)
    f.with_suffix(".prov.json").write_text(json.dumps({
        "vendor": "State Street Global Advisors (public holdings file)", "url": SOURCES[etf], "as_of": str(stamp),
        "rows": int(len(df)), "weight_sum_pct": round(float(df["weight_pct"].sum()), 2),
        "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1))
    return df


def snapshots(etf: str = "XLV") -> pd.DataFrame:
    fs = sorted(OUT.glob(f"{etf.lower()}_*.parquet"))
    return pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True) if fs else pd.DataFrame()
