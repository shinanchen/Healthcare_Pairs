"""Independent analytic checks for the fixed-capital evaluation module."""

import numpy as np
import pandas as pd
import pytest

from src.evaluation import (
    funding_sensitivity,
    newey_west_mean_t,
    risk_scale_from_unit,
    stationary_bootstrap_paired,
    summarize_daily,
)


def ledger(gross):
    r = np.asarray(gross, dtype=float)
    return pd.DataFrame(
        {"gross": r, "cost": 0.001, "borrow": 0.0001, "net": r - 0.0011,
         "turnover": 0.4, "gross_long": 0.8, "gross_short": 0.7},
        index=pd.bdate_range("2020-01-01", periods=len(r)),
    )


def test_arithmetic_statistics_cost_reconciliation_and_turnover():
    d = ledger([0.01, -0.02, 0.03, -0.01])
    s = summarize_daily(d)
    assert s["gross_ret_pa"] == pytest.approx(d.gross.mean() * 252)
    assert s["net_ret_pa"] == pytest.approx(s["gross_ret_pa"] - s["cost_plus_borrow_pa"])
    assert s["net_vol_pa"] == pytest.approx(d.net.std(ddof=1) * np.sqrt(252))
    assert s["net_sharpe"] == pytest.approx(d.net.mean() / d.net.std(ddof=1) * np.sqrt(252))
    assert s["turnover_oneway_pa"] == pytest.approx(0.4 / 2 * 252)
    assert s["avg_gross_exposure"] == pytest.approx(1.5)
    assert s["avg_net_exposure"] == pytest.approx(0.1)


def test_drawdown_includes_initial_capital_and_does_not_compound():
    d = ledger([-0.10, 0.05, -0.02])
    d[["cost", "borrow"]] = 0.0
    d["net"] = d.gross
    s = summarize_daily(d)
    assert s["net_cum_pnl"] == pytest.approx(-0.07)
    assert s["net_max_drawdown"] == pytest.approx(-0.10)
    d = ledger([0.1, -0.1])
    d[["cost", "borrow"]] = 0.0
    d["net"] = d.gross
    assert summarize_daily(d)["net_cum_pnl"] == pytest.approx(0.0)
    assert np.prod(1 + d.net) - 1 == pytest.approx(-0.01)


def test_summary_inclusive_period_and_aliases():
    d = ledger([0.01, 0.02, -0.01, 0.03]).rename(columns={"cost": "tc", "gross": "gross_pnl", "net": "net_pnl"})
    s = summarize_daily(d, d.index[1], d.index[2])
    assert s["n_days"] == 2
    assert s["gross_cum_pnl"] == pytest.approx(0.01)
    with pytest.raises(KeyError):
        summarize_daily(d.drop(columns="borrow"))


def test_newey_west_zero_lags_matches_analytic_population_variance_se():
    x = np.array([0.01, 0.02, -0.01, 0.04])
    r = newey_west_mean_t(x, lags=0)
    expected_se = np.sqrt(np.mean((x - x.mean()) ** 2) / len(x))
    assert r["se_mean_daily"] == pytest.approx(expected_se)
    assert r["t"] == pytest.approx(x.mean() / expected_se)
    assert newey_west_mean_t(np.arange(200.0))["lags"] == int(np.floor(4 * (200 / 100) ** (2 / 9)))
    assert np.isnan(newey_west_mean_t(np.ones(20))["t"])


def test_newey_west_bartlett_autocovariances():
    x = np.array([0.01, 0.02, 0.03, -0.01, -0.02, -0.03])
    u = x - x.mean()
    expected = u @ u / 6 + 2 * ((2 / 3) * (u[1:] @ u[:-1] / 6) + (1 / 3) * (u[2:] @ u[:-2] / 6))
    assert newey_west_mean_t(x, lags=2)["long_run_variance"] == pytest.approx(expected)


def test_paired_bootstrap_identical_books_have_exact_zero_differences():
    x = np.sin(np.arange(70)) / 100
    r = stationary_bootstrap_paired(x, x, n_boot=128, batch_size=16)
    for key in ["mean_diff_pa", "mean_diff_ci95_low", "mean_diff_ci95_high", "sharpe_diff", "sharpe_diff_ci95_low", "sharpe_diff_ci95_high"]:
        assert r[key] == pytest.approx(0.0, abs=1e-13)


def test_paired_bootstrap_known_offset_and_batch_independence():
    x = np.sin(np.arange(70)) / 100
    a = stationary_bootstrap_paired(x, x + 0.0001, n_boot=128, batch_size=8)
    b = stationary_bootstrap_paired(x, x + 0.0001, n_boot=128, batch_size=32)
    for key in ["mean_diff_pa", "mean_diff_ci95_low", "mean_diff_ci95_high"]:
        assert a[key] == pytest.approx(0.0001 * 252, abs=1e-12)
    for key in ["mean_diff_ci95_low", "mean_diff_ci95_high", "sharpe_diff_ci95_low", "sharpe_diff_ci95_high"]:
        assert a[key] == b[key]
    expected_sharpe = 0.0001 / np.std(x, ddof=1) * np.sqrt(252)
    assert a["sharpe_diff"] == pytest.approx(expected_sharpe)


def test_paired_bootstrap_refuses_unmatched_dates_and_missing_values():
    a = pd.Series([0.01, 0.02, 0.03], index=pd.date_range("2020-01-01", periods=3))
    with pytest.raises(ValueError, match="equal ordered"):
        stationary_bootstrap_paired(a, a.shift(1, freq="D"), n_boot=10)
    with pytest.raises(ValueError, match="finite"):
        stationary_bootstrap_paired(a, [0.01, np.nan, 0.03], n_boot=10)


def test_risk_scaling_requires_63_past_days_and_caps_exposure():
    r = pd.Series(np.tile([0.01, -0.01], 40), index=pd.bdate_range("2020-01-01", periods=80))
    s = risk_scale_from_unit(r)
    assert (s.iloc[:63] == 0).all()
    expected = 0.035 / (r.iloc[:63].std(ddof=1) * np.sqrt(252))
    assert s.iloc[63] == pytest.approx(expected)
    r2 = r.copy()
    r2.iloc[63] = 100.0
    assert risk_scale_from_unit(r2).iloc[63] == s.iloc[63]
    assert risk_scale_from_unit(r2).iloc[64] < s.iloc[64]
    assert risk_scale_from_unit(r / 1000).max() == 1.0
    assert (risk_scale_from_unit(r * 0) == 0).all()


def test_funding_uses_previous_close_and_calendar_weekend_days():
    idx = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    d = pd.DataFrame({"net": [0.01, 0.02, 0.03], "gross_long": [1.0, 2.0, 0.5], "gross_short": [1.0, 0.5, 0.0]}, index=idx)
    rates = pd.Series([0.0365, 0.0730, 0.90], index=idx)
    out = funding_sensitivity(d, rates)
    assert out.calendar_days.tolist() == [0.0, 3.0, 1.0]
    assert out.funding_cost.iloc[0] == 0.0
    assert out.funding_cost.iloc[1] == pytest.approx((0.0365 + 0.01) * 3 / 365)
    assert out.rebate_income.iloc[1] == pytest.approx((0.0365 - 0.005) * 3 / 365)
    assert out.funding_cost.iloc[2] == pytest.approx(2 * (0.073 + 0.01) / 365)
    assert out.rebate_income.iloc[2] == pytest.approx(0.5 * (0.073 - 0.005) / 365)
    np.testing.assert_allclose(out.funded_net, d.net + out.rebate_income - out.funding_cost)


def test_funding_forward_fills_only_past_rates_and_rejects_missing_history():
    idx = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    d = pd.DataFrame({"net": 0.0, "long_exposure": 1.0, "short_exposure": -1.0}, index=idx)
    rates = pd.Series([0.04], index=pd.to_datetime(["2026-01-01"]))
    assert funding_sensitivity(d, rates).repo_rate_lagged.iloc[2] == 0.04
    with pytest.raises(ValueError, match="previously known"):
        funding_sensitivity(d, pd.Series([0.04], index=pd.to_datetime(["2026-01-06"])))
