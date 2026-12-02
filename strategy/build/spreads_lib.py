"""Candidate-spread builder, same rules as spread_outputs/README.md (h = 1, shared formation origin, a missing leg
voids the path to batch end), plus the formation statistics and selection from pairs_rules."""
import sys, warnings
from itertools import combinations
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pairs_rules import Rules, fit_ou, select, screen
from statsmodels.tsa.stattools import adfuller
warnings.filterwarnings("ignore")


def batch_dates(sessions, first="2001-12-01", last="2026-06-30"):
    s = pd.Series(sessions, index=sessions)
    ends = s.groupby([sessions.year, sessions.month]).max()
    return pd.DatetimeIndex([d for d in ends if d.month in (6, 12) and pd.Timestamp(first) <= d <= pd.Timestamp(last)])


def build_batch(d, sessions, resid, universe, rules=Rules(), industries=None):
    """Return (defs DataFrame, daily dict arrays) for formation date d."""
    form = sessions[(sessions > d - pd.DateOffset(months=12)) & (sessions <= d)][-rules.formation_days:]
    fol_end = d + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(6)  # end of 6th month after d's month
    follow = sessions[(sessions > d) & (sessions <= fol_end)]
    asof = universe.loc[universe["date"] <= d, "date"].max()
    u = universe[(universe["date"] == asof) & universe["elig_core"]]
    u = u[u["gics_industry"].notna() & (u["gics_industry"] != "Unclassified") & u["id"].isin(resid.columns)]
    if industries is not None:
        u = u[u["gics_industry"].isin(industries)]
    win = form.append(follow)
    R = resid.reindex(index=win, columns=u["id"].tolist())
    X = R.to_numpy(float)
    nform = len(form)
    ids = list(R.columns)
    col = {k: i for i, k in enumerate(ids)}
    cum = np.nancumsum(np.nan_to_num(X), axis=0)
    fin = np.isfinite(X)
    # first missing session per stock (index), len(win) if none
    first_miss = np.where(fin.all(0), len(win), np.argmin(fin, axis=0))
    rows = []
    for ind, g in u.groupby("gics_industry"):
        for a, b in combinations(sorted(g["id"]), 2):
            rows.append((ind, a, b))
    if not rows:
        return pd.DataFrame(), None
    ind_, A, B = map(list, zip(*rows))
    ia, ib = np.array([col[a] for a in A]), np.array([col[b] for b in B])
    fm = np.minimum(first_miss[ia], first_miss[ib])
    S = cum[:, ia] - cum[:, ib]
    tidx = np.arange(len(win))[:, None]
    valid = tidx < fm[None, :]
    S = np.where(valid, S, np.nan)
    n_common = (fin[:nform, ia] & fin[:nform, ib]).sum(0)
    complete = fm >= nform
    defs = pd.DataFrame({"formation_id": d.strftime("%Y%m%d"), "formation_date": d.date(), "eligibility_asof": asof.date(),
                         "formation_start": form[0].date(), "formation_end": form[-1].date(),
                         "follow_start": follow[0].date() if len(follow) else None,
                         "follow_end": follow[-1].date() if len(follow) else None,
                         "pair_id": [f"{a}__{b}" for a, b in zip(A, B)], "id_A": A, "id_B": B, "industry": ind_,
                         "h": 1.0, "n_formation_sessions": nform, "n_common_formation": n_common,
                         "formation_path_complete": complete})
    Sf = S[:nform]
    sd = np.nanstd(Sf, axis=0, ddof=1)
    defs["formation_usable_for_screening"] = complete & (n_common >= rules.min_formation_obs) & (nform >= rules.min_formation_obs) & np.isfinite(sd) & (sd > 0)
    defs["formation_mu"] = np.where(complete, np.nanmean(Sf, axis=0), np.nan)
    defs["formation_sigma"] = np.where(complete, sd, np.nan)
    defs["sd_uA"] = np.nanstd(X[:nform, ia], axis=0, ddof=1)
    defs["sd_uB"] = np.nanstd(X[:nform, ib], axis=0, ddof=1)
    # formation tests
    st = {k: np.full(len(defs), np.nan) for k in ["phi", "ou_mu", "ou_sigma", "half_life", "adf_stat", "adf_p"]}
    for j in np.flatnonzero(defs["formation_usable_for_screening"].to_numpy()):
        ou = fit_ou(pd.Series(Sf[:, j]))
        for k in ("phi", "ou_mu", "ou_sigma", "half_life"):
            st[k][j] = ou[k]
        hl_ok = rules.hl_min <= ou["half_life"] <= rules.hl_max
        gain_ok = (rules.entry_z - rules.exit_z) * ou["ou_sigma"] >= rules.min_gain_to_cost * 4 * rules.one_way_cost_bp / 1e4
        if hl_ok and gain_ok:  # ADF only where it can change the outcome (saves time; result identical)
            s, p, *_ = adfuller(Sf[:, j], maxlag=rules.adf_maxlag, regression="c", autolag="AIC")
            st["adf_stat"][j], st["adf_p"][j] = s, p
    for k, v in st.items():
        defs[k] = v
    defs["n_obs"] = np.where(defs["formation_usable_for_screening"], defs["n_common_formation"], 0)
    sc = screen(defs, rules)
    sc["f_adf"] = sc["f_adf"].fillna(False)
    sc["passed"] = sc[["f_data", "f_adf", "f_halflife", "f_cost"]].fillna(False).all(axis=1)
    sel = select(sc, rules)
    sc["selected_rank"] = np.nan
    sc.loc[sel.index, "selected_rank"] = sel["rank"]
    daily = {"dates": win, "nform": nform, "S": S.astype(np.float32), "uA": X[:, ia].astype(np.float32),
             "uB": X[:, ib].astype(np.float32), "pair_id": sc["pair_id"].to_numpy()}
    return sc, daily
