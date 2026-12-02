"""Fama-French factor models: regressions with Newey-West (HAC) errors, rolling betas, point-in-time residuals and a
factor / residual risk split for the overlay's tracking-error budget.

Factors come from the Ken French Data Library (``data/french/``, ``scripts/fetch_french.py``), as decimals.
Models: CAPM, FF3 (FF3 file's SMB/HML), FF5, FF5+MOM. Regions: ``us`` (US research factors) and ``dev``
(Developed markets, USD). Returns passed in are total returns (decimal); ``subtract_rf=True`` turns them into
excess returns with the factor file's RF. For a self-financing long/short strategy pass ``subtract_rf=False``.

Estimation and inference are kept apart: ``rolling_betas`` / ``residual_returns`` give rolling OLS point estimates
only (no standard errors; overlapping windows make per-window t-stats meaningless). Inference uses ``regress``
(OLS with Newey-West HAC errors) on the full sample or on explicit sub-periods (``start`` / ``end``).
The 3-4 % tracking-error budget applies to total active risk vs the benchmark - futures-vs-benchmark mismatch plus
the overlay - see ``total_active_risk``; ``risk_split`` only decomposes a single series.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm

from qmim import DATA
from qmim import config

MODELS = {k: list(v) for k, v in config.get("factors.models").items()}
ANN = dict(config.get("factors.periods_per_year"))
_NW = config.get("regression.newey_west")
_ROLL = config.get("regression.rolling")
_RES = config.get("regression.residuals")


def load_factors(model: str = "FF5+MOM", freq: str = "D", region: str = "us") -> pd.DataFrame:
    """Factor returns for ``model`` plus RF (decimal), indexed by trading day (D) or month end (M)."""
    sfx = "" if freq == "D" else "_m"
    base = "ff3" if model in ("CAPM", "FF3") else "ff5"
    f = pd.read_parquet(DATA / "french" / f"{region}_{base}{sfx}.parquet")
    if model == "FF5+MOM":
        mom = pd.read_parquet(DATA / "french" / f"{region}_mom{sfx}.parquet")
        f = f.join(mom.iloc[:, 0].rename("MOM"), how="inner")
    return f[MODELS[model] + ["RF"]].dropna()


def nw_lags(n: int) -> int:
    """Newey-West (1994) rule of thumb: floor(4 (T/100)^(2/9))."""
    return int(np.floor(_NW["a"] * (n / 100.0) ** _NW["b"]))


def regress(y: pd.Series, model: str = "FF5+MOM", freq: str = "D", region: str = "us", subtract_rf: bool = True,
            factors: pd.DataFrame | None = None, hac_lags: int | None = None, start=None, end=None) -> dict:
    """OLS of (excess) returns on factors with HAC standard errors. Alpha is annualised arithmetically."""
    f = factors if factors is not None else load_factors(model, freq, region)
    x = pd.concat([y.rename("y"), f], axis=1, join="inner").dropna()
    if start is not None:
        x = x[x.index >= pd.Timestamp(start)]
    if end is not None:
        x = x[x.index <= pd.Timestamp(end)]
    cols = MODELS[model]
    if len(x) < len(cols) + 10:
        return {"model": model, "n": int(len(x))}
    yy = x["y"] - x["RF"] if subtract_rf else x["y"]
    lags = nw_lags(len(x)) if hac_lags is None else hac_lags
    res = sm.OLS(yy, sm.add_constant(x[cols])).fit(cov_type="HAC", cov_kwds={"maxlags": lags, "use_correction": True})
    a = ANN[freq]
    out = {"model": model, "freq": freq, "region": region, "n": int(len(x)), "start": x.index.min().date(),
           "end": x.index.max().date(), "hac_lags": lags,
           "alpha_ann_pct": 100 * a * res.params["const"], "alpha_t": res.tvalues["const"],
           "r2": res.rsquared, "adj_r2": res.rsquared_adj,
           "resid_vol_ann_pct": 100 * np.sqrt(a) * res.resid.std(ddof=len(cols) + 1),
           "total_vol_ann_pct": 100 * np.sqrt(a) * yy.std()}
    for c in cols:
        out[f"b_{c}"] = res.params[c]
        out[f"t_{c}"] = res.tvalues[c]
    return out


def regress_table(returns: pd.DataFrame, models=("CAPM", "FF3", "FF5", "FF5+MOM"), **kw) -> pd.DataFrame:
    """One row per (series, model)."""
    rows = []
    for c in returns.columns:
        for m in models:
            rows.append({"series": c, **regress(returns[c], model=m, **kw)})
    return pd.DataFrame(rows)


def _rolling_ols(y: np.ndarray, X: np.ndarray, window: int, min_periods: int):
    """Rolling OLS with intercept via windowed sums of cross-products; NaN rows are skipped.

    Returns (coef[T, k+1] with the window ending at t inclusive, r2[T], nobs[T]).
    """
    T, k = X.shape
    Z = np.column_stack([np.ones(T), X])
    ok = np.isfinite(y) & np.isfinite(Z).all(axis=1)
    Zm = np.where(ok[:, None], Z, 0.0)
    ym = np.where(ok, y, 0.0)

    def rsum(a):
        c = np.cumsum(np.concatenate([np.zeros((1,) + a.shape[1:]), a]), axis=0)
        return c[window:] - c[:-window] if T >= window else np.zeros((0,) + a.shape[1:])

    pad = lambda a: np.concatenate([np.full((window - 1,) + a.shape[1:], np.nan), a]) if T >= window else \
        np.full((T,) + a.shape[1:], np.nan)  # noqa: E731
    ZZ = pad(rsum(Zm[:, :, None] * Zm[:, None, :]))
    Zy = pad(rsum(Zm * ym[:, None]))
    yy = pad(rsum(ym ** 2))
    sy = pad(rsum(ym))
    n = pad(rsum(ok.astype(float)))
    coef = np.full((T, k + 1), np.nan)
    r2 = np.full(T, np.nan)
    good = np.where(n >= min_periods)[0]
    for t in good:
        try:
            b = np.linalg.solve(ZZ[t], Zy[t])
        except np.linalg.LinAlgError:
            continue
        coef[t] = b
        ssr = yy[t] - 2 * b @ Zy[t] + b @ ZZ[t] @ b
        sst = yy[t] - sy[t] ** 2 / n[t]
        r2[t] = 1 - ssr / sst if sst > 0 else np.nan
    return coef, r2, n


def rolling_betas(y: pd.Series, model: str = "FF5+MOM", window: int = _ROLL["window"], min_periods: int | None = None,
                  freq: str = "D", region: str = "us", subtract_rf: bool = True,
                  factors: pd.DataFrame | None = None) -> pd.DataFrame:
    """Rolling alpha (per period), betas and R^2; row t uses observations up to and including t."""
    f = factors if factors is not None else load_factors(model, freq, region)
    x = pd.concat([y.rename("y"), f], axis=1, join="inner")
    yy = (x["y"] - x["RF"]) if subtract_rf else x["y"]
    cols = MODELS[model]
    coef, r2, n = _rolling_ols(yy.to_numpy(float), x[cols].to_numpy(float), window, min_periods or window // 2)
    out = pd.DataFrame(coef, index=x.index, columns=["alpha"] + cols)
    out["r2"], out["nobs"] = r2, n
    return out


def residual_returns(returns: pd.DataFrame, model: str = "FF5", window: int = _RES["window"],
                     min_periods: int = _RES["min_periods"], shrink: float = 0.0, subtract_alpha: bool = False, freq: str = "D", region: str = "us",
                     subtract_rf: bool = True, factors: pd.DataFrame | None = None,
                     shrink_pool: pd.DataFrame | None = None) -> pd.DataFrame:
    """Point-in-time factor-neutral residuals: e_t = x_t - beta_{t-1}' f_t (- alpha_{t-1} if subtract_alpha).

    Loadings are estimated on the ``window`` observations ending at t-1, so e_t uses no data after t.
    ``shrink`` in [0, 1] pulls each stock's slopes towards the cross-sectional mean slope on the same date.
    ``shrink_pool``: optional bool frame (dates x ids) of the names that form that mean, e.g. the point-in-time
    eligible universe, so illiquid names with bad prints cannot move every stock's target. It must be known at
    each date (forward-filled month-end screens are fine). Dates with no pool name fall back to all names.
    Default None = all columns (the snapshot's saved residuals).
    """
    f = factors if factors is not None else load_factors(model, freq, region)
    cols = MODELS[model]
    f = f.reindex(returns.index)
    X = f[cols].to_numpy(float)
    rf = f["RF"].to_numpy(float) if subtract_rf else 0.0
    coefs = {}
    for c in returns.columns:
        y = returns[c].to_numpy(float) - rf
        coef, _, _ = _rolling_ols(y, X, window, min_periods)
        coefs[c] = coef
    B = np.stack([coefs[c] for c in returns.columns], axis=1)  # T x N x (k+1)
    if shrink:
        mean = np.nanmean(B[:, :, 1:], axis=1, keepdims=True)
        if shrink_pool is not None:
            pool = shrink_pool.reindex(index=returns.index, columns=returns.columns).fillna(False).to_numpy(bool)
            pmean = np.nanmean(np.where(pool[:, :, None], B[:, :, 1:], np.nan), axis=1, keepdims=True)
            mean = np.where(np.isfinite(pmean), pmean, mean)
        B[:, :, 1:] = (1 - shrink) * B[:, :, 1:] + shrink * np.where(np.isfinite(B[:, :, 1:]), mean, np.nan)
    B = np.concatenate([np.full((1,) + B.shape[1:], np.nan), B[:-1]], axis=0)  # use t-1 estimates
    Y = returns.to_numpy(float) - (rf[:, None] if subtract_rf else 0.0)
    fit = np.einsum("tnk,tk->tn", B[:, :, 1:], X)
    if subtract_alpha:
        fit = fit + B[:, :, 0]
    return pd.DataFrame(Y - fit, index=returns.index, columns=returns.columns)


def risk_split(r: pd.Series, model: str = "FF5+MOM", freq: str = "D", region: str = "us", subtract_rf: bool = False,
               te_budget: tuple[float, float] = tuple(config.get("overlay.tracking_error_budget")), factors: pd.DataFrame | None = None) -> dict:
    """Annualised total, factor-explained and residual volatility of an (active / overlay) return series.

    For a market-neutral overlay the series is its own active return, so total vol = tracking error.
    """
    reg = regress(r, model, freq, region, subtract_rf, factors=factors)
    f = factors if factors is not None else load_factors(model, freq, region)
    cols = MODELS[model]
    x = pd.concat([r.rename("y"), f], axis=1, join="inner").dropna()
    b = np.array([reg[f"b_{c}"] for c in cols])
    a = ANN[freq]
    fac_var = float(b @ x[cols].cov().to_numpy() @ b) * a
    tot = reg["total_vol_ann_pct"] / 100
    return {"model": model, "te_ann_pct": 100 * tot, "factor_vol_ann_pct": 100 * np.sqrt(fac_var),
            "resid_vol_ann_pct": reg["resid_vol_ann_pct"], "factor_share_of_var": fac_var / tot ** 2 if tot else np.nan,
            "within_budget": te_budget[0] <= tot <= te_budget[1], "below_budget": tot < te_budget[0],
            **{f"b_{c}": reg[f"b_{c}"] for c in cols}, "alpha_ann_pct": reg["alpha_ann_pct"], "alpha_t": reg["alpha_t"]}


def total_active_risk(overlay: pd.Series, exposure: pd.Series, benchmark: pd.Series, freq: str = "M",
                      te_budget: tuple[float, float] = tuple(config.get("overlay.tracking_error_budget"))) -> dict:
    """Tracking error of the whole portfolio vs the benchmark: (exposure - benchmark) + overlay.

    ``exposure`` is the return of the instrument holding benchmark beta (e.g. collateralised futures total return),
    ``overlay`` the market-neutral pairs book's return on portfolio capital. The budget check is on the total, so
    futures basis / roll / index mismatch uses part of the budget before the overlay gets any.
    """
    x = pd.concat([overlay.rename("ov"), exposure.rename("ex"), benchmark.rename("bm")], axis=1, join="inner").dropna()
    mis = x["ex"] - x["bm"]
    tot = mis + x["ov"]
    a = np.sqrt(ANN[freq])
    te, te_mis, te_ov = tot.std() * a, mis.std() * a, x["ov"].std() * a
    return {"n": len(x), "start": x.index.min(), "end": x.index.max(), "te_total_pct": 100 * te,
            "te_mismatch_pct": 100 * te_mis, "te_overlay_pct": 100 * te_ov, "corr_mismatch_overlay": mis.corr(x["ov"]),
            "mismatch_mean_ann_pct": 100 * mis.mean() * ANN[freq],
            "overlay_te_room_pct": 100 * np.sqrt(max(te_budget[1] ** 2 - te_mis ** 2, 0.0)),
            "within_budget": te_budget[0] <= te <= te_budget[1], "above_budget": te > te_budget[1]}


def to_monthly(r: pd.DataFrame | pd.Series, min_obs: int = config.get("regression.monthly_min_days")):
    """Compound daily returns to calendar months (month-end index), NaN if fewer than ``min_obs`` days."""
    g = (1 + r).groupby(r.index.to_period("M"))
    out = g.prod(min_count=min_obs) - 1
    out.index = out.index.to_timestamp("M")
    return out
