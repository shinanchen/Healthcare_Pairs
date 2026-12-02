"""Provenance manifest for everything under ``data/``: one entry per parquet (rows, columns, date range, size,
licence class, source / pull time from the sidecar or the LSEG pull log). Writes data/MANIFEST.json and .md."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd
import pyarrow.parquet as pq

from qmim import DATA

LICENCE = {"raw_licensed": "LICENSED - do not redistribute", "processed": "derived from licensed + public; local only",
           "french": "public (Ken French; cite, do not redistribute zips)", "raw_public": "public (Yahoo terms: no redistribution)"}


def _dates(path) -> tuple[str | None, str | None]:
    try:
        f = pq.ParquetFile(path)
        names = f.schema_arrow.names
        col = "date" if "date" in names else ("Date" if "Date" in names else None)
        if col is None:
            return None, None
        s = pd.to_datetime(f.read(columns=[col]).column(0).to_pandas(), errors="coerce")
        return (str(s.min().date()), str(s.max().date())) if s.notna().any() else (None, None)
    except Exception:  # noqa: BLE001
        return None, None


def _sidecar(path) -> dict:
    for p in (path.with_suffix(".prov.json"),):
        if p.exists():
            try:
                d = json.loads(p.read_text())
                keep = {k: d[k] for k in ("dataset", "updated", "written_at", "source", "sources", "vendor") if k in d}
                if "series" in d and isinstance(d["series"], dict):
                    first = next(iter(d["series"].values()), {})
                    if isinstance(first, dict):
                        keep.update({k: first.get(k) for k in ("source", "vendor", "url", "pulled_at") if first.get(k)})
                return keep
            except ValueError:
                return {}
    return {}


def write(extra: dict | None = None) -> str:
    entries = []
    for p in sorted(DATA.rglob("*.parquet")):
        rel = p.relative_to(DATA)
        if "_backups" in rel.parts:
            continue
        try:
            md = pq.ParquetFile(p).metadata
            rows, cols = md.num_rows, md.num_columns
        except Exception:  # noqa: BLE001
            rows = cols = None
        first, last = _dates(p)
        entries.append({"path": str(rel), "licence": LICENCE.get(rel.parts[0], "public"), "rows": rows, "cols": cols,
                        "first": first, "last": last, "bytes": p.stat().st_size, **_sidecar(p)})
    pull_log = DATA / "raw_licensed" / "lseg" / "pull_log.jsonl"
    lseg_steps = [json.loads(line) for line in pull_log.read_text().splitlines()] if pull_log.exists() else []
    out = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "n_files": len(entries),
           "lseg_units_logged": int(sum(s.get("cost") or 0 for s in lseg_steps)), "lseg_steps": len(lseg_steps),
           "files": entries, **(extra or {})}
    (DATA / "MANIFEST.json").write_text(json.dumps(out, indent=1, default=str))
    groups: dict[str, list] = {}
    for e in entries:
        top = "/".join(e["path"].split("/")[:2]) if e["path"].count("/") >= 2 else e["path"].split("/")[0]
        groups.setdefault(top, []).append(e)
    lines = [f"# Data manifest (generated {out['generated']})", "",
             f"{len(entries)} parquet files. LSEG units logged in pull_log.jsonl: {out['lseg_units_logged']}.", "",
             "| folder | files | rows | first | last | MB | licence |", "|---|---|---|---|---|---|---|"]
    for g, es in groups.items():
        fs = [e["first"] for e in es if e["first"]]
        ls = [e["last"] for e in es if e["last"]]
        lines.append(f"| {g} | {len(es)} | {sum(e['rows'] or 0 for e in es):,} | {min(fs) if fs else ''} | "
                     f"{max(ls) if ls else ''} | {sum(e['bytes'] for e in es) / 1e6:.1f} | {es[0]['licence']} |")
    lines += ["", "Per-file detail (path, rows, dates, source, pull time) is in MANIFEST.json."]
    (DATA / "MANIFEST.md").write_text("\n".join(lines) + "\n")
    return str(DATA / "MANIFEST.json")
