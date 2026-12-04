"""Causal pairs simulation for the separate FF5 versus FF5+2 experiment.

Signal definitions follow the 12 November 2026 worked example: formation on
252 days of cumulative residuals, a pure absolute-z rank buffer (10 slots),
and a secondary threshold rule (20 slots).  The execution ledger deliberately
corrects that small example: holdings drift between orders, overlapping stocks
are netted before fees, borrow accrues over calendar days, and the predetermined
window-end liquidation is charged.  It is not a byte-for-byte reproduction of
the example's P&L.  Both factor-model arms use this identical implementation.

All values are dollars per $1 fixed overlay capital, not compounded NAV.
Financing and benchmark tracking are separate accounting layers.  A missing
return is marked at zero while waiting for the five-day missing-data exit;
stale held exposure is reported explicitly.  These assumed exits are not
evidence of historical borrow availability or actual execution liquidity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Mapping, Sequence

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class BacktestConfig:
    rule: Literal["buffer", "threshold"] = "buffer"
    formation_days: int = 252
    min_obs: int = 200
    n_pairs: int = 20
    max_per_stock: int = 2
    max_per_group: int = 8
    df_critical: float = -2.86
    half_life_min: float = 5.0
    half_life_max: float = 63.0
    # Nov12 large-cap reference hurdle, both legs and entry plus exit.
    formation_roundtrip_cost: float = 0.0056
    cost_hurdle_multiple: float = 2.0
    spread_move_sd: float = 1.5
    buffer_slots: int = 10
    buffer_k: int = 10
    threshold_slots: int = 20
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 4.0
    missing_run: int = 5
    execution_lag: int = 1
    half_spread_large_bp: float = 5.0
    half_spread_small_mid_bp: float = 10.0
    impact_large_bp: float = 9.0
    impact_small_mid_bp: float = 19.0
    spread_multiplier: float = 1.0
    borrow_bp_pa: float = 30.0
    borrow_biotech_bp_pa: float | None = None
    borrow_other_bp_pa: float | None = None
    borrow_day_count: float = 365.0
    trade_start: str | None = "2002-01-01"
    trade_end: str | None = "2026-09-30"

    @property
    def slots(self) -> int:
        return self.buffer_slots if self.rule == "buffer" else self.threshold_slots

    def validate(self) -> None:
        if self.rule not in ("buffer", "threshold"):
            raise ValueError("rule must be buffer or threshold")
        if self.execution_lag < 1:
            raise ValueError("execution_lag must be at least one trading session")
        if not 1 <= self.min_obs <= self.formation_days:
            raise ValueError("min_obs must be in [1, formation_days]")
        if self.slots < 1 or self.missing_run < 1 or self.borrow_day_count <= 0:
            raise ValueError("slots, missing_run, and borrow_day_count must be positive")
        if self.spread_multiplier < 0 or self.borrow_bp_pa < 0:
            raise ValueError("costs cannot be negative")


@dataclass
class SignalResult:
    positions: pd.DataFrame
    events: pd.DataFrame
    forced_closures: dict[pd.Timestamp, tuple[str, ...]]


@dataclass(frozen=True)
class PairTarget:
    a: str
    b: str
    side: float


@dataclass
class Decision:
    date: pd.Timestamp
    targets: dict[str, PairTarget] = field(default_factory=dict)
    kind: Literal["rebalance", "forced_exit"] = "rebalance"
    close_pairs: tuple[str, ...] = ()
    scale: float = 1.0
    window_end: pd.Timestamp | None = None


@dataclass
class LedgerResult:
    daily: pd.DataFrame
    positions: pd.DataFrame
    prior_positions: pd.DataFrame
    trades: pd.DataFrame
    events: pd.DataFrame


@dataclass
class BacktestResult(LedgerResult):
    pair_stats: pd.DataFrame
    formations: pd.DataFrame
    signal_events: pd.DataFrame


def semiannual_formations(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last supplied trading session in each complete June/December month."""
    index = pd.DatetimeIndex(index).sort_values().unique()
    days = pd.Series(index, index=index)
    ends = days.groupby(index.to_period("M")).max()
    keep = [d for d in ends if d.month in (6, 12)
            and (d.to_period("M") < index[-1].to_period("M")
                 or d == index[-1] and d.day >= 28)]
    return pd.DatetimeIndex(keep)


def weekly_decisions(index: pd.DatetimeIndex) -> pd.Series:
    """Known session-calendar week ends; caller fixes the evaluation endpoint."""
    index = pd.DatetimeIndex(index)
    if len(index) == 0:
        return pd.Series(dtype=bool, index=index)
    s = pd.Series(index, index=index)
    return s.groupby(index.to_period("W-FRI")).transform("max").eq(s)


def pair_statistics(cumulative: np.ndarray, ids: Sequence[str], group: str) -> pd.DataFrame:
    """Nov12 Dickey-Fuller-with-intercept t, AR(1) half-life, sample mean/sd."""
    a, b = np.triu_indices(len(ids), 1)
    spreads = cumulative[:, a] - cumulative[:, b]
    x, dy = spreads[:-1], np.diff(spreads, axis=0)
    xc, yc = x - x.mean(axis=0), dy - dy.mean(axis=0)
    sxx = np.square(xc).sum(axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        rho = (xc * yc).sum(axis=0) / sxx
        errors = yc - rho * xc
        se = np.sqrt(np.square(errors).sum(axis=0) / (len(dy) - 2) / sxx)
        half_life = np.where(rho < 0, -np.log(2.0) / np.log1p(rho), np.inf)
        stat = rho / se
    return pd.DataFrame({"a": np.asarray(ids)[a], "b": np.asarray(ids)[b],
                         "group": group, "ssd": np.square(spreads).sum(axis=0),
                         "df_t": stat, "half_life": half_life,
                         "mu": spreads.mean(axis=0), "sd": spreads.std(axis=0, ddof=1)})


def select_pairs(window: pd.DataFrame, universe: pd.DataFrame,
                 config: BacktestConfig | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select only from supplied formation rows; no trading-period data enters."""
    cfg = config or BacktestConfig()
    cfg.validate()
    chunks = []
    for group, rows in universe.groupby("hc_group", sort=True):
        # Keep input stock order, matching Nov12. Pair direction is leg-order invariant.
        ids = [str(v) for v in rows["id"] if str(v) in window.columns]
        if len(ids) < 2:
            continue
        chunks.append(pair_statistics(window[ids].fillna(0.0).cumsum().to_numpy(), ids, str(group)))
    columns = ["a", "b", "group", "ssd", "df_t", "half_life", "mu", "sd", "passes", "selected_rank", "key"]
    if not chunks:
        empty = pd.DataFrame(columns=columns)
        return empty.copy(), empty.copy()
    candidates = pd.concat(chunks, ignore_index=True)
    candidates["passes"] = ((candidates.df_t < cfg.df_critical)
                             & candidates.half_life.between(cfg.half_life_min, cfg.half_life_max)
                             & (cfg.spread_move_sd * candidates.sd
                                >= cfg.cost_hurdle_multiple * cfg.formation_roundtrip_cost))
    candidates["selected_rank"] = np.nan
    candidates["key"] = candidates.a + "|" + candidates.b
    per_stock: dict[str, int] = {}
    per_group: dict[str, int] = {}
    picked: list[int] = []
    for row in candidates[candidates.passes].sort_values("df_t").itertuples():
        if per_stock.get(row.a, 0) >= cfg.max_per_stock or per_stock.get(row.b, 0) >= cfg.max_per_stock:
            continue
        if per_group.get(row.group, 0) >= cfg.max_per_group:
            continue
        picked.append(row.Index)
        for name in (row.a, row.b):
            per_stock[name] = per_stock.get(name, 0) + 1
        per_group[row.group] = per_group.get(row.group, 0) + 1
        candidates.loc[row.Index, "selected_rank"] = len(picked)
        if len(picked) == cfg.n_pairs:
            break
    return candidates, candidates.loc[picked].reset_index(drop=True)


def pair_zscores(selected: pd.DataFrame, residuals: pd.DataFrame,
                 formation_start: pd.Timestamp, trade_days: pd.DatetimeIndex) -> pd.DataFrame:
    """Continue the cumulative residual origin through trading, with frozen scale."""
    if selected.empty:
        return pd.DataFrame(index=trade_days)
    sub = residuals.loc[formation_start:trade_days[-1]]
    z = {}
    for row in selected.itertuples():
        cumulative = sub[[row.a, row.b]].fillna(0.0).cumsum()
        z[row.key] = (cumulative[row.a] - cumulative[row.b] - row.mu) / row.sd
    return pd.DataFrame(z).reindex(trade_days)


def doubled_rank(value: float, absolute_z: np.ndarray) -> int:
    return 1 + int((-absolute_z < value).sum() + (absolute_z < value).sum())


def generate_pair_signals(z: pd.DataFrame, decide: pd.Series | np.ndarray,
                          alive: pd.DataFrame, half_life: pd.Series,
                          config: BacktestConfig | None = None) -> SignalResult:
    """Pure, forward-only Nov12 signal rules, independent of trade accounting."""
    cfg = config or BacktestConfig()
    cfg.validate()
    keys = list(z.columns)
    decision = np.asarray(decide, dtype=bool)
    if len(decision) != len(z):
        raise ValueError("decide must match z rows")
    alive = alive.reindex(index=z.index, columns=keys).fillna(False)
    cur = dict.fromkeys(keys, 0.0)
    held = dict.fromkeys(keys, 0)
    out = np.zeros(z.shape, dtype=float)
    events: list[dict] = []
    forced: dict[pd.Timestamp, tuple[str, ...]] = {}
    for t, date in enumerate(z.index):
        zz, ok = z.loc[date], alive.loc[date]
        missing_close = []
        if cfg.rule == "buffer":
            for key in keys:
                if cur[key] and not bool(ok[key]):
                    events.append({"date": date, "pair": key, "event": "missing_exit", "side": cur[key]})
                    cur[key], held[key] = 0.0, 0
                    missing_close.append(key)
            if decision[t]:
                absolute = zz.abs().to_numpy()
                for key in keys:
                    if cur[key] and doubled_rank(cur[key] * zz[key], absolute) > 2 * cfg.buffer_k:
                        events.append({"date": date, "pair": key, "event": "rank_exit", "side": cur[key]})
                        cur[key] = 0.0
                ranks = zz.abs().rank(method="first", ascending=False)
                free = cfg.buffer_slots - sum(value != 0 for value in cur.values())
                for key in ranks[ranks <= cfg.buffer_slots].sort_values().index:
                    if free <= 0:
                        break
                    if not cur[key] and bool(ok[key]) and np.isfinite(zz[key]) and zz[key] != 0:
                        cur[key] = -float(np.sign(zz[key]))
                        events.append({"date": date, "pair": key, "event": "entry", "side": cur[key]})
                        free -= 1
        else:
            for key in keys:
                value = zz[key]
                if cur[key]:
                    held[key] += 1
                    timeout = max(10, int(np.ceil(2.0 * float(half_life[key]))))
                    reason = None
                    if not bool(ok[key]):
                        reason = "missing_exit"
                    elif decision[t]:
                        if abs(value) <= cfg.exit_z or np.sign(value) == cur[key]:
                            reason = "converged_exit"
                        elif abs(value) >= cfg.stop_z:
                            reason = "stop_exit"
                        elif held[key] >= timeout:
                            reason = "time_exit"
                    if reason is not None:
                        events.append({"date": date, "pair": key, "event": reason, "side": cur[key]})
                        if reason == "missing_exit":
                            missing_close.append(key)
                        cur[key], held[key] = 0.0, 0
                elif decision[t] and bool(ok[key]) and cfg.entry_z <= abs(value) < cfg.stop_z:
                    cur[key] = -float(np.sign(value))
                    held[key] = 0
                    events.append({"date": date, "pair": key, "event": "entry", "side": cur[key]})
        if missing_close:
            forced[pd.Timestamp(date)] = tuple(missing_close)
        out[t] = [cur[key] for key in keys]
    return SignalResult(pd.DataFrame(out, index=z.index, columns=keys),
                        pd.DataFrame(events, columns=["date", "pair", "event", "side"]), forced)


def _rate_frame(value: float | pd.Series | pd.DataFrame, index: pd.DatetimeIndex,
                columns: pd.Index) -> pd.DataFrame:
    if np.isscalar(value):
        return pd.DataFrame(float(value), index=index, columns=columns)
    if isinstance(value, pd.Series):
        return pd.DataFrame(np.tile(value.reindex(columns).to_numpy(), (len(index), 1)), index=index, columns=columns)
    return value.reindex(index=index, columns=columns)


def simulate_orders(returns: pd.DataFrame, decisions: Sequence[Decision], *,
                    slots: int, cost_bp: float | pd.Series | pd.DataFrame,
                    borrow_bp_pa: float | pd.Series | pd.DataFrame,
                    execution_lag: int = 1, borrow_day_count: float = 365.0,
                    liquidation_dates: Sequence[pd.Timestamp] = ()) -> LedgerResult:
    """Execute close-t decisions at close t+lag; positions earn only thereafter.

    Full rebalance orders use fixed per-pair slot budgets. Missing-data-only
    exits remove that pair and leave all other pair holdings drifting. Pair
    holdings are summed by stock before fees and borrow are assessed.
    """
    if execution_lag < 1 or slots < 1:
        raise ValueError("execution_lag and slots must be positive")
    ret = returns.astype(float).sort_index()
    if not ret.index.is_unique or not ret.columns.is_unique:
        raise ValueError("returns must have unique dates and stock ids")
    if (ret.to_numpy()[np.isfinite(ret.to_numpy())] < -1.0).any():
        raise ValueError("simple stock returns below -100% are invalid")
    index, cols = pd.DatetimeIndex(ret.index), ret.columns
    idx = {pd.Timestamp(d): i for i, d in enumerate(index)}
    cidx = {str(name): i for i, name in enumerate(cols)}
    costs = _rate_frame(cost_bp, index, cols).to_numpy(float)
    borrows = _rate_frame(borrow_bp_pa, index, cols).to_numpy(float)
    scheduled: dict[pd.Timestamp, list[Decision]] = {}
    for order in decisions:
        date = pd.Timestamp(order.date)
        if date not in idx:
            continue
        j = idx[date] + execution_lag
        if j >= len(index):
            continue
        execution = index[j]
        # No opening/refreshing a position at the predetermined closing auction.
        if order.window_end is not None and execution >= order.window_end:
            continue
        if not np.isfinite(order.scale) or order.scale < 0:
            raise ValueError("decision scale must be finite and nonnegative")
        scheduled.setdefault(execution, []).append(order)
    liquidations = {pd.Timestamp(d) for d in liquidation_dates}
    # pair key -> (stock-column a, stock-column b, current signed dollar values)
    holdings: dict[str, tuple[int, int, float, float]] = {}
    end_matrix = np.zeros(ret.shape)
    prior_matrix = np.zeros(ret.shape)
    trade_matrix = np.zeros(ret.shape)
    rows, events = [], []
    rr = ret.to_numpy()

    def aggregate() -> np.ndarray:
        vector = np.zeros(len(cols))
        for a, b, wa, wb in holdings.values():
            vector[a] += wa
            vector[b] += wb
        return vector

    last_scale = 0.0
    for i, date in enumerate(index):
        before = aggregate()
        prior_matrix[i] = before
        missing = ~np.isfinite(rr[i])
        daily_return = np.where(missing, 0.0, rr[i])
        gross = float(before @ daily_return)
        days = (date - index[i - 1]).days if i else 0
        short = np.maximum(-before, 0.0)
        if np.any((short > 0) & ~np.isfinite(borrows[i])):
            raise ValueError(f"Missing borrow assumption for held short on {date}")
        borrow = float(np.where(short > 0, short * borrows[i] / 1e4 * days / borrow_day_count, 0.0).sum())
        stale_exposure = float(np.abs(before[missing]).sum())
        holdings = {key: (a, b, wa * (1.0 + daily_return[a]), wb * (1.0 + daily_return[b]))
                    for key, (a, b, wa, wb) in holdings.items()}
        drifted = aggregate()
        action = False
        if date in liquidations:
            holdings.clear()
            last_scale = 0.0
            action = True
            events.append({"date": date, "decision_date": date, "event": "scheduled_window_liquidation"})
        else:
            for order in scheduled.get(date, []):
                action = True
                if order.kind == "rebalance":
                    holdings = {key: (cidx[target.a], cidx[target.b], target.side * order.scale / slots,
                                      -target.side * order.scale / slots)
                                for key, target in order.targets.items() if target.side != 0 and order.scale > 0}
                    last_scale = order.scale
                else:
                    for key in order.close_pairs:
                        holdings.pop(key, None)
                events.append({"date": date, "decision_date": order.date, "event": order.kind})
        ending = aggregate()
        trades = ending - drifted if action else np.zeros(len(cols))
        traded = np.abs(trades)
        if np.any((traded > 1e-14) & ~np.isfinite(costs[i])):
            raise ValueError(f"Missing trade-cost assumption for order on {date}")
        tcost = float(np.where(traded > 0, traded * costs[i] / 1e4, 0.0).sum())
        end_matrix[i], trade_matrix[i] = ending, trades
        rows.append({"date": date, "gross": gross, "tcost": tcost, "borrow": borrow,
                     "net": gross - tcost - borrow, "turnover": float(traded.sum()),
                     "one_way_turnover": float(traded.sum() / 2.0),
                     "gross_long": float(ending.clip(min=0).sum()),
                     "gross_short": float(-ending.clip(max=0).sum()),
                     "gross_exposure": float(np.abs(ending).sum()), "net_exposure": float(ending.sum()),
                     "start_gross_exposure": float(np.abs(before).sum()),
                     "start_long": float(before.clip(min=0).sum()),
                     "start_short": float(short.sum()), "open_pairs": len(holdings),
                     "calendar_days": days, "stale_held_gross": stale_exposure,
                     "stale_held_stock_count": int((missing & (np.abs(before) > 1e-14)).sum()),
                     "missing_return_stock_count": int(missing.sum()),
                     "executed_scale": last_scale})
    return LedgerResult(pd.DataFrame(rows).set_index("date"),
                        pd.DataFrame(end_matrix, index=index, columns=cols),
                        pd.DataFrame(prior_matrix, index=index, columns=cols),
                        pd.DataFrame(trade_matrix, index=index, columns=cols),
                        pd.DataFrame(events, columns=["date", "decision_date", "event"]))


def _universe_snapshot(universe: pd.DataFrame, date: pd.Timestamp) -> pd.DataFrame:
    available = universe[universe.date <= date]
    if available.empty:
        return available.copy()
    return available[available.date == available.date.max()].drop_duplicates("id", keep="last").copy()


def _leg_rates(snapshot: pd.DataFrame, ids: Sequence[str], formation: pd.Timestamp,
               config: BacktestConfig, half_spreads: pd.DataFrame | None) -> tuple[pd.Series, pd.Series]:
    snap = snapshot.set_index("id").reindex(ids)
    if "size" in snap:
        size = snap["size"].fillna("small_mid")
    elif "mcap_usd" in snap:
        size = pd.Series(np.where((pd.to_numeric(snap.mcap_usd, errors="coerce") >= 1e10).fillna(False),
                                  "large", "small_mid"), index=snap.index)
    else:
        raise ValueError("universe requires size or mcap_usd to assign transaction costs")
    half = size.map({"large": config.half_spread_large_bp, "small_mid": config.half_spread_small_mid_bp})
    impact = size.map({"large": config.impact_large_bp, "small_mid": config.impact_small_mid_bp})
    if half.isna().any() or impact.isna().any():
        raise ValueError("Unexpected stock size bucket")
    if half_spreads is not None:
        year = formation.year if formation.month == 12 else formation.year - 1
        table = half_spreads[half_spreads.year == year]
        if not table.empty:
            measured = table.set_index(["hc_group", "size"])["median_half_spread_bp"]
            observed = pd.Series({name: measured.get((snap.loc[name, "hc_group"], size[name]), np.nan)
                                  for name in ids})
            half = pd.Series(np.maximum(half, observed.reindex(half.index).fillna(half)), index=half.index)
    costs = half * config.spread_multiplier + impact
    borrows = pd.Series(config.borrow_bp_pa, index=ids, dtype=float)
    bio = snap.hc_group.eq("biotech")
    if config.borrow_biotech_bp_pa is not None:
        borrows.loc[bio] = config.borrow_biotech_bp_pa
    if config.borrow_other_bp_pa is not None:
        borrows.loc[~bio] = config.borrow_other_bp_pa
    return costs, borrows


def run_backtest(returns: pd.DataFrame, residuals: pd.DataFrame, universe: pd.DataFrame, *,
                 config: BacktestConfig | None = None,
                 formation_dates: Sequence[pd.Timestamp] | None = None,
                 shared_eligible_mask: pd.DataFrame | None = None,
                 decision_scale: pd.Series | None = None,
                 half_spreads: pd.DataFrame | None = None) -> BacktestResult:
    """Run one factor arm using a fully specified, outcome-independent rule.

    ``decision_scale`` is observed at decision close, never estimated here from
    a full test window. Caller must supply a lagged estimate and use the same
    rule across factor arms. Monthly universe labels are used strictly as-of;
    caller may normalize vendor month-end labels to their actual observation
    session before calling, with that mapping documented.
    """
    cfg = config or BacktestConfig()
    cfg.validate()
    ret = returns.copy().sort_index()
    resid = residuals.reindex(index=ret.index, columns=ret.columns).copy()
    if cfg.trade_end is not None:
        ret, resid = ret.loc[:cfg.trade_end], resid.loc[:cfg.trade_end]
    if not ret.index.is_unique or not ret.columns.is_unique:
        raise ValueError("inputs require unique rows and columns")
    u = universe.copy()
    u["date"] = pd.to_datetime(u["date"])
    u["id"] = u["id"].astype(str)
    if shared_eligible_mask is not None:
        resid = resid.where(shared_eligible_mask.reindex(index=resid.index, columns=resid.columns).fillna(False))
    index = pd.DatetimeIndex(ret.index)
    formations = (pd.DatetimeIndex(formation_dates).sort_values().unique()
                  if formation_dates is not None else semiannual_formations(index))
    formations = formations[(formations >= index[0]) & (formations < index[-1])]
    day_position = {date: i for i, date in enumerate(index)}
    seen = resid.notna().astype(int).rolling(cfg.missing_run, min_periods=1).max()
    all_stats, formation_rows, signal_logs = [], [], []
    orders: list[Decision] = []
    windows: list[tuple[pd.DatetimeIndex, pd.Series, pd.Series]] = []
    liquidations = []
    selected_union: set[str] = set()
    start = pd.Timestamp(cfg.trade_start) if cfg.trade_start else index[0]
    for j, date in enumerate(formations):
        if date not in day_position:
            raise ValueError(f"formation date {date} is not a supplied trading session")
        f1 = day_position[date]
        f0 = f1 - cfg.formation_days + 1
        if f0 < 0:
            continue
        # Six calendar months, clipped only at the fixed dataset endpoint.
        month_end = date.to_period("M") + 6
        end_candidates = index[(index > date) & (index.to_period("M") <= month_end)]
        if len(end_candidates) == 0:
            continue
        end = end_candidates[-1]
        days = index[(index > date) & (index <= end)]
        if days[-1] < start:
            continue
        window = resid.iloc[f0:f1 + 1]
        snapshot = _universe_snapshot(u, date)
        eligible = snapshot[snapshot.elig_core.fillna(False).astype(bool)].copy()
        valid = window.notna().sum()
        eligible = eligible[eligible.id.isin(valid[valid >= cfg.min_obs].index)]
        candidates, selected = select_pairs(window, eligible, cfg)
        candidates["formation_date"] = date
        all_stats.append(candidates)
        formation_rows.append({"formation_date": date, "formation_start": index[f0], "trading_start": days[0],
                               "trading_end": end, "eligible_names": len(eligible), "candidate_pairs": len(candidates),
                               "passing_pairs": int(candidates.passes.sum()) if len(candidates) else 0,
                               "selected_pairs": len(selected),
                               "distinct_stocks": len(set(selected.a) | set(selected.b)) if len(selected) else 0})
        liquidations.append(end)
        if selected.empty:
            continue
        ids = sorted(set(selected.a) | set(selected.b))
        selected_union.update(ids)
        costs, borrows = _leg_rates(snapshot, ids, date, cfg, half_spreads)
        windows.append((days, costs, borrows))
        z = pair_zscores(selected, resid, index[f0], days)
        alive = pd.DataFrame({row.key: (seen[row.a].loc[days] > 0) & (seen[row.b].loc[days] > 0)
                              for row in selected.itertuples()}, index=days)
        decide = weekly_decisions(days)
        signals = generate_pair_signals(z, decide, alive, selected.set_index("key").half_life, cfg)
        if not signals.events.empty:
            signals.events["formation_date"] = date
            signal_logs.append(signals.events)
        pair_info = selected.set_index("key")
        prefix = f"{date.date()}::"
        for decision_date in days:
            if decision_date < start or decision_date >= end:
                continue
            if bool(decide.loc[decision_date]):
                scale = 1.0 if decision_scale is None else float(decision_scale.get(decision_date, np.nan))
                if not np.isfinite(scale):
                    # An unavailable lagged risk estimate means no funded overlay.
                    scale = 0.0
                targets = {}
                for key, side in signals.positions.loc[decision_date].items():
                    if side:
                        targets[prefix + key] = PairTarget(str(pair_info.at[key, "a"]), str(pair_info.at[key, "b"]), float(side))
                orders.append(Decision(decision_date, targets, "rebalance", (), scale, end))
            elif decision_date in signals.forced_closures:
                close = tuple(prefix + key for key in signals.forced_closures[decision_date])
                orders.append(Decision(decision_date, {}, "forced_exit", close, 1.0, end))
    trade_days = index[index >= start]
    if len(trade_days) == 0:
        raise ValueError("No trading days in requested range")
    names = sorted(selected_union)
    # Non-held names may have zero assumptions; all actual orders must have explicit rates.
    cost_matrix = pd.DataFrame(0.0, index=trade_days, columns=names)
    borrow_matrix = pd.DataFrame(0.0, index=trade_days, columns=names)
    for days, costs, borrows in windows:
        ds = days.intersection(trade_days)
        cost_matrix.loc[ds, costs.index] = costs.to_numpy()
        borrow_matrix.loc[ds, borrows.index] = borrows.to_numpy()
    ledger = simulate_orders(ret.reindex(index=trade_days, columns=names), orders, slots=cfg.slots,
                             cost_bp=cost_matrix, borrow_bp_pa=borrow_matrix,
                             execution_lag=cfg.execution_lag, borrow_day_count=cfg.borrow_day_count,
                             liquidation_dates=liquidations)
    return BacktestResult(**ledger.__dict__, pair_stats=pd.concat(all_stats, ignore_index=True) if all_stats else pd.DataFrame(),
                          formations=pd.DataFrame(formation_rows),
                          signal_events=pd.concat(signal_logs, ignore_index=True) if signal_logs else pd.DataFrame())
