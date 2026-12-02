"""Project-venv smoke test: FF regressions, RollingOLS agreement, cointegration guard and a toy bt backtest."""

import numpy as np
import pandas as pd
import pytest

from qmim.models import coint, ff


@pytest.fixture
def data():
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2015-01-01", periods=800)
    cols = ff.MODELS["FF5+MOM"]
    f = pd.DataFrame(rng.normal(0, 0.01, (len(idx), len(cols))), index=idx, columns=cols).assign(RF=0.0001)
    y = f["RF"] + f[cols].to_numpy() @ np.array([0.9, 0.2, -0.1, 0.3, 0.2, 0.0]) + rng.normal(0, 0.006, len(idx))
    return f, pd.Series(y, index=idx)


def test_ff_regressions_all_models(data):
    f, y = data
    tab = pd.DataFrame([ff.regress(y, m, factors=f) for m in ff.MODELS])
    assert list(tab["model"]) == list(ff.MODELS) and tab["r2"].between(0, 1).all()


def test_rolling_betas_match_statsmodels_rollingols(data):
    from statsmodels.regression.rolling import RollingOLS
    import statsmodels.api as sm
    f, y = data
    cols = ff.MODELS["FF5"]
    ours = ff.rolling_betas(y, "FF5", window=252, min_periods=252, factors=f)
    ref = RollingOLS(y - f["RF"], sm.add_constant(f[cols]), window=252).fit().params
    assert np.allclose(ours[cols].dropna(), ref[cols].dropna(), atol=1e-10)


def test_engle_granger_refuses_returns_and_accepts_levels():
    rng = np.random.default_rng(2)
    idx = pd.bdate_range("2015-01-01", periods=1000)
    common = rng.normal(0, 0.01, len(idx)).cumsum()
    a = pd.Series(common + rng.normal(0, 0.005, len(idx)), index=idx)
    b = pd.Series(common + rng.normal(0, 0.005, len(idx)), index=idx)
    with pytest.raises(ValueError):
        coint.engle_granger(a.diff(), b.diff())
    assert coint.engle_granger(a, b)["cointegrated"]


def test_toy_bt_backtest_and_total_active_risk():
    bt = pytest.importorskip("bt")
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2020-01-01", periods=300)
    px = pd.DataFrame(100 * np.exp(rng.normal(0, 0.01, (len(idx), 2)).cumsum(axis=0)), index=idx, columns=["AAA", "BBB"])
    s = bt.Strategy("ew", [bt.algos.RunMonthly(), bt.algos.SelectAll(), bt.algos.WeighEqually(), bt.algos.Rebalance()])
    res = bt.run(bt.Backtest(s, px))
    assert np.isfinite(res.stats.loc["total_return", "ew"])
    r = px.pct_change().dropna()
    out = ff.total_active_risk(r["AAA"] * 0.1, r["BBB"], r["AAA"], "D")
    assert out["te_total_pct"] > 0 and out["te_mismatch_pct"] > 0
