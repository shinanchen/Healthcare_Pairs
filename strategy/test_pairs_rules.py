"""Tests: train/test split, causality of formation and signals, and the signal state machine."""

import numpy as np
import pandas as pd
import pytest

from pairs_rules import (EXEC_LAG, Rules, fit_ou, formation_dates, formation_stats, generate_signals, screen,
                         split_label)


def ou_path(n, phi=0.9, sd=0.01, seed=0):
    rng = np.random.default_rng(seed)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + rng.normal(0, sd)
    return x


@pytest.fixture
def pair():
    days = pd.bdate_range("2017-01-02", periods=252 + 126)
    s = ou_path(len(days), seed=3)
    rng = np.random.default_rng(4)
    uA = rng.normal(0, 0.01, len(days))
    df = pd.DataFrame({"date": days, "spread": s, "u_A": uA, "u_B": uA - np.r_[0, np.diff(s)],
                       "spread_valid": True})
    form, trade = df.iloc[:252].copy(), df.iloc[252:].copy()
    params = formation_stats(form)
    return form, trade, params


def test_split_boundary():
    assert split_label(pd.Timestamp("2018-06-29")) == "train"   # trades Jul-Dec 2018
    assert split_label(pd.Timestamp("2018-12-31")) == "test"    # trades Jan-Jun 2019
    assert split_label(pd.Timestamp("2001-12-31")) == "train"


def test_trading_window_end_from_mid_month_june_date():
    from pairs_rules import trading_window_end
    assert trading_window_end(pd.Timestamp("2002-06-28")) == pd.Timestamp("2002-12-31")
    assert trading_window_end(pd.Timestamp("2018-12-31")) == pd.Timestamp("2019-06-30")


def test_formation_dates_are_june_december_month_ends():
    d = formation_dates(pd.bdate_range("2018-01-01", "2019-12-31"))
    assert list(d.strftime("%Y-%m-%d")) == ["2018-06-29", "2018-12-31", "2019-06-28", "2019-12-31"]


def test_ou_recovers_half_life():
    ou = fit_ou(pd.Series(ou_path(20000, phi=0.9, seed=1)))
    assert abs(ou["half_life"] - np.log(2) / -np.log(0.9)) < 1.0


def test_formation_stats_ignore_trading_window(pair):
    form, trade, params = pair
    full = pd.concat([form, trade])
    again = formation_stats(full[full["date"] <= form["date"].max()])
    assert again == params


def test_signals_causal(pair):
    """Perturbing rows after a cut must not change z / target / position on or before the cut."""
    form, trade, params = pair
    base = generate_signals(trade, params)
    cut = trade["date"].iloc[60]
    t2 = trade.copy()
    fut = t2["date"] > cut
    t2.loc[fut, "spread"] = t2.loc[fut, "spread"] * -5 + 0.3
    t2.loc[fut, "u_A"] = 0.5
    pert = generate_signals(t2, params)
    m = base["date"] <= cut
    pd.testing.assert_frame_equal(base[m], pert[m])


def test_execution_lag_and_window_end(pair):
    form, trade, params = pair
    s = generate_signals(trade, params)
    assert (s["position"].shift(-EXEC_LAG).fillna(0).astype(int) == s["target"]).all()
    assert s["target"].iloc[-1 - EXEC_LAG:].eq(0).all()


def test_entry_exit_rules(pair):
    form, trade, params = pair
    r = Rules()
    s = generate_signals(trade, params, r)
    ent = s[s["reason"] == "entry"]
    assert len(ent) > 0
    assert (ent["z"].abs() >= r.entry_z).all()
    assert ((ent["target"] == -1) == (ent["z"] > 0)).all()      # high spread -> short A / long B
    conv = s[s["reason"] == "converged"]
    assert (conv["z"].abs() <= max(r.exit_z, r.entry_z)).all()


def test_stop_loss_blocks_pair(pair):
    form, trade, params = pair
    t = trade.copy().reset_index(drop=True)
    z0 = params["ou_mu"] + 2.5 * params["ou_sigma"]
    t.loc[10, "spread"] = z0                                       # entry
    t.loc[11:, "spread"] = params["ou_mu"] + 4.5 * params["ou_sigma"]  # divergence
    t["u_A"], t["u_B"] = 0.0, 0.0
    s = generate_signals(t, params)
    assert s.loc[11, "reason"] == "stop_loss"
    assert s.loc[12:, "target"].eq(0).all()


def test_jump_forces_exit(pair):
    form, trade, params = pair
    t = trade.copy().reset_index(drop=True)
    t.loc[10, "spread"] = params["ou_mu"] + 2.5 * params["ou_sigma"]
    t.loc[11:30, "spread"] = params["ou_mu"] + 2.2 * params["ou_sigma"]
    t["u_A"], t["u_B"] = 0.0, 0.0
    t.loc[15, "u_A"] = 10 * params["sd_uA"]
    s = generate_signals(t, params)
    assert s.loc[15, "reason"] == "jump" and s.loc[15:, "target"].eq(0).all()


def test_screen_rejects_random_walk():
    rng = np.random.default_rng(9)
    days = pd.bdate_range("2010-01-01", periods=252)
    rw = np.cumsum(rng.normal(0, 0.01, 252))
    st = formation_stats(pd.DataFrame({"date": days, "spread": rw, "u_A": rng.normal(0, .01, 252),
                                       "u_B": rng.normal(0, .01, 252)}))
    assert not screen(pd.DataFrame([st])).loc[0, "passed"]
