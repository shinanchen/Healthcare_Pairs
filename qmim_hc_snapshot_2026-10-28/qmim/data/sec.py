"""SEC EDGAR (public): company ↔ ticker map, SIC lists, company metadata and XBRL ``dei`` frames.

Used for (a) finding health care registrants by SIC code, including ones that no longer trade, (b) shares
outstanding as stated on 10-K / 10-Q covers (for point-in-time market cap) and (c) public float (size of names
that later delisted, to measure the survivorship gap).

SEC fair-access rules: a descriptive User-Agent with a contact address is required and requests must stay under
10 per second. Set ``SEC_USER_AGENT`` to override the default contact. No API key is involved.
"""

from __future__ import annotations

import os
import re
import time

import pandas as pd
import requests

UA = os.environ.get("SEC_USER_AGENT", "QMIM class project (Columbia) rl3550@columbia.edu")
MIN_INTERVAL = 0.13
_last = [0.0]


def get(url: str, timeout: int = 60) -> requests.Response:
    wait = MIN_INTERVAL - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(4):
        _last[0] = time.monotonic()
        r = requests.get(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip, deflate"}, timeout=timeout)
        if r.status_code in (429, 503):
            time.sleep(2 ** attempt)
            continue
        return r
    return r


def company_tickers() -> pd.DataFrame:
    """Current registrants with a listed ticker: cik, name, ticker, exchange (SEC ``company_tickers_exchange``)."""
    r = get("https://www.sec.gov/files/company_tickers_exchange.json")
    r.raise_for_status()
    j = r.json()
    return pd.DataFrame(j["data"], columns=j["fields"])


def sic_ciks(sic: int, max_pages: int = 80) -> list[int]:
    """All CIKs EDGAR lists under a SIC code (active and inactive registrants)."""
    out: list[int] = []
    for page in range(max_pages):
        url = ("https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&SIC="
               f"{sic}&type=&dateb=&owner=include&start={page * 100}&count=100&output=atom")
        r = get(url)
        if r.status_code != 200:
            break
        ciks = [int(c) for c in re.findall(r"<cik>(\d+)</cik>", r.text)]
        out += ciks
        if len(ciks) < 100:
            break
    return sorted(set(out))


def submissions(cik: int) -> dict:
    """Registrant metadata: name, SIC, tickers, exchanges, incorporation, whether it files 10-K or 20-F."""
    r = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json")
    if r.status_code != 200:
        return {"cik": cik, "status": r.status_code}
    j = r.json()
    forms = set(j.get("filings", {}).get("recent", {}).get("form", []))
    return {
        "cik": cik, "status": 200, "name": j.get("name"), "sic": pd.to_numeric(j.get("sic"), errors="coerce"),
        "sic_desc": j.get("sicDescription"), "tickers": ",".join(t for t in j.get("tickers", []) if t),
        "exchanges": ",".join(e for e in j.get("exchanges", []) if e),
        "state_inc": j.get("stateOfIncorporation"), "fiscal_year_end": j.get("fiscalYearEnd"),
        "files_10k": bool(forms & {"10-K", "10-K405", "10-KT", "10-K/A"}),
        "files_20f": bool(forms & {"20-F", "40-F", "20-F/A"}),
        "former_names": "; ".join(f"{f.get('name')} (to {str(f.get('to'))[:10]})" for f in j.get("formerNames", [])),
    }


def frame(tag: str, unit: str, period: str) -> pd.DataFrame:
    """One XBRL frame, e.g. ``frame('EntityPublicFloat', 'USD', 'CY2015Q2I')``. Empty frame if not published."""
    r = get(f"https://data.sec.gov/api/xbrl/frames/dei/{tag}/{unit}/{period}.json")
    if r.status_code != 200:
        return pd.DataFrame(columns=["cik", "entity", "loc", "end", "val", "accn", "frame"])
    df = pd.DataFrame(r.json().get("data", []))
    if df.empty:
        return pd.DataFrame(columns=["cik", "entity", "loc", "end", "val", "accn", "frame"])
    df = df.rename(columns={"entityName": "entity"})
    df["end"] = pd.to_datetime(df["end"])
    df["frame"] = period
    return df[["cik", "entity", "loc", "end", "val", "accn", "frame"]]


def quarterly_frames(tag: str, unit: str, start_year: int = 2009, end: pd.Timestamp | None = None) -> pd.DataFrame:
    """All instant frames CY{y}Q{q}I from ``start_year`` up to ``end`` (default today), stacked."""
    end = end or pd.Timestamp.today()
    parts = []
    for y in range(start_year, end.year + 1):
        for q in range(1, 5):
            if pd.Timestamp(year=y, month=3 * q, day=1) > end:
                break
            f = frame(tag, unit, f"CY{y}Q{q}I")
            if len(f):
                parts.append(f)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
