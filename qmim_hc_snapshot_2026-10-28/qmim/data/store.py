"""Durable parquet store: atomic writes, incremental merges, overwrite guards, provenance and rolling backups.

Adapted from ``~/Downloads/pamp-tech-explore/_monitor_hub/store.py`` (CSV version used by the monitor hub):
- Every write goes to a temp file in the same folder, is fsynced and moved into place with ``os.replace``.
- Date-indexed wide frames merge into what is on disk (new non-null values win; old dates and columns stay).
- Long frames (e.g. constituent lists) merge on ``keys`` (date + keys deduplicated, newest wins).
- A result that is empty, all-NaN or (for snapshots) much smaller than the file on disk never replaces it.
- Before a file is replaced, the previous version is copied to ``_backups/<name>/``; the newest KEEP_BACKUPS stay.
- Each dataset has a ``<name>.prov.json`` sidecar with one entry per series: source, id (RIC / series ID),
  fields, pulled_at, rows, first/last date, request cost. Credentials never go into provenance.
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from qmim import DATA

KEEP_BACKUPS = 5
MIN_SHARE = 0.5


class StoreRefused(RuntimeError):
    """A write was refused because it would replace good data with empty or partial data."""


def _tmp(path: Path) -> Path:
    return path.with_name(f".{path.name}.tmp-{os.getpid()}")


def atomic_write(path: Path, write) -> None:
    """``write(tmp_path)`` creates the temp file; it replaces ``path`` only if it completes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = _tmp(path)
    try:
        write(tmp)
        with open(tmp, "rb") as fh:
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_json(path: Path, obj) -> None:
    atomic_write(path, lambda p: p.write_text(json.dumps(obj, indent=1, default=str)))


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _values(df: pd.DataFrame) -> int:
    num = df.select_dtypes("number")
    return int((num if not num.columns.empty else df).notna().sum().sum())


def refuse(new: pd.DataFrame, old: pd.DataFrame, snapshot: bool) -> str | None:
    """Why ``new`` must not replace a non-empty ``old``, or None if it may."""
    if new.empty or new.dropna(how="all").empty:
        return "empty result"
    num = new.select_dtypes("number")
    if not num.columns.empty and not num.notna().any().any():
        return "all-NaN result"
    if old.empty or not snapshot:
        return None
    if len(new) < MIN_SHARE * len(old):
        return f"partial result: {len(new)} rows vs {len(old)} on disk"
    if _values(new) < MIN_SHARE * _values(old):
        return f"partial result: {_values(new)} values vs {_values(old)} on disk"
    return None


def merge(old: pd.DataFrame, new: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Union of dates and columns; on overlap the new non-null value wins. ``keys`` dedups long-format rows."""
    if old.empty:
        return new.sort_index()
    if keys:
        idx = new.index.name or old.index.name or "date"
        both = pd.concat([old.rename_axis(idx).reset_index(), new.rename_axis(idx).reset_index()], ignore_index=True)
        return both.drop_duplicates([idx, *keys], keep="last").sort_values([idx, *keys]).set_index(idx)
    new = new[~new.index.duplicated(keep="last")]
    old = old[~old.index.duplicated(keep="last")]
    out = new.combine_first(old)
    out.index.name = new.index.name or old.index.name
    return out[list(new.columns) + [c for c in old.columns if c not in new.columns]].sort_index()


class Store:
    """One folder per source under ``root`` (default ``data/``); one parquet + provenance sidecar per dataset."""

    def __init__(self, root: Path | str = DATA):
        self.root = Path(root)

    def path(self, source: str, name: str) -> Path:
        return self.root / source / f"{name}.parquet"

    def load(self, source: str, name: str) -> pd.DataFrame:
        p = self.path(source, name)
        return pd.read_parquet(p) if p.exists() else pd.DataFrame()

    def provenance(self, source: str, name: str) -> dict:
        return read_json(self.path(source, name).with_suffix(".prov.json"))

    def last_date(self, source: str, name: str) -> pd.Timestamp | None:
        df = self.load(source, name)
        return df.index.max() if len(df) and isinstance(df.index, pd.DatetimeIndex) else None

    def _backup(self, path: Path) -> None:
        if not path.exists():
            return
        bdir = path.parent / "_backups" / path.stem
        bdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        shutil.copy2(path, bdir / f"{path.stem}.{stamp}.parquet")
        for old in sorted(bdir.glob(f"{path.stem}.*.parquet"))[:-KEEP_BACKUPS]:
            old.unlink()

    def save(self, source: str, name: str, new: pd.DataFrame, *, provenance: dict[str, dict],
             kind: str = "series", keys: list[str] | None = None, strict: bool = False) -> dict:
        """Guarded write. kind: ``series`` (merge by date / keys) or ``snapshot`` (replace, partial-guarded).

        ``provenance`` maps each series (column, or key value for long frames) to its metadata, e.g.
        ``{"JNJ.N": {"source": "LSEG", "id": "JNJ.N", "fields": ["TR.TotalReturn"], "cost": 2}}``.
        Returns a status dict; with ``strict=True`` a refused write raises ``StoreRefused``.
        """
        path = self.path(source, name)
        old = self.load(source, name)
        reason = refuse(new, old, snapshot=(kind == "snapshot"))
        info = {"dataset": f"{source}/{name}", "fetched_rows": int(len(new))}
        if reason:
            info.update(status="kept", reason=reason, rows=int(len(old)))
            if strict:
                raise StoreRefused(f"{source}/{name}: {reason}")
            return info
        out = merge(old, new, keys) if kind == "series" else new.sort_index()
        self._backup(path)
        atomic_write(path, lambda p: out.to_parquet(p))
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        prov = self.provenance(source, name)
        series = dict(prov.get("series") or {})
        for sid, meta in provenance.items():
            entry = {**series.get(sid, {}), **meta, "pulled_at": meta.get("pulled_at", now)}
            col = out[sid] if sid in out.columns else None
            if col is not None and isinstance(out.index, pd.DatetimeIndex):
                valid = col.dropna()
                if len(valid):
                    entry.update(first=str(valid.index.min().date()), last=str(valid.index.max().date()),
                                 rows=int(len(valid)))
            series[sid] = entry
        write_json(path.with_suffix(".prov.json"), {"dataset": f"{source}/{name}", "updated": now,
                                                     "rows": int(len(out)), "series": series})
        info.update(status="written", rows=int(len(out)), cols=int(out.shape[1]))
        return info
