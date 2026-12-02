"""LSEG pulls for the health care universe (licensed; cached under ``data/raw_licensed/lseg/``).

Every step is cached as parquet and skipped when the cache exists, so a run stopped by the daily budget resumes
where it left off. Each step appends {step, cost, rows, pulled_at, ids} to ``pull_log.jsonl`` (provenance).
Identifiers used here were all returned by LSEG search on 2026-10-28 (see ``_discovery/``); none are typed in.

Cost model observed on 2026-10-28 (governor units, client ``qmim-research``): search = 2, get_data = 2,
daily TR-field history = ~6 per RIC for 24 years, pricing history (TRDPRC_1) = 1 per RIC per 2,700-row window.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pandas as pd

from qmim import DATA
from qmim.data import lseg

RAW = DATA / "raw_licensed" / "lseg"
LOG = RAW / "pull_log.jsonl"

# Returned by LSEG index search 2026-10-28 (_discovery/index_search.json).
INDEX_RICS = {
    ".dMIWO0HC00NUS": "MSCI World Health Care Sector Net Index USD (daily)",
    ".dMIWO0HC00GUS": "MSCI World Health Care Sector Gross Index USD (daily)",
    ".dMIWO0HC00PUS": "MSCI World Health Care Sector Price Index USD (daily)",
    ".TRGSPA": "S&P 500 Health Care (Sector) Total Return",
    ".NTRGSPA": "S&P 500 Health Care (Sector) Index Net Return",
    ".SPXHC": "S&P 500 Health Care (Sector) price",
}
PRIMARY_VENUES = [
    "NYSE Consolidated", "NASDAQ Global Select Consolidated", "NASDAQ Global Market Consolidated",
    "NASDAQ Capital Market Consolidated", "NYSE American Consolidated", "New York Stock Exchange",
    "NASDAQ Stock Exchange Global Select Market", "NASDAQ Stock Exchange Global Market",
    "NASDAQ Stock Exchange Capital Market", "NYSE American", "NASDAQ INTERMARKET",
]
SEARCH_SELECT = ("RIC,DTSubjectName,IsPrimaryRIC,GicsCode,ExchangeCountry,ExchangeName,AssetState,ListingStatus,"
                 "RetireDate,MktCapCompanyUsd,TickerSymbol,CUSIP,ISIN,OldQuoteTickers")
DAILY_TR_FIELDS = ["TR.TotalReturn1D", "TR.PriceClose", "TR.Volume", "TR.CompanyMarketCap"]
# GICS 2023 structure, sector 35 (public MSCI/S&P classification structure; names only, no data).
GICS35 = {
    "35101010": ("Health Care Equipment & Supplies", "Health Care Equipment"),
    "35101020": ("Health Care Equipment & Supplies", "Health Care Supplies"),
    "35102010": ("Health Care Providers & Services", "Health Care Distributors"),
    "35102015": ("Health Care Providers & Services", "Health Care Services"),
    "35102020": ("Health Care Providers & Services", "Health Care Facilities"),
    "35102030": ("Health Care Providers & Services", "Managed Health Care"),
    "35103010": ("Health Care Technology", "Health Care Technology"),
    "35201010": ("Biotechnology", "Biotechnology"),
    "35202010": ("Pharmaceuticals", "Pharmaceuticals"),
    "35203010": ("Life Sciences Tools & Services", "Life Sciences Tools & Services"),
}


def log(step: str, cost: int, rows: int, ids=None, **extra) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    rec = {"step": step, "vendor": "LSEG Workspace (lseg-data desktop session)", "client": lseg.CLIENT,
           "cost": cost, "rows": rows, "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "ids": ids if ids is None or len(ids) <= 50 else f"{len(ids)} ids", **extra}
    with open(LOG, "a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")


def cached(name: str) -> pd.DataFrame | None:
    p = RAW / f"{name}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def save(name: str, df: pd.DataFrame) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    df.to_parquet(RAW / f"{name}.parquet")


def _flat(df: pd.DataFrame) -> pd.DataFrame:
    """get_history multi-RIC frame (RIC, field) -> long (date, ric, field columns)."""
    if not isinstance(df.columns, pd.MultiIndex):
        return df
    out = df.stack(level=0, future_stack=True).rename_axis(["date", "ric"]).reset_index()
    return out


def index_history(start: str = "1998-12-31", end: str | None = None) -> pd.DataFrame:
    name = "index_levels"
    if (c := cached(name)) is not None:
        return c
    end = end or pd.Timestamp.today().strftime("%Y-%m-%d")
    rics = list(INDEX_RICS)
    b = lseg.used()
    data, cov = lseg.get_history(rics, ["TRDPRC_1"], start, end, max_cost=6 * len(rics))
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = [c[0] for c in data.columns]
    data.index = pd.DatetimeIndex(data.index).normalize()
    data.index.name = "date"
    data = data.apply(pd.to_numeric, errors="coerce")
    save(name, data)
    log(name, lseg.used() - b, len(data), rics, field="TRDPRC_1", start=start, end=end,
        coverage=json.loads(cov.to_json(orient="records", date_format="iso")) if cov is not None else None)
    return data


def search_us_hc(tag: str, filt: str, top: int = 5000) -> pd.DataFrame:
    name = f"search_{tag}"
    if (c := cached(name)) is not None:
        return c
    ld = lseg.session()
    b = lseg.used()
    df = lseg.search(view=ld.discovery.Views.EQUITY_QUOTES, query="", top=top, filter=filt, select=SEARCH_SELECT)
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(lambda v: "|".join(map(str, v)) if isinstance(v, (list, tuple)) else v)
    save(name, df)
    log(name, lseg.used() - b, len(df), None, filter=filt, top=top, capped=len(df) >= top)
    return df


def dead_windows() -> list[tuple[str, str]]:
    return [("2001-01-01", "2006-12-31"), ("2007-01-01", "2011-12-31"), ("2012-01-01", "2016-12-31"),
            ("2017-01-01", "2020-12-31"), ("2021-01-01", "2023-06-30"), ("2023-07-01", "2026-12-31")]


def search_dead() -> pd.DataFrame:
    """Retired US ordinary shares classified TRBC Healthcare (retired quotes carry TRBC but no GICS in search).

    A GICS-based filter misses most delistings (Celgene, Allergan, Bard ...), so TRBC is used here; companies
    TRBC files outside Healthcare (e.g. Aetna, Express Scripts) are still missed and listed as a known gap.
    """
    venues = " or ".join(f"ExchangeName eq '{v}'" for v in PRIMARY_VENUES)
    parts = []
    for a, z in dead_windows():
        f = (f"ExchangeCountry eq 'USA' and AssetState eq 'DC' and RCSAssetCategoryLeaf eq 'Ordinary Share' "
             f"and RCSTRBC2012Name eq 'Healthcare' and RetireDate ge {a} and RetireDate le {z} and ({venues})")
        parts.append(search_us_hc(f"us_hc_dead_trbc_{a[:4]}_{z[:4]}", f))
    return pd.concat(parts, ignore_index=True)


def dead_companies(dead: pd.DataFrame, active: pd.DataFrame) -> pd.DataFrame:
    """One RIC per retired company: consolidated / primary-venue quote, dropping REITs and venue-only moves."""
    d = dead.copy()
    d = d[~d["RCSTRBC2012Leaf"].astype(str).str.contains("REIT", case=False)]
    d = d[~d["DTSubjectName"].astype(str).str.contains(r"\bADR\b|Depositary|American Dep|When Issued|Units",
                                                         case=False, regex=True)]
    act_cusips = set(active["CUSIP"].dropna().astype(str))
    d = d[~d["CUSIP"].astype(str).isin(act_cusips)]
    ex = d["ExchangeName"].astype(str)
    d["venue_rank"] = 3
    d.loc[ex.isin(["New York Stock Exchange", "NASDAQ Stock Exchange Global Select Market",
                   "NASDAQ Stock Exchange Global Market", "NASDAQ Stock Exchange Capital Market", "NYSE American"]),
          "venue_rank"] = 1
    d.loc[ex.str.endswith("Consolidated"), "venue_rank"] = 0
    d = d[d["venue_rank"] < 3]
    d["RetireDate"] = pd.to_datetime(d["RetireDate"], errors="coerce")
    d["key"] = d["CUSIP"].fillna(d["DTSubjectName"].astype(str))
    d = d.sort_values(["key", "venue_rank", "RetireDate"], ascending=[True, True, False])
    return d.drop_duplicates("key", keep="first").reset_index(drop=True)


def gics_code(v) -> str:
    m = re.search(r"\b(35\d{6})\b", str(v))
    return m.group(1) if m else ""


def company_table(active: pd.DataFrame, dead: pd.DataFrame) -> pd.DataFrame:
    """One row per company: active primary RIC, else the best dead RIC (consolidated venue, latest retire date).

    Drops REITs (GICS 60), ADRs / depositary shares, when-issued lines (``_w``) and dead quotes whose CUSIP still
    has an active primary listing (venue moves, not delistings).
    """
    a = active.assign(status="active")
    d = dead.assign(status="delisted")
    both = pd.concat([a, d], ignore_index=True)
    both["gics8"] = both["GicsCode"].map(gics_code)
    both = both[both["gics8"] != ""]
    name = both["DTSubjectName"].astype(str)
    both = both[~name.str.contains(r"\bADR\b|Depositary|American Dep", case=False, regex=True)]
    both = both[~both["RIC"].astype(str).str.contains("_w", regex=False)]
    act_cusips = set(a["CUSIP"].dropna().astype(str))
    dead_mask = both["status"].eq("delisted")
    both = both[~(dead_mask & both["CUSIP"].astype(str).isin(act_cusips))]
    both["consolidated"] = both["ExchangeName"].astype(str).str.contains("Consolidated")
    both["key"] = both["CUSIP"].fillna(both["DTSubjectName"].astype(str).str.replace(r"\s+Ord Shs.*$", "", regex=True))
    both["RetireDate"] = pd.to_datetime(both["RetireDate"], errors="coerce")
    both = both.sort_values(["key", "status", "consolidated", "RetireDate"], ascending=[True, True, False, False])
    out = both.drop_duplicates("key", keep="first").copy()
    out["gics_industry"] = out["gics8"].map(lambda c: GICS35.get(c, ("?", "?"))[0])
    out["gics_sub_industry"] = out["gics8"].map(lambda c: GICS35.get(c, ("?", "?"))[1])
    cols = ["RIC", "DTSubjectName", "status", "gics8", "gics_industry", "gics_sub_industry", "ExchangeName",
            "RetireDate", "MktCapCompanyUsd", "TickerSymbol", "CUSIP", "ISIN", "OldQuoteTickers"]
    return out[[c for c in cols if c in out.columns]].reset_index(drop=True)


def mcap_panel(rics: list[str], name: str, start: str = "2001-12-31", end: str | None = None, frq: str = "CQ",
               per_call: int = 45, budget_left=None) -> pd.DataFrame:
    """Point-in-time company market cap (USD) at period ends via TR.CompanyMarketCap, chunked under 5,000 points.

    Cached per chunk (``{name}_part{i}``) so a budget stop resumes at the next chunk.
    """
    end = end or pd.Timestamp.today().strftime("%Y-%m-%d")
    parts = []
    for i in range(0, len(rics), per_call):
        part = f"{name}_part{i // per_call:03d}"
        if (c := cached(part)) is not None:
            parts.append(c)
            continue
        if budget_left is not None and budget_left() < 4:
            log(f"{name}:stopped", 0, 0, None, reason="budget", next_chunk=i // per_call)
            break
        chunk = rics[i:i + per_call]
        b = lseg.used()
        df = lseg.get_data(chunk, ["TR.CompanyMarketCap.date", "TR.CompanyMarketCap"],
                           parameters={"SDate": start, "EDate": end, "Frq": frq, "Curn": "USD"})
        df.columns = ["ric", "date", "mcap_usd"][: len(df.columns)]
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["mcap_usd"] = pd.to_numeric(df["mcap_usd"], errors="coerce")
        df = df.dropna(subset=["date"])
        save(part, df)
        log(part, lseg.used() - b, len(df), chunk, field="TR.CompanyMarketCap", frq=frq, start=start, end=end)
        parts.append(df)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["ric", "date", "mcap_usd"])


def daily_tr(rics: list[str], name: str, starts: dict[str, str], ends: dict[str, str], budget_left=None,
             per_ric_cost: int = 6) -> pd.DataFrame:
    """Daily total return, close, volume, market cap per RIC (one cached file per RIC under ``{name}/``)."""
    out = []
    (RAW / name).mkdir(parents=True, exist_ok=True)
    for r in rics:
        fn = RAW / name / f"{re.sub(r'[^A-Za-z0-9]+', '_', r)}.parquet"
        if fn.exists():
            out.append(pd.read_parquet(fn))
            continue
        if budget_left is not None and budget_left() < per_ric_cost + 2:
            log(f"{name}:stopped", 0, 0, None, reason="budget", next_ric=r)
            break
        b = lseg.used()
        try:
            data, cov = lseg.get_history([r], DAILY_TR_FIELDS, starts[r], ends[r])
        except Exception as exc:  # noqa: BLE001
            log(f"{name}:{r}", lseg.used() - b, 0, [r], error=f"{type(exc).__name__}: {str(exc)[:160]}")
            continue
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = [c[-1] for c in data.columns]
        data = data.rename(columns={"Daily Total Return": "tr_1d_pct", "Price Close": "close", "Volume": "volume",
                                    "Company Market Cap": "mcap_usd"})
        data = data.apply(pd.to_numeric, errors="coerce").dropna(how="all")
        data.index = pd.DatetimeIndex(data.index).normalize()
        data.index.name = "date"
        data = data.reset_index().assign(ric=r)
        data.attrs = {}
        data.to_parquet(fn)
        log(f"{name}:{r}", lseg.used() - b, len(data), [r], fields=DAILY_TR_FIELDS, start=starts[r], end=ends[r])
        out.append(data)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
