"""Step 2: candidate spreads + formation tests + selection for all batches Dec 2001 - Jun 2026 (holiday-fixed residuals).
Writes ../../spread_outputs_v2/{pair_definitions.csv, spreads.parquet}."""
import time
from pathlib import Path
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
from spreads_lib import batch_dates, build_batch
import sys; sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pairs_rules import split_label
ROOT = Path(__file__).resolve().parents[2]; P = ROOT / "qmim_hc_snapshot_2026-10-28/derived/processed"
import os
OUT = ROOT / os.environ.get("SPREAD_DIR", "spread_outputs_v2"); OUT.mkdir(exist_ok=True)
IND = os.environ.get("INDUSTRIES"); IND = IND.split("|") if IND else None
res = pd.read_parquet(os.environ.get("RESID_IN", "residual_ff5_daily_fixed.parquet")); uni = pd.read_parquet(P / "universe_monthly.parquet")
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
sessions = res.index.intersection(ff.index)
writer, defs_all, t0 = None, [], time.time()
for d in batch_dates(sessions):
    defs, daily = build_batch(d, sessions, res, uni, industries=IND)
    defs.insert(1, "split", split_label(d))
    defs_all.append(defs)
    T, N = daily["S"].shape
    phase = np.where(np.arange(T) < daily["nform"], "formation", "follow_through")
    tab = pa.table({"date": np.repeat(daily["dates"].values, N), "formation_id": np.full(T * N, d.strftime("%Y%m%d")),
                    "pair_id": np.tile(daily["pair_id"], T), "phase": np.repeat(phase, N),
                    "u_A": daily["uA"].ravel(), "u_B": daily["uB"].ravel(), "spread": daily["S"].ravel(),
                    "spread_valid": np.isfinite(daily["S"]).ravel()})
    if writer is None:
        writer = pq.ParquetWriter(OUT / "spreads.parquet", tab.schema, compression="zstd")
    writer.write_table(tab)
    print(d.date(), split_label(d), "cand", len(defs), "usable", int(defs.formation_usable_for_screening.sum()),
          "passed", int(defs.passed.sum()), "selected", int(defs.selected_rank.notna().sum()), f"{time.time()-t0:.0f}s", flush=True)
writer.close()
pd.concat(defs_all).to_csv(OUT / "pair_definitions.csv", index=False)
print("rows written; size MB", round((OUT / "spreads.parquet").stat().st_size / 1e6))
