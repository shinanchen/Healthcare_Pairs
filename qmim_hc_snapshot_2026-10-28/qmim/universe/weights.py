"""Benchmark weights for the long-only variant: final weight = benchmark weight + pairs tilt, floored at 0, so a
name's underweight capacity is its benchmark weight.

Sources, in priority order:
1. MSCI World HC point-in-time constituent weights - NOT available with identifiers: LSEG returns the weights with
   blank RIC / name (licence masking; 114 names 2026, 127 names 2015-12-31); GS FactSet ETF holdings are 403 and
   stocks do not resolve to Marquee assets. The masked LSEG weights are still used for distribution statistics
   (``msci_weight_profile``), which is what bounds underweight capacity in aggregate.
2. Proxy used here: point-in-time float-unadjusted cap weights of the survivorship-aware US HC universe (core
   screen), month-end, from LSEG quarter-end market caps drifted with price. Validated by the return gap of the
   cap-weighted portfolio vs S&P 500 HC TR (outputs/data/benchmark_validation_monthly.csv).
3. AlphaSense A2 (top-40 MSCI World HC weights, latest) as a spot check once dropped into data/incoming/alphasense/.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from qmim import DATA

DISC = DATA / "raw_licensed" / "lseg" / "_discovery"


def cap_weights(panel: pd.DataFrame, screen: str = "core") -> pd.DataFrame:
    """Long frame (date, id, hc_group, mcap_usd, weight) of month-end cap weights among eligible names."""
    e = panel[panel[f"elig_{screen}"]][["date", "id", "hc_group", "mcap_usd"]].dropna(subset=["mcap_usd"]).copy()
    e["weight"] = e["mcap_usd"] / e.groupby("date")["mcap_usd"].transform("sum")
    return e.sort_values(["date", "weight"], ascending=[True, False]).reset_index(drop=True)


def profile(w: pd.DataFrame, thresholds=(0.001, 0.0025, 0.005, 0.01)) -> pd.DataFrame:
    """Per date: count, top-1 / top-10 weight, effective N (1/HHI) and the share of names whose benchmark weight
    is below each threshold (names that can barely be underweighted in the long-only variant)."""
    def one(g):
        x = g["weight"].sort_values(ascending=False).to_numpy()
        out = {"n": len(x), "top1_pct": 100 * x[0], "top10_pct": 100 * x[:10].sum(), "eff_n": 1 / np.sum(x ** 2)}
        for t in thresholds:
            out[f"share_names_w_lt_{t * 100:g}pct"] = float(np.mean(x < t))
        return pd.Series(out)
    return w.groupby("date").apply(one, include_groups=False)


def msci_weight_profile() -> pd.DataFrame:
    """Same statistics for the masked LSEG MSCI World HC weights (no identifiers)."""
    rows = {}
    for f, d in [("const_test_MIWO0HC00NUS_2015-12-31.parquet", "2015-12-31"),
                 ("const_test_dMIWO0HC00NUS_now.parquet", "2026-10-28")]:
        p = DISC / f
        if p.exists():
            x = pd.to_numeric(pd.read_parquet(p)["Weight percent"], errors="coerce").dropna() / 100
            rows[d] = pd.DataFrame({"date": pd.Timestamp(d), "weight": x / x.sum()})
    if not rows:
        return pd.DataFrame()
    return profile(pd.concat(rows.values()))


def long_only(bench_w: pd.Series, tilt: pd.Series) -> pd.Series:
    """Long-only weights: max(0, w_b + tilt), renormalised to 1. ``tilt`` sums to ~0 (pairs signal)."""
    w = (bench_w.add(tilt, fill_value=0.0)).clip(lower=0.0)
    return w / w.sum() if w.sum() > 0 else w


def underweight_capacity(bench_w: pd.Series, tilt: pd.Series) -> dict:
    """How much of the requested short-side tilt survives the w >= 0 floor."""
    want = (-tilt.clip(upper=0)).sum()
    got = np.minimum(-tilt.clip(upper=0), bench_w.reindex(tilt.index).fillna(0)).sum()
    return {"requested_underweight": float(want), "feasible_underweight": float(got),
            "fill_ratio": float(got / want) if want > 0 else np.nan}
