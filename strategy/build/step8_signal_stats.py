import json, numpy as np, pandas as pd, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "strategy"))
from pairs_rules import Rules
r = Rules()
d = pd.read_csv(ROOT / "spread_outputs_v2/pair_definitions.csv", dtype={"formation_id": str})
d["f_data"] = d.formation_usable_for_screening
d["f_adf"] = d.adf_p <= r.adf_max_pvalue
d["f_hl"] = d.half_life.between(r.hl_min, r.hl_max)
d["f_phi"] = (d.phi > 0) & (d.phi < 1)
out = {}
g = d.groupby(["split", "formation_id"]).agg(cand=("pair_id", "size"), usable=("f_data", "sum"),
      hl=("f_hl", "sum"), hl_adf=("passed", "sum"), sel=("selected_rank", "count")).reset_index()
# sequential funnel: usable -> half-life ok -> ADF ok (ADF only run where HL & cost ok) -> passed -> selected
out["funnel_avg_per_batch"] = g.groupby("split")[["cand", "usable", "hl", "hl_adf", "sel"]].mean().round(0).to_dict()
u = d[d.f_data]
out["share_usable_with_hl_5_63"] = u.groupby("split").f_hl.mean().round(3).to_dict()
out["share_usable_passing_all"] = u.groupby("split").passed.mean().round(3).to_dict()
out["share_hl_ok_passing_adf"] = u[u.f_hl].groupby("split").f_adf.mean().round(3).to_dict()
out["usable_median_half_life"] = u.groupby("split").half_life.median().round(1).to_dict()
s = d[d.selected_rank.notna()]
out["selected_half_life_q"] = s.half_life.quantile([.25, .5, .75]).round(1).to_dict()
out["selected_adf_p_median"] = float(s.adf_p.median())
out["selected_adf_stat_median"] = round(float(s.adf_stat.median()), 2)
out["selected_industry_share"] = s.industry.value_counts(normalize=True).round(3).to_dict()
out["n_selected_total"] = int(len(s)); out["n_batches"] = int(d.formation_id.nunique())
# weekly book: stints
bk = pd.read_csv(ROOT / "strategy/backtest_weekly_top5_book.csv", parse_dates=["decision_date"])
dec = sorted(bk.decision_date.unique()); pos = {t: i for i, t in enumerate(dec)}
bk["k"] = bk.decision_date.map(pos)
bk = bk.sort_values(["formation_id", "pair_id", "side", "k"])
bk["new"] = (bk.groupby(["formation_id", "pair_id", "side"]).k.diff() != 1)
bk["stint"] = bk.new.cumsum()
st = bk.groupby("stint").agg(start_z=("z", "first"), end_z=("z", "last"), weeks=("k", "size"), side=("side", "first"))
out["entry_abs_z_q"] = st.start_z.abs().quantile([.1, .25, .5, .75, .9]).round(2).to_dict()
out["share_entries_abs_z_ge_2"] = round(float((st.start_z.abs() >= 2).mean()), 3)
out["share_entries_abs_z_lt_1"] = round(float((st.start_z.abs() < 1).mean()), 3)
out["holding_weeks_q"] = st.weeks.quantile([.25, .5, .75]).to_dict(); out["holding_weeks_mean"] = round(float(st.weeks.mean()), 2)
out["n_stints"] = int(len(st))
out["avg_abs_z_last_week_in_book"] = round(float(st.end_z.abs().mean()), 2)
json.dump(out, open(ROOT / "strategy/signal_stats.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
