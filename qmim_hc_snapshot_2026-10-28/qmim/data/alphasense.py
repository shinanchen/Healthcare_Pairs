"""Ingest AlphaSense verification CSVs (prompt: ~/Downloads/alphasense_qmim_hc_data_prompt.md, parts A1-A8;
continuation pack A9-A14: docs/healthcare-pairs-a9-a14-verification.md).

Drop the CSVs AlphaSense returns into ``data/incoming/alphasense/`` named ``A1*.csv`` ... ``A8*.csv`` (any suffix,
e.g. ``A2_constituents_2026-10-29.csv``). ``ingest()`` checks each against the column contract below, keeps rows
is cleaned cell by cell ('NOT FOUND' -> missing, citation markers -> ``cite_ids``, dates / numbers / tickers parsed
with the raw text kept in ``<col>_raw``), tagged ``prov_vendor='alphasense'`` with the cited document and date per
row, and written to ``data/processed/alphasense/<table>.parquet`` with ``cited`` / ``verified`` flags. Helpers then join the verified facts to the vendor data:
- ``survivorship_check`` (A2): M&A / delisting events vs the security master (do we have prices up to the last trade?)
- ``event_blackout`` (A4): per-ticker event dates -> boolean mask for pair filters (no positions held through events)
- ``spot_check`` (A8): document-reported levels / closes vs our LSEG index levels and daily prices.
AlphaSense output is third-party research content: keep it local (data/ is git-ignored), cite it, do not redistribute.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from qmim import DATA

INCOMING = DATA / "incoming" / "alphasense"
PROC = DATA / "processed"
SCHEMA = {
    "A1": ["instrument", "ticker", "index_tracked", "region", "expense_ratio_pct", "aum_usd_bn", "adv_usd_mn",
           "tracking_diff_note", "source", "date", "confidence"],
    "A2": ["company", "ticker", "event_type", "announce_date", "effective_or_last_trade_date", "counterparty", "terms",
           "gics_sub_industry", "source", "date", "confidence"],
    "A3": ["leg_a", "leg_b", "sub_industry", "link_rationale", "structural_break", "break_date", "still_valid_pair",
           "source", "date", "confidence"],
    "A4": ["date", "ticker", "event_type", "description", "expected_or_actual", "price_reaction_pct_if_reported",
           "source", "confidence"],
    "A5": ["ticker", "adv_usd_mn", "free_float_pct", "short_interest_pct_float", "days_to_cover", "borrow_note",
           "cost_bps_estimate", "source", "date", "confidence"],
    "A6": ["factor", "hc_exposure_direction", "magnitude_note", "period", "change_since_2020", "source", "date",
           "confidence"],
    "A7": ["authors_or_source", "year", "universe", "period", "method", "gross_return_or_sharpe", "net_of_costs",
           "decay_finding", "relevance_to_hc", "source", "confidence"],
    "A8": ["date", "item", "value", "currency", "price_or_tr", "source", "confidence"],
}
DATE_COLS = {"A2": ["announce_date", "effective_or_last_trade_date", "date"], "A3": ["break_date", "date"],
             "A4": ["date"], "A8": ["date"], "A1": ["date"], "A5": ["date"], "A6": ["date"]}
NUM_COLS = {"A1": ["expense_ratio_pct", "aum_usd_bn", "adv_usd_mn"], "A8": ["value"],
            "A5": ["adv_usd_mn", "free_float_pct", "short_interest_pct_float", "days_to_cover", "cost_bps_estimate"],
            "A4": ["price_reaction_pct_if_reported"]}


def _norm(c: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_")


def write_templates() -> None:
    """Empty CSVs with the expected headers, one per part, in data/incoming/alphasense/templates/."""
    t = INCOMING / "templates"
    t.mkdir(parents=True, exist_ok=True)
    for part, cols in SCHEMA.items():
        (t / f"{part}_template.csv").write_text(",".join(cols) + "\n")


CITE = re.compile(r"\[\[cite:([^\]]+)\]\]")
ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
NUM = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")
TABLE_KEYS = {  # pack file stem -> (part, key columns that must be present)
    "A1_benchmark_instruments": ("A1", SCHEMA["A1"]), "A1_index_methodology": ("A1", ["field", "value"]),
    "A2_corporate_actions": ("A2", SCHEMA["A2"]), "A2_historical_constituents": ("A2", ["rank", "company", "weight_pct"]),
    "A3_pair_candidates": ("A3", ["leg_a", "leg_b", "structural_break", "break_date", "still_valid_pair"]),
    "A3_additional_peer_evidence": ("A3", ["sub_industry", "evidence"]),
    "A4_event_calendar": ("A4", SCHEMA["A4"]), "A5_liquidity_borrow_costs": ("A5", SCHEMA["A5"]),
    "A6_factors_positioning": ("A6", SCHEMA["A6"]), "A7_prior_research": ("A7", SCHEMA["A7"]),
    "A8_document_crosschecks": ("A8", SCHEMA["A8"]), "A8_historical_performance_context": ("A8", SCHEMA["A8"]),
    "A8_supplemental_quote_observations": ("A8", SCHEMA["A8"]),
    "A9_A14_coverage": ("A9_A14", ["section", "status", "delivered", "remaining_gap"]),
    "A9_index_review_changes": ("A9", ["announcement_date", "effective_date", "action_add_delete", "company"]),
    "A9_unresolved_review_conflict": ("A9", ["announcement_date", "effective_date", "action_add_delete", "company"]),
    "A10_benchmark_factsheets": ("A10", ["factsheet_date", "metric", "item", "value", "source"]),
    "A10_supplemental_benchmark_reproductions": ("A10", ["factsheet_date", "metric", "item", "value", "source"]),
    "A11_xdwh_terms": ("A11", ["item", "value", "as_of", "source"]),
    "A12_futures": ("A12", ["contract", "exchange", "item", "value", "as_of", "source"]),
    "A13_primary_event_calendar": ("A13", ["date", "ticker", "event_type", "confirmed_or_estimated", "source_document"]),
    "A13_primary_events_loe": ("A13", ["date", "ticker", "event_type", "confirmed_or_estimated", "source_document"]),
    "A13_patent_exclusivity_register": ("A13", ["date", "ticker", "event_type", "confirmed_or_estimated",
                                                "source_document"]),
    "A14_positioning_borrow": ("A14", ["date", "source_desk", "metric", "value_or_quote", "source"]),
    "A14_secondary_positioning_reports": ("A14", ["date", "source_desk", "metric", "value_or_quote", "source"]),
}
# Never used as verified facts: provider quotes with unknown adjustment basis, parent-index / fund-report
# reproductions, positioning relayed by news, and the quarantined A9 review record (contradicted by a filing).
UNVERIFIED = {"A8_supplemental_quote_observations", "A10_supplemental_benchmark_reproductions",
              "A14_secondary_positioning_reports", "A9_unresolved_review_conflict"}
QUARANTINED = {"A9_unresolved_review_conflict"}
TICKER_COLS = ["ticker", "leg_a", "leg_b"]
DATE_COLS |= {"A9": ["announcement_date", "effective_date"], "A10": ["factsheet_date"], "A11": ["as_of"],
              "A12": ["as_of"], "A13": ["date", "source_date"], "A14": ["date"]}
NUM_COLS |= {"A10": ["value"]}


def _not_found(v) -> bool:
    return isinstance(v, str) and v.strip().upper().startswith("NOT FOUND")


def clean_cell(v):
    """(text without citation markers, [citation ids]); 'NOT FOUND...' -> (NA, ids)."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return pd.NA, []
    ids = CITE.findall(str(v))
    t = CITE.sub("", str(v)).strip().rstrip(".").strip()
    return (pd.NA if not t or _not_found(t) else t), ids


TEXT_DATE = re.compile(r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{4})\b")


def first_date(v):
    """First ISO date (or '9 Feb 2026'-style date) in a cell; year-only / month-only text stays NaT."""
    if not isinstance(v, str):
        return pd.NaT
    m = ISO.search(v)
    if m:
        return pd.Timestamp(m.group(0))
    m = TEXT_DATE.search(v)
    return pd.Timestamp(f"{m.group(1)} {m.group(2)} {m.group(3)}") if m else pd.NaT


def first_number(v):
    m = NUM.search(str(v).replace("[", " ")) if isinstance(v, str) else None
    return float(m.group(0).replace(",", "")) if m else float("nan")


def clean_ticker(v):
    """Leading symbol of a ticker cell ('XDWH.L (USD London line...)' -> 'XDWH.L'); keeps 'NOVO B.DK'."""
    if not isinstance(v, str):
        return pd.NA
    t = re.split(r"\s*[(;,]|\s+-\s|\s+(?:legacy|reported|user|new|historical|ALT)\b", v.strip())[0].strip()
    t = re.sub(r"^ALT:\s*", "", t)
    return t if t and len(t) <= 14 and re.fullmatch(r"[A-Z0-9][A-Za-z0-9 .\-/]*", t) and not re.search(r"[a-z]{2}", t) \
        else pd.NA


def load_table(path: Path) -> tuple[pd.DataFrame, dict]:
    """One AlphaSense pack CSV -> cleaned frame + validation info. Raw text is kept in ``<col>_raw``."""
    stem = path.stem
    part, keys = TABLE_KEYS.get(stem, (stem[:2], []))
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw.columns = [_norm(c) for c in raw.columns]
    raw = raw.rename(columns={"still_valid_pair_y_n_unclear": "still_valid_pair",
                              "additional_names_with_cited_competitive_link": "names"})
    out = pd.DataFrame(index=raw.index)
    cites = [[] for _ in range(len(raw))]
    n_nf = 0
    for c in raw.columns:
        vals = raw[c].map(clean_cell)
        out[c] = vals.map(lambda x: x[0]).astype("string")
        n_nf += int(raw[c].map(_not_found).sum())
        for i, (_, ids) in enumerate(vals):
            cites[i] += ids
    for c in DATE_COLS.get(part, []) + [x for x in ("break_date", "announce_date") if x in out]:
        if c in out:
            out[c + "_raw"] = out[c]
            out[c] = out[c].map(first_date)
    num_cols = NUM_COLS.get(part, []) + [x for x in ("weight_pct", "rank") if x in out]
    if stem.startswith("A8"):
        num_cols = ["value"]
    for c in [c for c in num_cols if c in out]:
        out[c + "_raw"] = out[c]
        out[c] = pd.to_numeric(out[c].map(first_number), errors="coerce")
    for c in [c for c in TICKER_COLS if c in out]:
        out[c + "_raw"] = out[c]
        out[c] = out[c].map(clean_ticker).astype("string")
    out["cite_ids"] = [";".join(dict.fromkeys(x)) for x in cites]
    src = "source" if "source" in out else "source_document" if "source_document" in out else None
    out["cited_document"] = out[src] if src else pd.NA
    out["cited_date"] = (out["source_date"] if "source_date" in out else
                         out["date"] if "date" in out and part not in ("A4", "A13") else
                         out[src].map(lambda v: first_date(v) if isinstance(v, str) else pd.NaT) if src else pd.NaT)
    out["cited"] = out["cited_document"].notna() if src else out["cite_ids"].ne("")
    out["verified"] = stem not in UNVERIFIED
    out["quarantined"] = stem in QUARANTINED
    out["prov_vendor"], out["pack_table"], out["pack_file"] = "alphasense", stem, path.name
    missing = [k for k in keys if k not in out.columns]
    info = {"table": stem, "part": part, "rows": int(len(out)), "rows_cited": int(out["cited"].sum()),
            "not_found_cells": n_nf, "status": "OK" if not missing else "COLUMNS_MISSING", "missing_columns": missing,
            "verified": stem not in UNVERIFIED}
    for c in [c for c in ("date", "announce_date", "effective_or_last_trade_date", "break_date") if c + "_raw" in out]:
        info[f"{c}_unparsed"] = int((out[c + "_raw"].notna() & out[c].isna()).sum())
    return out, info


def load(part: str) -> tuple[pd.DataFrame, dict]:
    """All rows of the main table of ``part`` that carry a citation (backward compatible)."""
    files = sorted(INCOMING.glob(f"{part}*.csv"))
    main = [f for f in files if TABLE_KEYS.get(f.stem, ("", SCHEMA[part]))[1] == SCHEMA[part]] or files
    if not main:
        return pd.DataFrame(columns=SCHEMA[part]), {"part": part, "status": "MISSING"}
    df, info = load_table(main[0])
    return df[df["cited"]].reset_index(drop=True), info


def ingest(master: pd.DataFrame | None = None) -> list[dict]:
    """Every pack CSV -> data/processed/alphasense/<table>.parquet (all rows, ``cited`` / ``verified`` flags)."""
    out_dir = PROC / "alphasense"
    out_dir.mkdir(parents=True, exist_ok=True)
    known = set()
    if master is not None:
        known = {str(x).upper() for x in pd.concat([master["yahoo"], master["id"].str.split(".").str[0]]).dropna()}
    status = []
    for f in sorted(INCOMING.glob("A[0-9]*.csv")):
        df, info = load_table(f)
        for c in [c for c in TICKER_COLS if c in df]:
            t = df[c].dropna()
            info[f"{c}_in_us_master"] = int(t.str.upper().isin(known).sum()) if known else None
            info[f"{c}_not_in_us_master"] = sorted(set(t[~t.str.upper().isin(known)])) if known else None
        df.to_parquet(out_dir / f"{f.stem}.parquet")
        status.append(info)
    if not status:
        status = [{"part": p, "status": "MISSING"} for p in SCHEMA]
    return status


def _txt(v) -> str:
    return "" if v is None or (not isinstance(v, str) and pd.isna(v)) else str(v)


def survivorship_check(a2: pd.DataFrame, master: pd.DataFrame, ret: pd.DataFrame,
                       intl_symbols: list[str] | None = None) -> pd.DataFrame:
    """A2 events vs our data: matched security id (retire date closest to the event), last return, gap in days."""
    m = master.copy()
    m["tick"] = m["yahoo"].fillna("").str.upper()
    m["root"] = m["id"].str.upper().str.split("^").str[0].str.split(".").str[0]
    m["name_key"] = m["name"].astype(str).str.upper().str.replace(r"[^A-Z ]", "", regex=True).str.split().str[0]
    m["retire"] = pd.to_datetime(m["retire_date"], errors="coerce")
    last = ret.apply(lambda s: s.last_valid_index())
    intl_symbols = intl_symbols or []
    rows = []
    for _, e in a2.iterrows():
        t = _txt(e.get("ticker")).upper().split(".")[0].strip()
        key = re.sub(r"[^A-Z]", "", _txt(e.get("company")).upper().split(" ")[0])
        lt = e.get("effective_or_last_trade_date")
        hit = m[(m["tick"] == t) | (m["root"] == t)] if t else m.iloc[0:0]
        if hit.empty and key:
            hit = m[m["name_key"] == key]
        if len(hit) > 1 and pd.notna(lt):
            gap = (hit["retire"].fillna(pd.Timestamp("2100-01-01")) - lt).abs()
            hit = hit.loc[[gap.idxmin()]]
        sid = hit["id"].iloc[0] if len(hit) else None
        lr = last.get(sid) if sid is not None else None
        lr = lr if lr is not None and pd.notna(lr) else None
        alt = next((x for x in intl_symbols if t and x.upper().split(".")[0] in (t, t.replace("ROG", "ROP"))), None)
        active = sid is not None and str(hit["status"].iloc[0]) == "active"
        status = ("OK: listed, prices current" if active and lr is not None else
                  "OK: prices to last trade" if lr is not None and pd.notna(lt) and abs((lt - lr).days) <= 5 else
                  "CHECK: price history ends early" if lr is not None else
                  "NO PRICES (LSEG backfill pending)" if sid is not None else
                  f"NOT IN US HC MASTER (non-US: {alt})" if alt else "NOT IN US HC MASTER (non-US or outside GICS 35)")
        rows.append({**e.to_dict(), "matched_id": sid, "our_last_return": lr,
                     "days_short": (lt - lr).days if lr is not None and pd.notna(lt) else None, "status": status})
    return pd.DataFrame(rows)


def date_status(a4: pd.DataFrame) -> pd.Series:
    """'confirmed' (company-announced / already happened) or 'estimated' (expected, guided, PDUFA-type target).

    Confirmed and estimated dates must stay separate: estimated dates move, and a backtest that treats them as
    known in advance looks ahead. Anything not clearly actual / confirmed counts as estimated.
    """
    s = a4["expected_or_actual"].astype("string").str.strip().str.lower().fillna("")
    conf = s.str.contains(r"^actual|confirm|announced|occurred", regex=True) & ~s.str.contains("expect|estimat|target")
    return pd.Series(["confirmed" if c else "estimated" for c in conf], index=a4.index, dtype="string")


def a13_status(df: pd.DataFrame) -> pd.Series:
    """A13 ``confirmed_or_estimated`` -> confirmed / estimated / undated.

    'confirmed target' (a scheduled PDUFA-type target) and 'company-estimated' count as estimated; month- or
    year-only dates (no exact day parsed) are undated, keeping the precision the source gave.
    """
    s = df["confirmed_or_estimated"].astype("string").str.strip().str.lower().fillna("")
    conf = s.str.startswith("confirmed") & ~s.str.contains("target|month only")
    out = pd.Series(["confirmed" if c else "estimated" for c in conf], index=df.index, dtype="string")
    return out.where(df["date"].notna() & ~s.str.contains("not found"), "undated")


def event_calendar(a4: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """A4 split into {'confirmed', 'estimated', 'undated'} (``date_status`` column; undated = no exact day)."""
    ev = a4.assign(date_status=lambda x: date_status(x).where(x["date"].notna(), "undated"))
    return {k: ev[ev["date_status"] == k].reset_index(drop=True) for k in ("confirmed", "estimated", "undated")}


def event_blackout(a4: pd.DataFrame, index: pd.DatetimeIndex, before: int = 1, after: int = 1,
                   status: str = "confirmed") -> pd.DataFrame:
    """Wide boolean mask (date x ticker): True within [-before, +after] trading days of a dated A4 event.

    ``status`` selects 'confirmed' or 'estimated' events (never mixed): build one mask per status and decide
    separately how each enters the pair filter.
    """
    ev = event_calendar(a4)[status]
    mask = pd.DataFrame(False, index=index, columns=sorted(ev["ticker"].dropna().unique()))
    for _, e in ev.iterrows():
        pos = index.searchsorted(e["date"])
        lo, hi = max(0, pos - before), min(len(index) - 1, pos + after)
        mask.iloc[lo:hi + 1, mask.columns.get_loc(e["ticker"])] = True
    return mask


def spot_check(a8: pd.DataFrame, index_levels: pd.DataFrame, prices: pd.DataFrame,
               index_map: dict[str, str] | None = None) -> pd.DataFrame:
    """Compare A8 document values with our series on the same date (or the last trading day before it)."""
    index_map = index_map or {"MSCI World Health Care Net": ".dMIWO0HC00NUS",
                              "MSCI World Health Care Price": ".dMIWO0HC00PUS"}
    rows = []
    for _, r in a8.dropna(subset=["date", "value"]).iterrows():
        item = str(r["item"])
        col = next((v for k, v in index_map.items() if k.lower() in item.lower()), None)
        src = index_levels if col else prices
        col = col or item.split()[0].upper()
        ours = None
        if col in src.columns:
            s = src[col].dropna()
            s = s[s.index <= r["date"]]
            ours = float(s.iloc[-1]) if len(s) else None
        rows.append({**r.to_dict(), "our_series": col, "our_value": ours,
                     "rel_diff_pct": round(100 * (ours / r["value"] - 1), 3) if ours else None})
    return pd.DataFrame(rows)
