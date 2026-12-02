"""Builder with the ORIGINAL residuals must reproduce spread_outputs/ (pairs, flags, mu, sigma, spreads)."""
import time
from pathlib import Path
import numpy as np, pandas as pd
from spreads_lib import build_batch
ROOT = Path(__file__).resolve().parents[2]; P = ROOT / "qmim_hc_snapshot_2026-10-28/derived/processed"
res = pd.read_parquet(P / "residual_ff5_daily.parquet"); uni = pd.read_parquet(P / "universe_monthly.parquet")
ff = pd.read_parquet(ROOT / "qmim_hc_snapshot_2026-10-28/raw/public/french/us_ff5.parquet")
sessions = res.index.intersection(ff.index)
old = pd.read_csv(ROOT / "spread_outputs/pair_definitions.csv", dtype={"formation_id": str})
for fid in ["20011231", "20081231", "20140630"]:
    t0 = time.time()
    defs, daily = build_batch(pd.Timestamp(fid), sessions, res, uni)
    o = old[old.formation_id == fid].set_index("pair_id"); n = defs.set_index("pair_id")
    same = set(o.index) == set(n.index)
    j = o.join(n, rsuffix="_n", how="inner")
    flag = (j.formation_usable_for_screening == j.formation_usable_for_screening_n).mean()
    mu = np.nanmax(np.abs(j.formation_mu - j.formation_mu_n)); sg = np.nanmax(np.abs(j.formation_sigma - j.formation_sigma_n))
    sp = pd.read_parquet(ROOT / "spread_outputs/spreads.parquet", filters=[("formation_id", "==", fid)])
    piv = sp.pivot(index="date", columns="pair_id", values="spread")
    mine = pd.DataFrame(daily["S"], index=daily["dates"], columns=daily["pair_id"])[piv.columns]
    dmax = np.nanmax(np.abs(piv.to_numpy() - mine.reindex(piv.index).to_numpy()))
    nan_eq = (piv.isna().to_numpy() == mine.reindex(piv.index).isna().to_numpy()).mean()
    print(fid, "pairs identical:", same, len(o), "| usable flag match:", round(flag, 4), "| max|dmu|", mu, "max|dsigma|", sg,
          "| max|dspread|", dmax, "NaN-pattern match", round(nan_eq, 5), f"| {time.time()-t0:.0f}s")
