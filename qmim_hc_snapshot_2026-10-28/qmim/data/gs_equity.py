"""Single-stock closes from GS Marquee TREOD (LSEG DataScope closes served by GS), queried by LSEG RIC.

Marquee's asset search returns no single stocks for this login, but TREOD accepts ``ric`` / ``bbid`` / ``cusip`` in
the query and maps them to GS asset ids (probe: data/_probes/gs_stocks2_2026-10-28.json). Tickers are reused across
companies (``AGN`` was Allergan Inc. until 2015, then Actavis / Allergan plc), so a delisted name is resolved to the
GS ``assetId`` trading at its RIC root in the 40 days before its LSEG retire date, and its history is then pulled
by that persistent asset id, not by ticker. Active names are resolved on a recent window the same way.

Fields kept: closePrice, adjustedClosePrice, bidPrice, askPrice, adjustedBidPrice, adjustedAskPrice, openPrice,
highPrice, lowPrice, volume, adjustedVolume (TREOD has no dividends: adjusted prices give price returns, not total
returns). Every request batch is cached as parquet under ``raw_licensed/marquee/treod_stocks/`` (resumable) and
logged to ``raw_licensed/marquee/pull_log.jsonl``.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pandas as pd

from qmim import DATA

RAW = DATA / "raw_licensed" / "marquee"
PARTS = RAW / "treod_stocks"
LOG = RAW / "pull_log.jsonl"
KEEP = ["date", "assetId", "ric", "cusip", "closePrice", "adjustedClosePrice", "bidPrice", "askPrice", "adjustedBidPrice",
        "adjustedAskPrice", "openPrice", "highPrice", "lowPrice", "volume", "adjustedVolume"]


def _log(step: str, n_req: int, rows: int, **extra) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    rec = {"step": step, "vendor": "GS Marquee", "dataset": "TREOD", "requests": n_req, "rows": rows,
           "pulled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **extra}
    with open(LOG, "a") as fh:
        fh.write(json.dumps(rec, default=str) + "\n")


def _gs():
    from qmim.data import alt
    return alt.marquee()


def _query(gs, where: dict, start: str, end: str) -> pd.DataFrame:
    body = gs.request("POST", "/data/TREOD/query", json={"where": where, "startDate": start, "endDate": end})
    df = pd.DataFrame(body.get("data") or [])
    if df.empty:
        return pd.DataFrame(columns=KEEP)
    df["date"] = pd.to_datetime(df["date"])
    return df[[c for c in KEEP if c in df.columns]]


def ric_candidates(ric: str) -> list[str]:
    """LSEG RIC (live or retired, e.g. ``CELG.O^K19`` / ``AGN^E20``) -> RIC roots TREOD may know it by."""
    root = ric.split("^")[0]
    return [root] if "." in root else [root, f"{root}.N"]


def resolve(rics: dict[str, tuple[str, str]], tag: str, batch: int = 40, cusips: dict[str, str] | None = None
            ) -> pd.DataFrame:
    """{our RIC: (window start, window end)} -> one row per RIC: GS assetId, rows and last date in the window.

    Several assets can answer a RIC root (venues, reused tickers); the one with the most rows in the window and
    the latest date wins. With ``cusips`` ({our RIC: LSEG CUSIP}) the lookup key is the CUSIP instead of the RIC
    root. Cached as ``treod_resolve_{tag}.parquet``.
    """
    out_f = RAW / f"treod_resolve_{tag}.parquet"
    if out_f.exists():
        return pd.read_parquet(out_f)
    gs = _gs()
    key = "cusip" if cusips else "ric"
    groups: dict[tuple[str, str], list[str]] = {}
    for r, (a, b) in rics.items():
        groups.setdefault((a, b), []).append(r)
    rows, n_req = [], 0
    for (a, b), rs in groups.items():
        cand = {cusips[r]: r for r in rs if cusips.get(r)} if cusips else {c: r for r in rs for c in ric_candidates(r)}
        keys = list(cand)
        for i in range(0, len(keys), batch):
            df = _query(gs, {key: keys[i:i + batch]}, a, b)
            n_req += 1
            if df.empty:
                continue
            g = df.groupby([key, "assetId"]).agg(n=("date", "size"), last=("date", "max"), first=("date", "min"),
                                                 close_last=("closePrice", "last")).reset_index()
            g["our_ric"] = g[key].map(cand)
            rows.append(g)
    res = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["our_ric", "ric", "assetId", "n", "last"])
    res = res.sort_values(["our_ric", "n", "last"], ascending=[True, False, False])
    res["n_assets_answering"] = res.groupby("our_ric")["assetId"].transform("size")
    best = res.drop_duplicates("our_ric", keep="first").reset_index(drop=True)
    best.to_parquet(out_f)
    _log(f"resolve_{tag}", n_req, len(best), n_input=len(rics))
    return best


def history(asset_ids: list[str], start: str, end: str, tag: str, batch: int = 25) -> pd.DataFrame:
    """Daily TREOD rows for GS asset ids, one cached part per (batch, calendar year)."""
    PARTS.mkdir(parents=True, exist_ok=True)
    ids = sorted(set(asset_ids))
    years = range(pd.Timestamp(start).year, pd.Timestamp(end).year + 1)
    gs, n_req, parts = None, 0, []
    for bi in range(0, len(ids), batch):
        chunk = ids[bi:bi + batch]
        for y in years:
            f = PARTS / f"{tag}_b{bi // batch:03d}_{y}.parquet"
            if f.exists():
                parts.append(pd.read_parquet(f))
                continue
            gs = gs or _gs()
            a, b = max(pd.Timestamp(f"{y}-01-01"), pd.Timestamp(start)), min(pd.Timestamp(f"{y}-12-31"), pd.Timestamp(end))
            df = _query(gs, {"assetId": chunk}, f"{a:%Y-%m-%d}", f"{b:%Y-%m-%d}")
            n_req += 1
            df.to_parquet(f)
            parts.append(df)
    if n_req:
        _log(f"history_{tag}", n_req, int(sum(len(p) for p in parts)), n_assets=len(ids), start=start, end=end)
    parts = [p for p in parts if len(p)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=KEEP)


def safe_name(ric: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", ric)
