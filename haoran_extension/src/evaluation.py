"""Evaluation of a pairs overlay on fixed reference capital, without compounding.

All P&L, fees and notionals are expressed per unit of fixed reference capital C.
Annual returns are arithmetic means times 252; cumulative P&L is a sum, not a
growth-of-wealth series. Drawdowns include the initial zero-P&L observation.

Accepted ledger aliases:
    gross: gross, gross_return, gross_pnl
    tc: tc, tcost, cost, trading_cost
    borrow: borrow, borrow_cost
    net: net, net_return, net_pnl
    turnover: turnover, turnover_l1, traded_abs
        This is the SUM of absolute net-stock trades / C (not already halved).
    long: gross_long, long_exposure, long_notional
    short: gross_short, short_exposure, short_notional (either sign accepted)
    gross exposure: gross_exposure, total_gross

Missing optional exposure/turnover fields yield NaN summaries rather than a
fabricated zero. Missing required P&L/cost fields or nonfinite observations raise.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


ALIASES: dict[str, tuple[str, ...]] = {
    "gross": ("gross", "gross_return", "gross_pnl"),
    "tc": ("tc", "tcost", "cost", "trading_cost"),
    "borrow": ("borrow", "borrow_cost"),
    "net": ("net", "net_return", "net_pnl"),
    "turnover": ("turnover", "turnover_l1", "traded_abs"),
    "long": ("gross_long", "long_exposure", "long_notional"),
    "short": ("gross_short", "short_exposure", "short_notional"),
    "exposure": ("gross_exposure", "total_gross"),
}


def _series(frame: pd.DataFrame, key: str, *, required: bool = True) -> pd.Series | None:
    for name in ALIASES.get(key, (key,)):
        if name in frame.columns:
            result = pd.to_numeric(frame[name], errors="raise").astype(float)
            if not np.isfinite(result.to_numpy()).all():
                raise ValueError(f"Nonfinite observations in ledger column {name!r}")
            return result
    if required:
        raise KeyError(f"Missing ledger column for {key!r}; accepted: {ALIASES.get(key, (key,))}")
    return None


def _dated_frame(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    if not isinstance(out.index, pd.DatetimeIndex):
        if "date" not in out.columns:
            raise ValueError("Ledger must have a DatetimeIndex or an explicit 'date' column")
        out.index = pd.DatetimeIndex(pd.to_datetime(out.pop("date")))
    if out.index.has_duplicates or not out.index.is_monotonic_increasing:
        raise ValueError("Ledger dates must be unique and increasing; do not silently reorder trades")
    return out


def _array(values: Any) -> np.ndarray:
    if isinstance(values, pd.DataFrame):
        values = _series(values, "net")
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or len(x) < 2:
        raise ValueError("At least two one-dimensional daily observations are required")
    if not np.isfinite(x).all():
        raise ValueError("Daily observations must all be finite; align common dates before evaluation")
    return x


def _sharpe(x: np.ndarray, periods_per_year: int) -> float:
    sd = float(np.std(x, ddof=1))
    if np.ptp(x) == 0 or sd == 0:
        return float("nan")
    return float(np.sqrt(periods_per_year) * np.mean(x) / sd)


def _pnl_drawdown(x: np.ndarray) -> float:
    curve = np.concatenate(([0.0], np.cumsum(x)))
    return float(np.min(curve - np.maximum.accumulate(curve)))


def newey_west_mean_t(values: Any, *, lags: int | None = None) -> dict[str, float | int]:
    """HAC t statistic for a zero DAILY mean, not a factor-regression alpha t.

    Uses Bartlett weights and gamma_k = sum(u_t u_(t-k))/T. The default lag is
    floor(4*(T/100)^(2/9)), capped at T-1. No independent-return assumption is
    imposed. A constant series has zero estimated error and an undefined t.
    """
    x = _array(values)
    n = len(x)
    selected_lags = int(np.floor(4 * (n / 100) ** (2 / 9))) if lags is None else int(lags)
    if selected_lags < 0:
        raise ValueError("lags must be nonnegative")
    selected_lags = min(selected_lags, n - 1)
    mean = float(x.mean())
    u = x - mean
    long_run_variance = float(u @ u / n)
    for k in range(1, selected_lags + 1):
        gamma = float(u[k:] @ u[:-k] / n)
        long_run_variance += 2 * (1 - k / (selected_lags + 1)) * gamma
    if np.ptp(x) == 0:
        long_run_variance = 0.0
    # The Bartlett estimate is PSD; clip only numerical negative residuals.
    if long_run_variance < -1e-12 * max(float(u @ u / n), 1e-30):
        raise ArithmeticError("Unexpected negative Bartlett long-run variance")
    long_run_variance = max(0.0, long_run_variance)
    se = float(np.sqrt(long_run_variance / n))
    return {
        "n": n,
        "lags": selected_lags,
        "mean_daily": mean,
        "se_mean_daily": se,
        "long_run_variance": long_run_variance,
        "t": mean / se if se > 0 else float("nan"),
    }


def summarize_daily(
    daily: pd.DataFrame,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    *,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """Inclusive-date arithmetic statistics for a fixed-reference-capital ledger.

    Drawdown entries are nonpositive P&L/C, not compounded-wealth drawdowns.
    Cost entries are positive annualized drags. Turnover is half the sum of
    absolute net trades, annualized by observations/252. No values are percent
    units: e.g. 0.035 means 3.5%, and a turnover value of 5 means 5 times/year.
    """
    x = _dated_frame(daily)
    if start is not None:
        x = x.loc[x.index >= pd.Timestamp(start)]
    if end is not None:
        x = x.loc[x.index <= pd.Timestamp(end)]
    if len(x) < 2:
        raise ValueError("The selected period has fewer than two observations")
    gross = _series(x, "gross").to_numpy()
    net = _series(x, "net").to_numpy()
    tc = _series(x, "tc").to_numpy()
    borrow = _series(x, "borrow").to_numpy()
    turn = _series(x, "turnover", required=False)
    long = _series(x, "long", required=False)
    short = _series(x, "short", required=False)
    if short is not None:
        short = short.abs()
    exposure = _series(x, "exposure", required=False)
    if exposure is None and long is not None and short is not None:
        exposure = long + short
    nw = newey_west_mean_t(net)
    out: dict[str, Any] = {
        "n_days": len(x),
        "start": x.index[0].date().isoformat(),
        "end": x.index[-1].date().isoformat(),
        "gross_ret_pa": float(gross.mean() * periods_per_year),
        "net_ret_pa": float(net.mean() * periods_per_year),
        "gross_vol_pa": float(gross.std(ddof=1) * np.sqrt(periods_per_year)),
        "net_vol_pa": float(net.std(ddof=1) * np.sqrt(periods_per_year)),
        "gross_sharpe": _sharpe(gross, periods_per_year),
        "net_sharpe": _sharpe(net, periods_per_year),
        "gross_cum_pnl": float(gross.sum()),
        "net_cum_pnl": float(net.sum()),
        "gross_max_drawdown": _pnl_drawdown(gross),
        "net_max_drawdown": _pnl_drawdown(net),
        "trading_cost_pa": float(tc.mean() * periods_per_year),
        "borrow_cost_pa": float(borrow.mean() * periods_per_year),
        "cost_plus_borrow_pa": float((tc + borrow).mean() * periods_per_year),
        "turnover_oneway_pa": float(turn.mean() * periods_per_year / 2) if turn is not None else float("nan"),
        "avg_gross_exposure": float(exposure.mean()) if exposure is not None else float("nan"),
        "avg_long_exposure": float(long.mean()) if long is not None else float("nan"),
        "avg_short_exposure": float(short.mean()) if short is not None else float("nan"),
        "avg_net_exposure": float((long - short).mean()) if long is not None and short is not None else float("nan"),
        "nw_net_mean_t": nw["t"],
        "nw_lags": nw["lags"],
    }
    return out


def stationary_bootstrap_paired(
    ff5: Any,
    ff7: Any,
    *,
    n_boot: int = 10_000,
    mean_block: float = 21.0,
    seed: int = 20_261_203,
    batch_size: int = 128,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """Paired circular stationary bootstrap for FF7-minus-FF5, bounded memory.

    Inputs may be arrays, aligned Series, or aligned ledgers with a net column.
    The same sampled indices are used for both strategies. Block lengths are
    geometrically distributed with the specified mean. Returns uncentered
    percentile 95% CIs, not a null-imposed p value. Two independent RNG streams
    make results invariant to the memory batch size. Degenerate bootstrap
    Sharpes are excluded and their count reported; means always use all draws.
    """
    if isinstance(ff5, (pd.Series, pd.DataFrame)) and isinstance(ff7, (pd.Series, pd.DataFrame)):
        if not ff5.index.equals(ff7.index):
            raise ValueError("Paired inputs must have exactly equal ordered date indices")
    a, b = _array(ff5), _array(ff7)
    if len(a) != len(b):
        raise ValueError("Paired inputs must have equal lengths")
    if n_boot < 2 or batch_size < 1 or mean_block < 1:
        raise ValueError("Require n_boot >= 2, batch_size >= 1, mean_block >= 1")
    n = len(a)
    streams = np.random.SeedSequence(seed).spawn(2)
    restart_rng, start_rng = (np.random.default_rng(s) for s in streams)
    mean_diffs = np.empty(n_boot, dtype=float)
    sharpe_diffs = np.full(n_boot, np.nan, dtype=float)
    positions = np.arange(n, dtype=np.int64)[None, :]
    annual_root = np.sqrt(periods_per_year)
    for offset in range(0, n_boot, batch_size):
        count = min(batch_size, n_boot - offset)
        restart = restart_rng.random((count, n)) < (1.0 / mean_block)
        restart[:, 0] = True
        # Every restart has a uniformly sampled circular origin. For each point,
        # take the most recent origin and advance by time since that restart.
        origins = start_rng.integers(0, n, size=(count, n), dtype=np.int64)
        last_restart = np.maximum.accumulate(np.where(restart, positions, 0), axis=1)
        indices = (np.take_along_axis(origins, last_restart, axis=1) + positions - last_restart) % n
        aa, bb = a[indices], b[indices]
        ma, mb = aa.mean(axis=1), bb.mean(axis=1)
        sa, sb = aa.std(axis=1, ddof=1), bb.std(axis=1, ddof=1)
        mean_diffs[offset:offset + count] = (mb - ma) * periods_per_year
        good = (np.ptp(aa, axis=1) > 0) & (np.ptp(bb, axis=1) > 0) & (sa > 0) & (sb > 0)
        block_sharpe = np.full(count, np.nan)
        block_sharpe[good] = annual_root * (mb[good] / sb[good] - ma[good] / sa[good])
        sharpe_diffs[offset:offset + count] = block_sharpe
    valid = sharpe_diffs[np.isfinite(sharpe_diffs)]
    mean_ci = np.quantile(mean_diffs, [0.025, 0.975])
    sharpe_ci = np.quantile(valid, [0.025, 0.975]) if len(valid) else np.array([np.nan, np.nan])
    delta_nw = newey_west_mean_t(b - a)
    return {
        "n_days": n,
        "n_boot": n_boot,
        "mean_block": float(mean_block),
        "seed": seed,
        "difference_direction": "FF7 minus FF5",
        "mean_diff_pa": float((b.mean() - a.mean()) * periods_per_year),
        "mean_diff_ci95_low": float(mean_ci[0]),
        "mean_diff_ci95_high": float(mean_ci[1]),
        "sharpe_diff": _sharpe(b, periods_per_year) - _sharpe(a, periods_per_year),
        "sharpe_diff_ci95_low": float(sharpe_ci[0]),
        "sharpe_diff_ci95_high": float(sharpe_ci[1]),
        "valid_sharpe_draws": int(len(valid)),
        "nw_mean_diff_t": delta_nw["t"],
        "nw_lags": delta_nw["lags"],
        "interval_method": "paired circular stationary bootstrap, uncentered percentile 95%",
    }


def funding_sensitivity(
    daily: pd.DataFrame,
    repo_rates: pd.Series,
    *,
    funding_spread: float = 0.01,
    rebate_haircut: float = 0.005,
    day_basis: float = 365.0,
) -> pd.DataFrame:
    """Conditional marked-notional carry approximation, not a broker cash ledger.

    Rates must be annual DECIMALS (5% = .05), observed/known at their index date,
    NOT already lagged. Rate and long/short exposure are lagged once internally.
    Missing dates forward-fill from past observations only; no backfilling.
    Funding = lagged long * (repo + 100bp) * calendar-days/365; short proceeds
    receive repo - 50bp. No floor is imposed on either rate. The first ledger
    date has no prior positions/interval. Apply this to the complete ledger
    before slicing evaluation periods. This adds no benchmark cash return.
    """
    if day_basis <= 0:
        raise ValueError("day_basis must be positive")
    x = _dated_frame(daily)
    long = _series(x, "long")
    short = _series(x, "short").abs()
    net = _series(x, "net")
    if (long < 0).any():
        raise ValueError("Long exposure must be nonnegative")
    rates = pd.to_numeric(repo_rates, errors="raise").astype(float).copy()
    if not isinstance(rates.index, pd.DatetimeIndex):
        raise ValueError("repo_rates must have a DatetimeIndex")
    if rates.index.has_duplicates or not rates.index.is_monotonic_increasing:
        raise ValueError("repo_rates dates must be unique and increasing")
    if not np.isfinite(rates.dropna().to_numpy()).all():
        raise ValueError("Nonfinite repo rates")
    known = rates.reindex(rates.index.union(x.index)).sort_index().ffill().reindex(x.index)
    previous_rate = known.shift(1)
    previous_long = long.shift(1).fillna(0.0)
    previous_short = short.shift(1).fillna(0.0)
    elapsed = x.index.to_series().diff().dt.total_seconds().div(86400.0).fillna(0.0)
    active_interval = (elapsed > 0) & ((previous_long > 0) | (previous_short > 0))
    if previous_rate.loc[active_interval].isna().any():
        raise ValueError("No previously known repo rate for one or more funded intervals")
    fund = previous_long * (previous_rate + funding_spread) * elapsed / day_basis
    rebate = previous_short * (previous_rate - rebate_haircut) * elapsed / day_basis
    fund = fund.where(active_interval, 0.0)
    rebate = rebate.where(active_interval, 0.0)
    x["repo_rate_lagged"] = previous_rate
    x["calendar_days"] = elapsed
    x["funding_cost"] = fund
    x["rebate_income"] = rebate
    x["funding_net_carry"] = rebate - fund
    x["funded_net"] = net + x["funding_net_carry"]
    x.attrs.update({
        "funding_method": "conditional marked-notional financing approximation; not observed broker terms",
        "funding_spread_pa": funding_spread,
        "rebate_haircut_pa": rebate_haircut,
        "day_basis": day_basis,
        "rate_lag": "one preceding ledger close; do not pre-lag input rates",
    })
    return x


def risk_scale_from_unit(
    daily: pd.DataFrame | pd.Series,
    *,
    window: int = 63,
    target: float = 0.035,
    max_scale: float = 1.0,
    return_col: str = "gross",
    periods_per_year: int = 252,
) -> pd.Series:
    """Lagged unit-sleeve volatility scale for execution by the portfolio engine.

    This is a DECISION-DATE scale: the rolling window is shifted once, so only
    returns strictly before that date enter. The engine must apply its own
    signal/execution lag and charge trades caused by changed scales. This
    function does not scale P&L or claim to control combined benchmark TE.
    Insufficient history or zero volatility produces zero allocation.
    """
    if window < 2 or target < 0 or max_scale < 0:
        raise ValueError("Require window >= 2 and nonnegative target/max_scale")
    r = _series(daily, return_col) if isinstance(daily, pd.DataFrame) else pd.to_numeric(daily, errors="raise").astype(float)
    if not np.isfinite(r.to_numpy()).all():
        raise ValueError("Unit strategy returns must be finite")
    lagged_vol = r.rolling(window=window, min_periods=window).std(ddof=1).shift(1) * np.sqrt(periods_per_year)
    scale = (target / lagged_vol.where(lagged_vol > 0)).clip(lower=0.0, upper=max_scale).fillna(0.0)
    scale.name = "risk_scale"
    return scale
