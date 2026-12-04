"""Meaningful factor tests: units/mapping, causality, shrink targets and rank deficiency."""
from __future__ import annotations

from pathlib import Path
import sys
import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from factor_model import (FactorConfig, BASE_FACTORS, build_factor_inputs,
                          compute_matched_residuals, _rolling_slopes, _shrink_slopes)


def sample(n=130):
    rng = np.random.default_rng(719)
    dates = pd.bdate_range("2010-01-04", periods=n)
    ff = pd.DataFrame(rng.normal(0, .01, (n, 5)), index=dates, columns=BASE_FACTORS)
    ff["RF"] = .0001
    hc = pd.DataFrame({"Hlth": rng.normal(0, .012, n)}, index=dates)
    ind = pd.DataFrame(rng.normal(0, .014, (n, 3)), index=dates, columns=["Drugs", "MedEq", "Hlth"])
    names = ["A", "B", "C", "D"]
    groups = pd.Series(["pharma", "biotech", "tools", "services"], index=names)
    ret = pd.DataFrame(rng.normal(0, .02, (n, 4)), index=dates, columns=names)
    eligibility = pd.DataFrame(True, index=dates, columns=names)
    return ret, ff, hc, ind, groups, eligibility


def test_factor_units_market_total_and_fixed_mapping():
    ret, ff, hc, ind, groups, _ = sample()
    groups["unknown"] = "unclassified"
    inp = build_factor_inputs(ff, hc, ind, groups)
    ext = inp.extended_by_proxy["Drugs"]
    np.testing.assert_allclose(ext.HC_minus_market, hc.Hlth - ff["Mkt-RF"] - ff.RF)
    np.testing.assert_allclose(ext.Industry_minus_HC, ind.Drugs - hc.Hlth)
    assert inp.stock_to_proxy.to_dict() == {"A": "Drugs", "B": "Drugs", "C": "MedEq", "D": "Hlth"}
    assert inp.diagnostics["unmapped_ids"] == ["unknown"]
    pct = build_factor_inputs(ff * 100, hc * 100, ind * 100, groups, input_units="percent")
    pd.testing.assert_frame_equal(inp.extended_by_proxy["Drugs"], pct.extended_by_proxy["Drugs"], atol=1e-14, rtol=1e-14)


def test_rolling_ols_matches_explicit_intercept_regression():
    rng = np.random.default_rng(24)
    x = rng.normal(0, .01, (85, 7))
    y = .003 + x @ np.arange(1, 8) / 7 + rng.normal(0, .01, 85)
    y[31] = np.nan
    cfg = FactorConfig(window=40, min_periods=25, base_shrink=0, extra_shrink=0)
    slopes, _ = _rolling_slopes(y, x, cfg)
    for t in [39, 55, 84]:
        lo = t + 1 - cfg.window
        ok = np.isfinite(y[lo:t+1])
        design = np.column_stack([np.ones(ok.sum()), x[lo:t+1][ok]])
        direct = np.linalg.lstsq(design, y[lo:t+1][ok], rcond=None)[0][1:]
        np.testing.assert_allclose(slopes[t], direct, rtol=1e-9, atol=1e-10)


def test_future_data_and_current_eligibility_cannot_change_prior_residuals():
    ret, ff, hc, ind, groups, eligibility = sample()
    cfg = FactorConfig(window=40, min_periods=25)
    original = compute_matched_residuals(ret, build_factor_inputs(ff, hc, ind, groups), eligibility, cfg)
    cut = ret.index[90]
    ret2, ff2, hc2, ind2, elig2 = [v.copy() for v in [ret, ff, hc, ind, eligibility]]
    ret2.loc[ret2.index > cut] *= -3
    ff2.loc[ff2.index > cut, list(BASE_FACTORS)] *= 2
    hc2.loc[hc2.index > cut] *= -2
    ind2.loc[ind2.index > cut] *= 2
    elig2.loc[elig2.index >= cut, ["A", "B", "C"]] = False
    altered = compute_matched_residuals(ret2, build_factor_inputs(ff2, hc2, ind2, groups), elig2, cfg)
    pd.testing.assert_frame_equal(original.baseline.loc[:cut], altered.baseline.loc[:cut])
    pd.testing.assert_frame_equal(original.extension.loc[:cut], altered.extension.loc[:cut])
    assert original.baseline.notna().equals(original.extension.notna())


def test_shrinkage_uses_eligible_all_for_base_and_proxy_bucket_for_extras():
    raw = np.zeros((1, 4, 7))
    raw[0, :, :5] = np.array([1, 3, 7, 100])[:, None]
    raw[0, :, 5:] = np.array([2, 4, 8, 200])[:, None]
    eligible = np.array([[True, True, True, False]])
    proxy = np.array(["Drugs", "Drugs", "MedEq", "MedEq"])
    _shrink_slopes(raw, eligible, proxy, FactorConfig())
    np.testing.assert_allclose(raw[0, :, 0], .7 * np.array([1, 3, 7, 100]) + .3 * (11 / 3))
    np.testing.assert_allclose(raw[0, :, 5], [.7 * 2 + .3 * 3, .7 * 4 + .3 * 3, 8, .7 * 200 + .3 * 8])


def test_current_return_cannot_enter_its_own_fitted_beta_or_shrink_target():
    ret, ff, hc, ind, groups, eligibility = sample()
    cfg = FactorConfig(window=40, min_periods=25)
    factors = build_factor_inputs(ff, hc, ind, groups)
    original = compute_matched_residuals(ret, factors, eligibility, cfg)
    changed = ret.copy()
    day = ret.index[90]
    changed.loc[day, "A"] += .10
    altered = compute_matched_residuals(changed, factors, eligibility, cfg)
    for arm in ["baseline", "extension"]:
        difference = getattr(altered, arm).loc[day] - getattr(original, arm).loc[day]
        np.testing.assert_allclose(difference, [.10, 0, 0, 0], atol=1e-12)


def test_missing_factor_and_singular_extension_mask_both_arms():
    ret, ff, hc, ind, groups, eligibility = sample()
    hc.iloc[75] = np.nan
    cfg = FactorConfig(window=40, min_periods=25)
    result = compute_matched_residuals(ret, build_factor_inputs(ff, hc, ind, groups), eligibility, cfg)
    assert result.baseline.iloc[75].isna().all()
    assert result.extension.iloc[75].isna().all()
    assert result.baseline.notna().equals(result.extension.notna())
    # Industry minus HC = 0 creates a singular extra regressor for Drugs.
    ind["Drugs"] = hc["Hlth"]
    singular = compute_matched_residuals(ret, build_factor_inputs(ff, hc, ind, groups), eligibility, cfg)
    assert singular.baseline[["A", "B"]].isna().all().all()
    assert singular.extension[["A", "B"]].isna().all().all()
    assert singular.baseline[["C", "D"]].notna().any().all()
