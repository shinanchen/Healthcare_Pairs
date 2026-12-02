"""Engle-Granger cointegration for pair candidates, restricted to I(1) inputs.

Cointegration is a property of non-stationary levels: run it on log prices or on cumulative residual returns
(``cum_residual``), never on daily (residual) returns, which are already stationary - the test would "find"
cointegration everywhere. ``engle_granger`` checks each leg with an ADF test and refuses legs that look I(0).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import adfuller, coint


def cum_residual(resid: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Cumulative residual return (an I(1) 'residual price' path); missing days add nothing."""
    return resid.fillna(0.0).cumsum().where(resid.notna().cumsum() > 0)


def log_price(tr: pd.DataFrame | pd.Series) -> pd.DataFrame | pd.Series:
    """Log total-return index from daily returns."""
    return np.log1p(tr.fillna(0.0)).cumsum().where(tr.notna().cumsum() > 0)


def looks_stationary(x: pd.Series, alpha: float = 0.05) -> bool:
    return adfuller(x.dropna(), autolag="AIC")[1] < alpha


def engle_granger(a: pd.Series, b: pd.Series, alpha: float = 0.05, check_inputs: bool = True) -> dict:
    """Engle-Granger test of levels ``a`` on ``b`` (log prices or cumulative residuals), with an I(1) input check."""
    x = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    if check_inputs:
        bad = [k for k in ("a", "b") if looks_stationary(x[k], alpha)]
        if bad:
            raise ValueError(f"leg(s) {bad} look stationary (ADF p < {alpha}); pass log prices or cum_residual(), "
                             "not returns")
    t, p, crit = coint(x["a"], x["b"])
    beta = np.polyfit(x["b"], x["a"], 1)[0]
    return {"n": len(x), "eg_t": t, "eg_p": p, "crit_5pct": crit[1], "hedge_ratio": beta, "cointegrated": p < alpha}
