"""Behavioral checks; small examples only, never the final research sample."""
from pathlib import Path
import runpy

import numpy as np
import pandas as pd
import pytest

from src.backtest import (BacktestConfig, Decision, PairTarget, generate_pair_signals,
                          pair_zscores, select_pairs, simulate_orders, weekly_decisions,
                          _leg_rates, _universe_snapshot)


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "reproduction" / "nov12_reference"


@pytest.fixture(scope="module")
def original():
    return runpy.run_path(str(REFERENCE / "worked_example_code.txt"), run_name="nov12_reference")


@pytest.fixture(scope="module")
def formation(original):
    residuals, returns, universe, spreads = original["load"]()
    date = pd.Timestamp("2009-12-31")
    end = residuals.index.get_loc(date)
    start = end - 252 + 1
    window = residuals.iloc[start:end + 1]
    eligible = universe[universe.elig_core].copy()
    eligible = eligible[eligible.id.isin(window.columns[window.notna().sum() >= 200])]
    expected_cand, expected_sel = original["select_pairs"](window, eligible, .0056)
    candidates, selected = select_pairs(window, eligible, BacktestConfig())
    return residuals, returns, window, eligible, candidates, selected, expected_cand, expected_sel


def test_selection_matches_original_2009_reference(formation):
    _, _, _, eligible, cand, sel, expected_cand, expected_sel = formation
    assert len(eligible) == 80
    assert len(cand) == 634
    assert int(cand.passes.sum()) == 64
    assert len(sel) == 20
    assert len(set(sel.a) | set(sel.b)) == 28
    assert list(zip(sel.a, sel.b)) == list(zip(expected_sel.a, expected_sel.b))
    for col in ["df_t", "half_life", "mu", "sd"]:
        np.testing.assert_allclose(cand[col], expected_cand[col], rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("rule", ["buffer", "threshold"])
def test_signals_match_nov12_reference_not_reference_ledger(original, formation, rule):
    residuals, returns, window, _, _, sel, _, _ = formation
    days = returns.index
    z = pair_zscores(sel, residuals, window.index[0], days)
    decide = weekly_decisions(days)
    seen = residuals.notna().astype(int).rolling(5, min_periods=1).max().loc[days]
    alive = pd.DataFrame({row.key: (seen[row.a] > 0) & (seen[row.b] > 0) for row in sel.itertuples()})
    hl = sel.set_index("key").half_life
    cfg = BacktestConfig(rule=rule)
    actual = generate_pair_signals(z, decide, alive, hl, cfg).positions
    if rule == "buffer":
        expected = original["buffer_ranking_rule"](z, decide.to_numpy(), alive, hl, 10, rank_only=True)
    else:
        expected = original["threshold_rule"](z, decide.to_numpy(), alive, hl)
    pd.testing.assert_frame_equal(actual, expected)


def test_execution_timing_and_drift_until_next_order():
    dates = pd.bdate_range("2024-01-02", periods=5)
    returns = pd.DataFrame({"A": [0, .5, .1, 0, 0], "B": 0.0}, index=dates)
    targets = {"AB": PairTarget("A", "B", 1)}
    out = simulate_orders(returns, [Decision(dates[0], targets), Decision(dates[3], targets)],
                          slots=1, cost_bp=14, borrow_bp_pa=0)
    # Day-two return happens before the first close execution; it must not be earned.
    assert out.daily.loc[dates[1], "gross"] == 0
    assert out.daily.loc[dates[2], "gross"] == pytest.approx(.1)
    assert out.positions.loc[dates[2], "A"] == pytest.approx(1.1)
    assert out.daily.loc[dates[2], "tcost"] == 0
    assert out.trades.loc[dates[4], "A"] == pytest.approx(-.1)
    assert out.daily.loc[dates[4], "tcost"] == pytest.approx(.1 * .0014)


def test_overlapping_stocks_net_before_orders_and_borrow():
    dates = pd.bdate_range("2024-01-02", periods=3)
    returns = pd.DataFrame(0.0, index=dates, columns=["A", "B", "C"])
    targets = {"AB": PairTarget("A", "B", 1), "BC": PairTarget("B", "C", 1)}
    out = simulate_orders(returns, [Decision(dates[0], targets)], slots=2,
                          cost_bp=10, borrow_bp_pa=36.5)
    assert out.positions.loc[dates[1], "B"] == 0
    assert out.daily.loc[dates[1], "turnover"] == pytest.approx(1.0)
    assert out.daily.loc[dates[1], "tcost"] == pytest.approx(.001)
    assert out.daily.loc[dates[2], "borrow"] == pytest.approx(.5 * .00365 / 365)


def test_unused_slot_budgets_are_not_redistributed():
    dates = pd.bdate_range("2024-01-02", periods=3)
    returns = pd.DataFrame(0.0, index=dates, columns=["A", "B"])
    out = simulate_orders(returns, [Decision(dates[0], {"AB": PairTarget("A", "B", 1)})],
                          slots=10, cost_bp=0, borrow_bp_pa=0)
    assert out.positions.loc[dates[1], "A"] == pytest.approx(.1)
    assert out.daily.loc[dates[1], "gross_exposure"] == pytest.approx(.2)
    unfunded = simulate_orders(returns, [Decision(dates[0], {"AB": PairTarget("A", "B", 1)}, scale=0)],
                               slots=10, cost_bp=10, borrow_bp_pa=30)
    assert unfunded.daily.open_pairs.sum() == 0
    assert unfunded.daily.tcost.sum() == 0


def test_borrow_accrues_three_calendar_days_over_weekend():
    dates = pd.to_datetime(["2024-01-04", "2024-01-05", "2024-01-08"])
    returns = pd.DataFrame(0.0, index=dates, columns=["A", "B"])
    out = simulate_orders(returns, [Decision(dates[0], {"AB": PairTarget("A", "B", 1)})],
                          slots=1, cost_bp=0, borrow_bp_pa=365)
    assert out.daily.loc[dates[1], "borrow"] == 0  # No position over the preceding interval.
    assert out.daily.loc[dates[2], "calendar_days"] == 3
    assert out.daily.loc[dates[2], "borrow"] == pytest.approx(.0365 * 3 / 365)


def test_endpoint_liquidation_is_charged_and_closes_all_positions():
    dates = pd.bdate_range("2024-01-02", periods=4)
    returns = pd.DataFrame({"A": [0, 0, .1, 0], "B": 0.0}, index=dates)
    out = simulate_orders(returns, [Decision(dates[0], {"AB": PairTarget("A", "B", 1)})],
                          slots=1, cost_bp=10, borrow_bp_pa=0, liquidation_dates=[dates[-1]])
    assert out.positions.iloc[-1].abs().sum() == 0
    assert out.daily.iloc[-1].tcost == pytest.approx(2.1 * .001)
    assert out.daily.iloc[-1].open_pairs == 0


def test_forced_exit_does_not_rebalance_unaffected_pairs():
    dates = pd.bdate_range("2024-01-02", periods=5)
    returns = pd.DataFrame(0.0, index=dates, columns=["A", "B", "C", "D"])
    returns.loc[dates[2], "C"] = .2
    targets = {"AB": PairTarget("A", "B", 1), "CD": PairTarget("C", "D", 1)}
    orders = [Decision(dates[0], targets), Decision(dates[2], {}, "forced_exit", ("AB",))]
    out = simulate_orders(returns, orders, slots=2, cost_bp=10, borrow_bp_pa=0)
    assert out.positions.loc[dates[3], "C"] == pytest.approx(.6)
    assert out.trades.loc[dates[3], "C"] == 0
    assert out.positions.loc[dates[3], "A"] == 0
    assert out.daily.loc[dates[3], "tcost"] == pytest.approx(.001)


def test_future_data_cannot_change_signals_or_executed_pnl_prefix():
    dates = pd.bdate_range("2024-01-02", periods=15)
    z = pd.DataFrame({"AB": np.linspace(3, -3, 15), "CD": np.linspace(-1, 1, 15)}, index=dates)
    alive = pd.DataFrame(True, index=dates, columns=z.columns)
    decide = weekly_decisions(dates)
    hl = pd.Series({"AB": 7.0, "CD": 8.0})
    cfg = BacktestConfig(buffer_slots=1, buffer_k=1)
    first = generate_pair_signals(z, decide, alive, hl, cfg).positions
    changed = z.copy()
    changed.iloc[9:] = 1000
    second = generate_pair_signals(changed, decide, alive, hl, cfg).positions
    pd.testing.assert_frame_equal(first.iloc[:9], second.iloc[:9])
    returns = pd.DataFrame(0.0, index=dates, columns=["A", "B"])
    orders = [Decision(dates[0], {"AB": PairTarget("A", "B", 1)})]
    ledger_a = simulate_orders(returns, orders, slots=1, cost_bp=10, borrow_bp_pa=30)
    returns.iloc[9:] = .1
    ledger_b = simulate_orders(returns, orders, slots=1, cost_bp=10, borrow_bp_pa=30)
    pd.testing.assert_frame_equal(ledger_a.daily.iloc[:9], ledger_b.daily.iloc[:9])


def test_five_missing_days_force_exit_even_off_rebalance_day():
    dates = pd.bdate_range("2024-01-02", periods=8)
    z = pd.DataFrame({"AB": 2.5}, index=dates)
    alive = pd.DataFrame({"AB": [True, True, True, True, True, False, False, False]}, index=dates)
    decide = pd.Series([True] + [False] * 7, index=dates)
    out = generate_pair_signals(z, decide, alive, pd.Series({"AB": 10.0}), BacktestConfig())
    assert out.positions.iloc[4, 0] == -1
    assert out.positions.iloc[5, 0] == 0
    assert out.forced_closures[dates[5]] == ("AB",)


def test_strict_asof_universe_and_sector_specific_stress():
    universe = pd.DataFrame({"date": pd.to_datetime(["2024-05-31", "2024-05-31", "2024-06-30"]),
                            "id": ["A", "B", "A"], "hc_group": ["biotech", "pharma", "biotech"],
                            "mcap_usd": [2e9, 20e9, 30e9], "elig_core": True})
    snap = _universe_snapshot(universe, pd.Timestamp("2024-06-28"))
    assert snap.date.max() == pd.Timestamp("2024-05-31")
    cfg = BacktestConfig(spread_multiplier=2, borrow_biotech_bp_pa=300, borrow_other_bp_pa=100)
    costs, borrow = _leg_rates(snap, ["A", "B"], pd.Timestamp("2024-06-28"), cfg, None)
    assert costs.to_dict() == {"A": 39.0, "B": 19.0}
    assert borrow.to_dict() == {"A": 300.0, "B": 100.0}


def test_missing_returns_are_exposed_and_not_backfilled_from_future():
    dates = pd.bdate_range("2024-01-02", periods=4)
    returns = pd.DataFrame({"A": [0, 0, np.nan, .1], "B": 0.0}, index=dates)
    out = simulate_orders(returns, [Decision(dates[0], {"AB": PairTarget("A", "B", 1)})],
                          slots=1, cost_bp=0, borrow_bp_pa=0)
    assert out.daily.loc[dates[2], "gross"] == 0
    assert out.daily.loc[dates[2], "stale_held_gross"] == 1
    assert out.daily.loc[dates[3], "gross"] == pytest.approx(.1)

