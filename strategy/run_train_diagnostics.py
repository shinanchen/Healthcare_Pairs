"""Apply pairs_rules to every batch of spread_outputs (US, 2002-2014 = training only). Diagnostics, not performance."""
import sys, warnings
from pathlib import Path
import pandas as pd
from pairs_rules import Rules, run_batch, split_label
warnings.filterwarnings("ignore")
SP = Path(__file__).resolve().parents[1] / "spread_outputs"
defs = pd.read_csv(SP / "pair_definitions.csv", dtype={"formation_id": str})
rules = Rules()
rows, allsig, allsel = [], [], []
for fid, d in defs.groupby("formation_id"):
    assert split_label(pd.Timestamp(d["formation_date"].iloc[0])) == "train"
    daily = pd.read_parquet(SP / "spreads.parquet", filters=[("formation_id", "==", fid)])
    st, sig = run_batch(daily, d.drop(columns=["formation_mu", "formation_sigma"]), rules)
    sel = st[st["pair_id"].isin(sig["pair_id"].unique())] if len(sig) else st.iloc[:0]
    rows.append({"formation_id": fid, "candidates": len(st), "usable": int(st["f_data"].sum()),
                 "pass_adf": int((st.f_data & st.f_adf).sum()), "pass_adf_hl": int((st.f_data & st.f_adf & st.f_halflife).sum()),
                 "passed": int(st["passed"].sum()), "selected": sig["pair_id"].nunique() if len(sig) else 0,
                 "entries": int((sig["reason"] == "entry").sum()) if len(sig) else 0})
    if len(sig): sig.insert(0, "formation_id", fid); allsig.append(sig)
    st.insert(0, "split", "train"); allsel.append(st[st["passed"]])
summ = pd.DataFrame(rows)
print(summ.to_string(index=False))
sig = pd.concat(allsig)
print("\nexit / event reasons:", sig.loc[sig.reason != "", "reason"].value_counts().to_dict())
print("share of pair-days in a position:", round((sig.position != 0).mean(), 3))
sel = pd.concat(allsel)
print("half-life of passed pairs (days):", sel.half_life.describe()[["25%", "50%", "75%"]].round(1).to_dict())
summ.to_csv("train_diagnostics_by_batch.csv", index=False)
