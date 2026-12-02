"""Pair selection and trading signals for the FF5-residual health care pairs overlay.

Spec: strategy/PAIRS_SIGNAL_SPEC.md. Every rule here uses only information dated on or before the decision date:

* Formation (pair selection) uses only formation-window observations, which end at the formation date d.
* Signals are computed at the close of day t from data <= t; the trade executes at the close of t+1
  (``EXEC_LAG = 1``), so the position decided at t first earns returns on day t+2.
* Train / test split: a batch is ``train`` if its trading window ends on or before 2018-12-31, else ``test``.
  Thresholds may be tuned on train batches only; test batches are run once with frozen rules.

Spread convention (same as spread_outputs/README.md): S_t = cum u_A - cum u_B from a shared origin at the start of
the formation window, h = 1, continued without reset into the trading window. Long the spread = long A, short B.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller

TRAIN_END = pd.Timestamp("2018-12-31")  # last trading day that may be used for any design choice
TEST_START = pd.Timestamp("2019-01-01")
EXEC_LAG = 1                             # signal at close t -> trade at close t+1


@dataclass(frozen=True)
class Rules:
    # windows
    formation_days: int = 252            # trailing sessions ending at the formation date (about 12 months)
    min_formation_obs: int = 240         # complete common observations required
    trading_months: int = 6              # trading window = next 6 calendar months; batches every June / December
    # mean-reversion tests (formation data only)
    adf_max_pvalue: float = 0.05         # ADF on spread levels, constant, AIC lag choice up to adf_maxlag
    adf_maxlag: int = 10
    hl_min: float = 5.0                  # half-life bounds, trading days
    hl_max: float = 63.0                 # half a trading window: reversion expected before the window closes
    # signal thresholds (z from the formation OU fit, frozen for the window)
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 4.0
    # forced exits
    max_hold_hl_mult: float = 2.0        # time stop = max(min_max_hold, ceil(2 x half-life)) trading days
    min_max_hold: int = 10
    jump_sigma: float = 6.0              # |u_leg,t| >= 6 x formation residual sd -> exit and block the pair
    # selection
    n_pairs: int = 20
    max_pairs_per_stock: int = 2
    max_pairs_per_industry: int = 8
    # economic filter: expected gross gain per round trip vs cost
    one_way_cost_bp: float = 14.0        # 5 bp half-spread + 9 bp impact, large-cap mid grid (config.yaml costs)
    min_gain_to_cost: float = 2.0


# ----------------------------------------------------------------------------------------------- calendar / split
def formation_dates(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last session of each June and December in ``sessions`` (the decision dates)."""
    s = pd.Series(sessions, index=sessions)
    last = s.groupby([sessions.year, sessions.month]).max()
    return pd.DatetimeIndex([d for d in last if d.month in (6, 12)])


def trading_window_end(formation_date: pd.Timestamp, months: int = 6) -> pd.Timestamp:
    return (pd.Timestamp(formation_date) + pd.offsets.MonthEnd(0) + pd.offsets.MonthEnd(months)).normalize()


def split_label(formation_date: pd.Timestamp, months: int = 6) -> str:
    """'train' if the whole trading window ends by 2018-12-31, else 'test' (first test batch: formed 2018-12-31)."""
    return "train" if trading_window_end(formation_date, months) <= TRAIN_END else "test"


# ---------------------------------------------------------------------------------------- formation statistics
def fit_ou(spread: pd.Series) -> dict:
    """AR(1) on levels, S_t = c + phi S_{t-1} + e_t  ->  OU mean, equilibrium sd and half-life (trading days)."""
    s = spread.dropna().to_numpy(float)
    y, x = s[1:], s[:-1]
    X = np.column_stack([np.ones_like(x), x])
    (c, phi), *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - (c + phi * x)
    sd_e = e.std(ddof=2)
    if not (0.0 < phi < 1.0):
        return {"phi": phi, "ou_mu": np.nan, "ou_sigma": np.nan, "half_life": np.inf}
    return {"phi": phi, "ou_mu": c / (1 - phi), "ou_sigma": sd_e / np.sqrt(1 - phi ** 2),
            "half_life": -np.log(2) / np.log(phi)}


def formation_stats(form: pd.DataFrame, rules: Rules = Rules()) -> dict:
    """Statistics for one pair from formation rows only (columns: spread, u_A, u_B)."""
    s = form["spread"].dropna()
    out = {"n_obs": len(s)}
    if len(s) < rules.min_formation_obs or s.std() <= 0:
        return out | {"adf_stat": np.nan, "adf_p": np.nan, "phi": np.nan, "ou_mu": np.nan, "ou_sigma": np.nan,
                      "half_life": np.nan, "zero_cross": np.nan, "sd_uA": np.nan, "sd_uB": np.nan}
    stat, p, *_ = adfuller(s.to_numpy(float), maxlag=rules.adf_maxlag, regression="c", autolag="AIC")
    ou = fit_ou(s)
    dev = np.sign(s - ou["ou_mu"]) if np.isfinite(ou["ou_mu"]) else np.sign(s - s.mean())
    zc = int((dev.diff().abs() > 0).sum())
    return out | {"adf_stat": stat, "adf_p": p, **ou, "zero_cross": zc,
                  "sd_uA": form["u_A"].std(), "sd_uB": form["u_B"].std()}


def screen(stats: pd.DataFrame, rules: Rules = Rules()) -> pd.DataFrame:
    """Pass / fail flags; ``passed`` = all filters. Uses formation statistics only."""
    st = stats.copy()
    st["f_data"] = st["n_obs"] >= rules.min_formation_obs
    st["f_adf"] = st["adf_p"] <= rules.adf_max_pvalue
    st["f_halflife"] = st["half_life"].between(rules.hl_min, rules.hl_max)
    gain = (rules.entry_z - rules.exit_z) * st["ou_sigma"]
    cost = 4 * rules.one_way_cost_bp / 1e4  # open + close, two legs, per $1 per leg
    st["f_cost"] = gain >= rules.min_gain_to_cost * cost
    st["passed"] = st[["f_data", "f_adf", "f_halflife", "f_cost"]].all(axis=1)
    return st


def select(screened: pd.DataFrame, rules: Rules = Rules()) -> pd.DataFrame:
    """Greedy pick: most negative ADF stat first, with stock and industry caps. One formation batch at a time."""
    cand = screened[screened["passed"]].sort_values(["adf_stat", "half_life", "pair_id"])
    per_stock: dict[str, int] = {}
    per_ind: dict[str, int] = {}
    keep = []
    for idx, r in cand.iterrows():
        if len(keep) >= rules.n_pairs:
            break
        if per_stock.get(r.id_A, 0) >= rules.max_pairs_per_stock or per_stock.get(r.id_B, 0) >= rules.max_pairs_per_stock:
            continue
        if per_ind.get(r.industry, 0) >= rules.max_pairs_per_industry:
            continue
        keep.append(idx)
        for k in (r.id_A, r.id_B):
            per_stock[k] = per_stock.get(k, 0) + 1
        per_ind[r.industry] = per_ind.get(r.industry, 0) + 1
    out = screened.loc[keep].copy()
    out["rank"] = np.arange(1, len(out) + 1)
    return out


# --------------------------------------------------------------------------------------------------- signals
def generate_signals(trade: pd.DataFrame, params: dict, rules: Rules = Rules(),
                     eligible: pd.Series | None = None) -> pd.DataFrame:
    """Daily state machine for one selected pair over its trading window.

    ``trade``: trading-window rows sorted by date with columns spread, u_A, u_B, spread_valid.
    ``params``: formation output (ou_mu, ou_sigma, half_life, sd_uA, sd_uB) - fixed for the window.
    ``eligible``: optional bool Series by date, False once either leg fails the point-in-time screen.

    Returns per date: z, target (decided at close t: +1 long spread, -1 short spread, 0 flat), reason, and
    ``position`` = target lagged by EXEC_LAG (the book actually held after the close of t).
    The loop reads row t only, so the output at t cannot depend on rows after t.
    """
    t = trade.sort_values("date").reset_index(drop=True)
    mu, sig = params["ou_mu"], params["ou_sigma"]
    max_hold = int(max(rules.min_max_hold, np.ceil(rules.max_hold_hl_mult * params["half_life"])))
    elig = (eligible.reindex(t["date"]).fillna(False).to_numpy() if eligible is not None
            else np.ones(len(t), bool))
    z = ((t["spread"] - mu) / sig).to_numpy(float)
    jumpA = np.abs(t["u_A"].to_numpy(float)) >= rules.jump_sigma * params["sd_uA"]
    jumpB = np.abs(t["u_B"].to_numpy(float)) >= rules.jump_sigma * params["sd_uB"]
    valid = t["spread_valid"].to_numpy(bool)

    pos, held_days, blocked, need_reset = 0, 0, False, False
    target, reason = np.zeros(len(t), int), np.full(len(t), "", object)
    last = len(t) - 1
    for i in range(len(t)):
        why = ""
        if not blocked:
            if not valid[i] or not np.isfinite(z[i]):
                blocked, why = True, "missing_data"
            elif jumpA[i] or jumpB[i]:
                blocked, why = True, "jump"
            elif not elig[i]:
                blocked, why = True, "ineligible"
        if blocked:
            if pos != 0 and not why:
                why = "blocked"
            pos = 0
        elif pos != 0:
            held_days += 1
            if abs(z[i]) >= rules.stop_z:
                pos, blocked, why = 0, True, "stop_loss"
            elif (pos == -1 and z[i] <= rules.exit_z) or (pos == 1 and z[i] >= -rules.exit_z):
                pos, why = 0, "converged"
            elif held_days >= max_hold:
                pos, need_reset, why = 0, True, "time_stop"
        if not blocked and pos == 0:
            if need_reset and abs(z[i]) <= rules.exit_z:
                need_reset = False
            # no new entries on the last EXEC_LAG + 1 sessions: the trade could not be held a full day
            if not need_reset and not why and i < last - EXEC_LAG and rules.entry_z <= abs(z[i]) < rules.stop_z:
                pos, held_days, why = (-1 if z[i] > 0 else 1), 0, "entry"
        if i >= last - EXEC_LAG and pos != 0:
            pos, why = 0, "window_end"
        target[i], reason[i] = pos, why
    out = pd.DataFrame({"date": t["date"], "z": z, "target": target, "reason": reason})
    out["position"] = out["target"].shift(EXEC_LAG).fillna(0).astype(int)
    return out


# ------------------------------------------------------------------------------- driver for the spread package
def run_batch(daily: pd.DataFrame, defs: pd.DataFrame, rules: Rules = Rules()) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One formation batch from the spread-package layout. Returns (screened stats, signals of selected pairs)."""
    form = daily[daily["phase"] == "formation"]
    stats = []
    for pid, g in form.groupby("pair_id", sort=True):
        stats.append({"pair_id": pid, **formation_stats(g.sort_values("date"), rules)})
    st = defs.merge(pd.DataFrame(stats), on="pair_id", how="left")
    st = screen(st, rules)
    sel = select(st, rules)
    trade = daily[daily["phase"] == "follow_through"]
    sigs = []
    for _, r in sel.iterrows():
        g = trade[trade["pair_id"] == r.pair_id]
        if len(g):
            s = generate_signals(g, r.to_dict(), rules)
            s.insert(0, "pair_id", r.pair_id)
            sigs.append(s)
    sigs = pd.concat(sigs, ignore_index=True) if sigs else pd.DataFrame()
    return st, sigs


def rules_dict(rules: Rules = Rules()) -> dict:
    return asdict(rules)
