"""Causal, matched-sample FF5 versus FF5 + two healthcare-factor residuals.

The added regressors are FF12 Hlth - (Mkt-RF + RF), and the mapped FF49
industry return - FF12 Hlth. French industry portfolios are practical proxies,
not historical GICS portfolios. The fixed mapping below is chosen before
evaluation. Unmatched stocks are excluded from BOTH arms.

Daily source returns must be decimals unless input_units='percent' is explicitly
passed. No return or factor gap is imputed here. Residuals use fitted slopes
from t-1; the regression includes an intercept, but the intercept is NOT
subtracted. A full 252-session clock window is required before the first fit,
with at least 126 complete stock/factor observations inside it by default.

FF5 slopes are shrunk 30% toward the eligible-stock cross-sectional mean in
each arm. Extra slopes are shrunk 30% within the same fixed proxy bucket.
Shrinking happens on the coefficient estimation date, before the one-session
lag; this also lags the eligibility information used by the shrinkage target.
An empty finite eligible pool leaves the raw coefficient unchanged.

The two arms use identical stock/date observations in their regressions, and
the returned residuals share the intersection of their valid-fit masks. The
eligibility panel controls shrinkage, not historical residual availability;
the backtest must separately apply its formation-date universe screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
import numpy as np
import pandas as pd


BASE_FACTORS = ("Mkt-RF", "SMB", "HML", "RMW", "CMA")
EXTRA_FACTORS = ("HC_minus_market", "Industry_minus_HC")
PROXY_MAP = {
    "pharma": "Drugs",
    "biotech": "Drugs",
    "medtech": "MedEq",
    "tools": "MedEq",
    "services": "Hlth",
    "hctech": "Hlth",
}
GICS_TO_GROUP = {
    "Pharmaceuticals": "pharma",
    "Biotechnology": "biotech",
    "Health Care Equipment & Supplies": "medtech",
    "Life Sciences Tools & Services": "tools",
    "Health Care Providers & Services": "services",
    "Health Care Technology": "hctech",
}


@dataclass(frozen=True)
class FactorConfig:
    window: int = 252
    min_periods: int = 126
    base_shrink: float = 0.30
    extra_shrink: float = 0.30
    max_condition_number: float = 1.0e10
    require_full_clock_window: bool = True

    def validate(self) -> None:
        if self.window < 10 or not 9 <= self.min_periods <= self.window:
            raise ValueError("Need window >= min_periods >= 9 for the seven-factor model.")
        if not 0 <= self.base_shrink <= 1 or not 0 <= self.extra_shrink <= 1:
            raise ValueError("Shrinkage weights must be between zero and one.")
        if self.max_condition_number <= 1:
            raise ValueError("max_condition_number must exceed one.")


@dataclass
class FactorInputs:
    baseline: pd.DataFrame
    extended_by_proxy: dict[str, pd.DataFrame]
    stock_to_proxy: pd.Series
    stock_groups: pd.Series
    diagnostics: dict


@dataclass
class ResidualResult:
    baseline: pd.DataFrame
    extension: pd.DataFrame
    diagnostics: dict


def _daily_frame(frame: pd.DataFrame, columns: list[str], name: str) -> pd.DataFrame:
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"{name} missing columns: {sorted(missing)}")
    out = frame.loc[:, columns].copy()
    out.index = pd.DatetimeIndex(out.index)
    if out.index.has_duplicates:
        raise ValueError(f"{name} has duplicate dates.")
    if out.index.tz is not None:
        out.index = out.index.tz_localize(None)
    out = out.sort_index().astype(float)
    if np.isinf(out.to_numpy()).any():
        raise ValueError(f"{name} contains infinite values.")
    return out


def build_factor_inputs(
    ff5: pd.DataFrame,
    ind12: pd.DataFrame,
    ind49: pd.DataFrame,
    stock_groups: pd.Series,
    *,
    input_units: str = "decimal",
) -> FactorInputs:
    """Build factors and a predetermined stock-to-proxy map, with no imputation.

    ``stock_groups`` is indexed by security ID and contains one of the six
    hc_group names above (exact GICS industry names are also accepted).
    The baseline's index supplies the trading calendar. Industry series are
    aligned to it without forward/backward filling. Missing factor rows remain
    missing and are excluded identically in both arms during fitting.
    """
    if stock_groups.index.has_duplicates:
        raise ValueError("stock_groups has duplicate security IDs.")
    if input_units not in {"decimal", "percent"}:
        raise ValueError("input_units must explicitly be 'decimal' or 'percent'.")
    base = _daily_frame(ff5, list(BASE_FACTORS) + ["RF"], "FF5")
    healthcare = _daily_frame(ind12, ["Hlth"], "FF12").reindex(base.index)
    industries = _daily_frame(ind49, ["Drugs", "MedEq", "Hlth"], "FF49").reindex(base.index)
    scale = 0.01 if input_units == "percent" else 1.0
    base *= scale
    healthcare *= scale
    industries *= scale
    # Catch the common percent/decimal mistake without silently guessing units.
    for name, frame in [("FF5", base), ("FF12", healthcare), ("FF49", industries)]:
        if np.nanmax(np.abs(frame.to_numpy()), initial=0.0) > 1.0:
            raise ValueError(f"{name} daily factor magnitude exceeds 100%; check units/missing-value codes.")
    hc = healthcare["Hlth"].reindex(base.index)
    market_total = base["Mkt-RF"] + base["RF"]
    extended = {}
    for proxy in ("Drugs", "MedEq", "Hlth"):
        frame = base.copy()
        frame[EXTRA_FACTORS[0]] = hc - market_total
        frame[EXTRA_FACTORS[1]] = industries[proxy].reindex(base.index) - hc
        extended[proxy] = frame
    groups = stock_groups.astype("string").str.strip().replace(GICS_TO_GROUP)
    mapped = groups.map(PROXY_MAP)
    excluded = mapped.index[mapped.isna()].astype(str).tolist()
    return FactorInputs(
        baseline=base,
        extended_by_proxy=extended,
        stock_to_proxy=mapped.dropna(),
        stock_groups=groups,
        diagnostics={
            "input_units": input_units,
            "internal_units": "decimal daily total/excess returns as defined per column",
            "mapping": dict(PROXY_MAP),
            "unmapped_ids": excluded,
            "proxy_caveat": "French industry portfolios are not point-in-time GICS portfolios.",
            "factor_rows": int(len(base)),
            "missing_extended_rows_by_proxy": {
                proxy: int(frame.isna().any(axis=1).sum()) for proxy, frame in extended.items()
            },
        },
    )


def _rolling_sum(values: np.ndarray, window: int) -> np.ndarray:
    """Trailing sums with a shortened initial clock window; no future rows."""
    cumulative = np.cumsum(values, axis=0, dtype=np.float64)
    out = cumulative.copy()
    out[window:] -= cumulative[:-window]
    return out


def _rolling_slopes(y: np.ndarray, x: np.ndarray, config: FactorConfig) -> tuple[np.ndarray, dict]:
    """Rolling OLS with intercept, returned as slopes ending at each row.

    Centered sufficient statistics permit vectorized small-matrix solves.
    Rank/conditioning is checked on the standardized centered Gram matrix, so
    a percent-versus-decimal scale of individual factors does not drive the
    numerical diagnostic. Singular/ill-conditioned windows return NaN.
    """
    n_dates, n_factors = x.shape
    good_row = np.isfinite(y) & np.isfinite(x).all(axis=1)
    xx = np.where(good_row[:, None], x, 0.0)
    yy = np.where(good_row, y, 0.0)
    n = _rolling_sum(good_row.astype(float), config.window)
    sx = _rolling_sum(xx, config.window)
    sy = _rolling_sum(yy, config.window)
    sxx = _rolling_sum(xx[:, :, None] * xx[:, None, :], config.window)
    sxy = _rolling_sum(xx * yy[:, None], config.window)
    candidates = n >= config.min_periods
    if config.require_full_clock_window:
        candidates[: config.window - 1] = False
    where = np.flatnonzero(candidates)
    slopes = np.full((n_dates, n_factors), np.nan, dtype=np.float64)
    if not len(where):
        return slopes, {"candidate_windows": 0, "valid_windows": 0, "singular_windows": 0}
    cov = sxx[where] - sx[where, :, None] * sx[where, None, :] / n[where, None, None]
    rhs = sxy[where] - sx[where] * sy[where, None] / n[where, None]
    diagonal = np.diagonal(cov, axis1=1, axis2=2)
    nonconstant = np.isfinite(cov).all(axis=(1, 2)) & (diagonal > 1.0e-16).all(axis=1)
    scale = np.sqrt(np.maximum(diagonal, 1.0e-300))
    standardized = cov / scale[:, :, None] / scale[:, None, :]
    use = np.flatnonzero(nonconstant)
    well = np.zeros(len(where), dtype=bool)
    if len(use):
        eigen = np.linalg.eigvalsh(standardized[use])
        well[use] = (eigen[:, 0] > 0) & (eigen[:, 0] >= eigen[:, -1] / config.max_condition_number)
    use = np.flatnonzero(well)
    if len(use):
        # The extra final dimension works on both NumPy 1.x and 2.x.
        try:
            coeff = np.linalg.solve(standardized[use], (rhs[use] / scale[use])[..., None])[..., 0]
            slopes[where[use]] = coeff / scale[use]
        except np.linalg.LinAlgError:
            # A boundary numerical failure must not erase all other windows.
            for j in use:
                try:
                    slopes[where[j]] = np.linalg.solve(standardized[j], rhs[j] / scale[j]) / scale[j]
                except np.linalg.LinAlgError:
                    pass
    valid = np.isfinite(slopes).all(axis=1)
    return slopes, {
        "candidate_windows": int(candidates.sum()),
        "valid_windows": int(valid.sum()),
        "singular_windows": int(candidates.sum() - valid.sum()),
    }


def _shrink_slopes(
    slopes: np.ndarray,
    eligibility: np.ndarray,
    proxies: np.ndarray,
    config: FactorConfig,
) -> dict:
    """Shrink in place using only contemporaneous eligible fitted coefficients.

    Array order is (date, security, factor). The caller lags the entire result
    afterwards, including the eligibility-dependent targets.
    """
    diagnostics = {}
    ranges = [("base", np.ones(len(proxies), dtype=bool), slice(0, 5), config.base_shrink)]
    if slopes.shape[2] > 5:
        ranges += [
            (f"extra_{proxy}", proxies == proxy, slice(5, 7), config.extra_shrink)
            for proxy in ("Drugs", "MedEq", "Hlth")
        ]
    for label, members, factor_slice, shrink in ranges:
        if not members.any():
            continue
        empty = np.zeros(slopes.shape[0], dtype=bool)
        # Work one factor at a time rather than duplicating the large 3-D tensor.
        for factor in range(factor_slice.start, factor_slice.stop):
            selected = slopes[:, members, factor]
            pool = eligibility[:, members] & np.isfinite(selected)
            count = pool.sum(axis=1, keepdims=True)
            total = np.where(pool, selected, 0.0).sum(axis=1, keepdims=True)
            target = np.divide(total, count, out=np.full_like(total, np.nan), where=count > 0)
            # No cross-bucket/noneligible fallback when the eligible pool is empty.
            replacement = (1 - shrink) * selected + shrink * target
            replacement = np.where(np.isfinite(target), replacement, selected)
            slopes[:, members, factor] = replacement
            empty |= count[:, 0] == 0
        diagnostics[f"{label}_empty_pool_dates"] = int(empty.sum())
    return diagnostics


def compute_matched_residuals(
    returns: pd.DataFrame,
    inputs: FactorInputs,
    eligibility: pd.DataFrame,
    config: FactorConfig | None = None,
    *,
    progress: Callable[[str], None] | None = None,
) -> ResidualResult:
    """Fit both arms and return equal-shaped, exactly matched residual panels.

    ``returns`` and factor source data are daily decimal returns. ``eligibility``
    may contain daily or month-end booleans; values are carried FORWARD onto
    sessions, never backward. Missing/unknown eligibility is False. Both arms
    fit only rows where that security's return and all seven mapped factors
    (including RF) are present. A singular extension fit also masks the
    corresponding baseline residual in the final matched comparison.

    Fitting is sequential by arm, with one slopes tensor retained at a time.
    At ~6,750 dates x 734 mapped securities, the largest tensor is ~277 MB;
    peak process memory should be below ~1 GB plus caller-owned input panels.
    """
    config = config or FactorConfig()
    config.validate()
    if returns.index.has_duplicates or returns.columns.has_duplicates:
        raise ValueError("returns must have unique dates and security IDs.")
    if eligibility.index.has_duplicates or eligibility.columns.has_duplicates:
        raise ValueError("eligibility must have unique dates and security IDs.")
    returns = returns.copy()
    returns.index = pd.DatetimeIndex(returns.index)
    if returns.index.tz is not None:
        returns.index = returns.index.tz_localize(None)
    returns = returns.sort_index()
    names = [name for name in returns.columns if name in inputs.stock_to_proxy.index]
    dates = returns.index.intersection(inputs.baseline.index).sort_values()
    if not names or len(dates) < config.window:
        raise ValueError("Not enough mapped securities or factor-calendar history.")
    ret = returns.reindex(index=dates, columns=names).to_numpy(dtype=np.float64)
    proxies = inputs.stock_to_proxy.reindex(names).to_numpy(dtype=str)
    elig = eligibility.copy()
    elig.index = pd.DatetimeIndex(elig.index)
    if elig.index.tz is not None:
        elig.index = elig.index.tz_localize(None)
    if not all(pd.api.types.is_bool_dtype(elig[c]) for c in elig.columns):
        values = elig.to_numpy()
        nonmissing = values[pd.notna(values)]
        if not np.isin(nonmissing, [False, True, 0, 1]).all():
            raise ValueError("eligibility values must be booleans or 0/1.")
    elig = elig.sort_index().reindex(columns=names)
    elig = elig.reindex(elig.index.union(dates)).ffill().reindex(dates).fillna(False).astype(bool)
    eligible = elig.to_numpy()
    base = inputs.baseline.reindex(dates)
    rf = base["RF"].to_numpy(float)
    extended = {p: f.reindex(dates) for p, f in inputs.extended_by_proxy.items()}
    common_factors = {p: f[list(BASE_FACTORS) + list(EXTRA_FACTORS) + ["RF"]].notna().all(axis=1).to_numpy()
                      for p, f in extended.items()}
    common = np.isfinite(ret)
    for proxy in ("Drugs", "MedEq", "Hlth"):
        members = proxies == proxy
        common[:, members] &= common_factors[proxy][:, None]
    excess = ret - rf[:, None]
    excess[~common] = np.nan
    results = {}
    diagnostics = {"factor_inputs": inputs.diagnostics, "mapped_stock_count": len(names),
                   "unmapped_return_ids": [str(c) for c in returns.columns if c not in names],
                   "dates": {"first": str(dates[0].date()), "last": str(dates[-1].date()), "count": len(dates)},
                   "common_observed_cells": int(common.sum()),
                   "config": config.__dict__.copy(), "alpha_subtracted": False,
                   "eligibility_used": "at beta estimation date, then beta and shrink target lagged one session",
                   "arm_diagnostics": {}}
    for arm in ("baseline", "extension"):
        columns = list(BASE_FACTORS) + (list(EXTRA_FACTORS) if arm == "extension" else [])
        matrices = {
            proxy: (extended[proxy] if arm == "extension" else base)[columns].to_numpy(float)
            for proxy in ("Drugs", "MedEq", "Hlth")
        }
        slopes = np.full((len(dates), len(names), len(columns)), np.nan, dtype=np.float64)
        counts = {"candidate_windows": 0, "valid_windows": 0, "singular_windows": 0}
        for j, name in enumerate(names):
            fitted, detail = _rolling_slopes(excess[:, j], matrices[proxies[j]], config)
            slopes[:, j, :] = fitted
            for key, value in detail.items():
                counts[key] += value
            if progress and (j % 100 == 0 or j == len(names) - 1):
                progress(f"{arm}: fitted {j + 1}/{len(names)} stocks")
        counts.update(_shrink_slopes(slopes, eligible, proxies, config))
        residuals = np.full_like(excess, np.nan)
        # Index t-1 here is the complete prior-day fitted AND shrunk slope.
        for proxy, x in matrices.items():
            members = np.flatnonzero(proxies == proxy)
            if not len(members):
                continue
            fitted = np.einsum("tnk,tk->tn", slopes[:-1, members, :], x[1:], optimize=True)
            residuals[1:, members] = excess[1:, members] - fitted
        residuals[~common] = np.nan
        counts["residual_cells_before_matching"] = int(np.isfinite(residuals).sum())
        results[arm] = residuals
        diagnostics["arm_diagnostics"][arm] = counts
        del slopes
    valid = np.isfinite(results["baseline"]) & np.isfinite(results["extension"])
    for arm in results:
        results[arm][~valid] = np.nan
        diagnostics["arm_diagnostics"][arm]["residual_cells_after_matching"] = int(valid.sum())
    diagnostics["matched_valid_cells"] = int(valid.sum())
    diagnostics["matched_nan_masks_equal"] = bool(np.array_equal(np.isnan(results["baseline"]), np.isnan(results["extension"])))
    return ResidualResult(
        baseline=pd.DataFrame(results["baseline"], index=dates, columns=names),
        extension=pd.DataFrame(results["extension"], index=dates, columns=names),
        diagnostics=diagnostics,
    )
