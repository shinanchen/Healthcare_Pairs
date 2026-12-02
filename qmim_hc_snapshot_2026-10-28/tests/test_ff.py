import numpy as np
import pandas as pd
import pytest

from qmim.models import ff


@pytest.fixture
def synthetic():
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2010-01-01", periods=1500)
    cols = ff.MODELS["FF5+MOM"]
    f = pd.DataFrame(rng.normal(0, 0.01, (len(idx), len(cols))), index=idx, columns=cols)
    f["RF"] = 0.0001
    beta = np.array([1.1, 0.3, -0.2, 0.4, 0.1, -0.15])
    y = f["RF"] + 0.0002 + f[cols].to_numpy() @ beta + rng.normal(0, 0.005, len(idx))
    return f, pd.Series(y, index=idx, name="y"), beta


def test_regress_recovers_betas_and_alpha(synthetic):
    f, y, beta = synthetic
    out = ff.regress(y, "FF5+MOM", factors=f)
    got = np.array([out[f"b_{c}"] for c in ff.MODELS["FF5+MOM"]])
    assert np.allclose(got, beta, atol=0.05)
    assert out["alpha_ann_pct"] == pytest.approx(100 * 252 * 0.0002, abs=2.5)
    assert out["hac_lags"] == ff.nw_lags(len(y))


def test_rolling_matches_full_ols_on_last_window(synthetic):
    f, y, _ = synthetic
    rb = ff.rolling_betas(y, "FF5", window=300, factors=f)
    full = ff.regress(y.iloc[-300:], "FF5", factors=f)
    assert rb["Mkt-RF"].iloc[-1] == pytest.approx(full["b_Mkt-RF"], abs=1e-8)
    assert rb["r2"].iloc[-1] == pytest.approx(full["r2"], abs=1e-8)


def test_residuals_have_no_lookahead(synthetic):
    f, y, _ = synthetic
    rets = pd.DataFrame({"a": y, "b": y * 0.5 + 0.001})
    base = ff.residual_returns(rets, "FF5", window=200, min_periods=100, factors=f)
    cut = 1000
    pert = rets.copy()
    pert.iloc[cut:] = pert.iloc[cut:] * 3 + 0.05
    alt = ff.residual_returns(pert, "FF5", window=200, min_periods=100, factors=f)
    pd.testing.assert_frame_equal(base.iloc[:cut], alt.iloc[:cut])
    trunc = ff.residual_returns(rets.iloc[:cut], "FF5", window=200, min_periods=100, factors=f)
    pd.testing.assert_frame_equal(base.iloc[:cut], trunc)


def test_residuals_remove_factor_exposure(synthetic):
    f, y, _ = synthetic
    res = ff.residual_returns(y.to_frame(), "FF5+MOM", window=250, min_periods=200, factors=f)["y"].dropna()
    assert abs(res.corr(f.loc[res.index, "Mkt-RF"])) < 0.1


def test_risk_split_market_neutral_and_to_monthly(synthetic):
    f, y, _ = synthetic
    out = ff.risk_split(y - f["RF"], "FF5+MOM", factors=f)
    assert 0.7 < out["factor_share_of_var"] < 1.0
    m = ff.to_monthly(y)
    assert m.index.is_month_end.all()
    jan = y[(y.index.year == 2010) & (y.index.month == 1)]
    assert m.iloc[0] == pytest.approx((1 + jan).prod() - 1)


def test_shrink_pool_excludes_outlier_from_target(synthetic):
    """A non-pool name with a huge beta must not move the shrinkage target of pool names."""
    f, _, _ = synthetic
    rng = np.random.default_rng(1)
    X = f[ff.MODELS["FF5"]].to_numpy()
    b = np.array([1.0, 0.2, 0.0, 0.1, 0.0])
    rets = pd.DataFrame({k: f["RF"] + X @ b + rng.normal(0, 0.005, len(f)) for k in ("a", "b")}, index=f.index)
    rets["junk"] = f["RF"] + X @ (60 * b) + rng.normal(0, 0.005, len(f))
    kw = dict(model="FF5", window=252, min_periods=126, shrink=0.3, factors=f)
    pool = pd.DataFrame(True, index=f.index, columns=["a", "b"])
    clean = ff.residual_returns(rets[["a", "b"]], **kw)
    pooled = ff.residual_returns(rets, **kw, shrink_pool=pool)[["a", "b"]]
    unpooled = ff.residual_returns(rets, **kw)[["a", "b"]]
    pd.testing.assert_frame_equal(pooled, clean)
    assert (unpooled - clean).abs().max().max() > 1e-3
    pd.testing.assert_frame_equal(ff.residual_returns(rets, **kw, shrink_pool=None), ff.residual_returns(rets, **kw))
