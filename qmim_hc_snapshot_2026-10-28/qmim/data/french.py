"""Kenneth R. French Data Library: daily factor files (public, free; cite the library, do not redistribute zips).

Files are percent returns; this module converts them to decimals. The raw zip is kept in ``data/french/raw/``
so a parse can be re-run without downloading again.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone

import pandas as pd
import requests

from qmim import DATA
from qmim.data.store import Store, atomic_write

BASE = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FILES = {
    "us_ff5": "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
    "us_mom": "F-F_Momentum_Factor_daily_CSV.zip",
    "na_ff5": "North_America_5_Factors_Daily_CSV.zip",
    "eu_ff5": "Europe_5_Factors_Daily_CSV.zip",
    "jp_ff5": "Japan_5_Factors_Daily_CSV.zip",
    "apxj_ff5": "Asia_Pacific_ex_Japan_5_Factors_Daily_CSV.zip",
    "dev_ff5": "Developed_5_Factors_Daily_CSV.zip",
    "na_mom": "North_America_Mom_Factor_Daily_CSV.zip",
    "eu_mom": "Europe_Mom_Factor_Daily_CSV.zip",
    "jp_mom": "Japan_Mom_Factor_Daily_CSV.zip",
    "apxj_mom": "Asia_Pacific_ex_Japan_MOM_Factor_Daily_CSV.zip",
    "dev_mom": "Developed_Mom_Factor_Daily_CSV.zip",
    "us_ind49": "49_Industry_Portfolios_daily_CSV.zip",
    "us_ff3": "F-F_Research_Data_Factors_daily_CSV.zip",
    "dev_ff3": "Developed_3_Factors_Daily_CSV.zip",
    "us_ind12": "12_Industry_Portfolios_daily_CSV.zip",
}
# Monthly files: the first table is monthly (YYYYMM); the annual table that follows is not read.
FILES_MONTHLY = {
    "us_ff3_m": "F-F_Research_Data_Factors_CSV.zip",
    "us_ff5_m": "F-F_Research_Data_5_Factors_2x3_CSV.zip",
    "us_mom_m": "F-F_Momentum_Factor_CSV.zip",
    "dev_ff3_m": "Developed_3_Factors_CSV.zip",
    "dev_ff5_m": "Developed_5_Factors_CSV.zip",
    "dev_mom_m": "Developed_Mom_Factor_CSV.zip",
    "na_ff5_m": "North_America_5_Factors_CSV.zip",
    "na_mom_m": "North_America_Mom_Factor_CSV.zip",
    "eu_ff5_m": "Europe_5_Factors_CSV.zip",
    "eu_mom_m": "Europe_Mom_Factor_CSV.zip",
    "jp_ff5_m": "Japan_5_Factors_CSV.zip",
    "jp_mom_m": "Japan_Mom_Factor_CSV.zip",
    "apxj_ff5_m": "Asia_Pacific_ex_Japan_5_Factors_CSV.zip",
    "apxj_mom_m": "Asia_Pacific_ex_Japan_MOM_Factor_CSV.zip",
    "us_ind12_m": "12_Industry_Portfolios_CSV.zip",
    "us_ind49_m": "49_Industry_Portfolios_CSV.zip",
}
ALL_FILES = {**FILES, **FILES_MONTHLY}


def parse(raw: bytes) -> pd.DataFrame:
    """First table in a French CSV zip -> DataFrame (DatetimeIndex, decimal returns).

    Daily tables (YYYYMMDD) are indexed by trading day; monthly tables (YYYYMM) by calendar month end.
    """
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    lines = text.splitlines()
    head = next(i for i, l in enumerate(lines) if l.count(",") >= 1 and l.split(",")[0].strip() == ""
                and any(c.isalpha() for c in l))
    rows, width = [], None
    for l in lines[head + 1:]:
        parts = [p.strip() for p in l.split(",")]
        if not parts[0].isdigit() or len(parts[0]) not in (6, 8) or (width and len(parts[0]) != width):
            break
        width = len(parts[0])
        rows.append(parts)
    cols = [c.strip() for c in lines[head].split(",")][1:]
    keys = [r[0] for r in rows]
    if width == 6:
        idx = pd.to_datetime(keys, format="%Y%m") + pd.offsets.MonthEnd(0)
    else:
        idx = pd.to_datetime(keys, format="%Y%m%d")
    df = pd.DataFrame([r[1:] for r in rows], index=idx, columns=cols).apply(pd.to_numeric, errors="coerce")
    df = df.mask(df <= -99.99) / 100.0
    df.index.name = "date"
    return df


def fetch(key: str, store: Store | None = None, timeout: int = 60) -> dict:
    store = store or Store()
    fname = ALL_FILES[key]
    resp = requests.get(BASE + fname, timeout=timeout)
    resp.raise_for_status()
    atomic_write(DATA / "french" / "raw" / fname, lambda p: p.write_bytes(resp.content))
    df = parse(resp.content)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    units = "decimal monthly return" if key in FILES_MONTHLY else "decimal daily return"
    prov = {c: {"source": "Kenneth R. French Data Library", "id": f"{fname}:{c}", "fields": [c],
                "url": BASE + fname, "units": units, "pulled_at": now} for c in df.columns}
    info = store.save("french", key, df, provenance=prov, kind="snapshot")
    info.update(first=str(df.index.min().date()), last=str(df.index.max().date()), columns=list(df.columns))
    return info
