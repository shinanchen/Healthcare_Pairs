"""Reproduce the separately frozen correction of source-calendar return gaps.

Preparation (performed once before corrected-model fitting):
  python run_data_robustness.py --stage freeze --repo /path/to/Healthcare_Pairs-main
Run the complete unchanged experiment with the packaged corrected returns:
  python run_data_robustness.py --stage run --output results/calendar_corrected

The primary raw-input experiment and its freeze are preserved. This correction
was specified after inspecting that experiment. It is not a new holdout or an
additional parameter search. Original Yahoo dividend/split-adjusted closes are
used, never the previously proposed unadjusted-price proxy.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import json

import numpy as np
import pandas as pd

from run_extension import (
    ROOT, digest, save_json, log, verify_frozen_inputs, load_inputs,
    fit_factors, run_books, evaluate_books, make_figures,
)


FREEZE = ROOT / "validation/calendar_repair_freeze.json"
CANONICAL_OUT = ROOT / "results/calendar_corrected"


def session_source_inputs(
    native_adjusted_close: pd.DataFrame,
    master: pd.DataFrame,
    sessions: pd.DatetimeIndex,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Select exactly the original Yahoo-source names and preserve gap evidence.

    The original builder uses status == active and a Yahoo ticker present in
    the native panel. Source selection follows that rule without inferring a
    source from today's return availability. Only dates at/before the fixed
    endpoint enter the packaged inputs.
    """
    sessions = pd.DatetimeIndex(sessions)
    if not sessions.is_unique or not sessions.is_monotonic_increasing:
        raise ValueError("FF5 sessions must be unique and increasing")
    native = native_adjusted_close.loc[:sessions[-1]].copy()
    if not isinstance(native.index, pd.DatetimeIndex) or not native.index.is_unique or not native.index.is_monotonic_increasing:
        raise ValueError("Native adjusted closes require ordered unique dates")
    source = master.loc[
        master["status"].eq("active") & master["yahoo"].isin(native.columns),
        ["id", "yahoo", "status"],
    ].copy()
    if source["id"].duplicated().any() or source["yahoo"].duplicated().any():
        raise ValueError("Yahoo source mapping must be one-to-one")
    source = source.sort_values("id").reset_index(drop=True)
    rename = source.set_index("yahoo")["id"]
    selected = native.loc[:, rename.index].rename(columns=rename)
    adjusted = selected.reindex(sessions).astype(float)
    previous_native = pd.Series(native.index, index=native.index).shift(1).reindex(sessions)
    flags = pd.DataFrame({"native_previous_date": previous_native}, index=sessions)
    flags["native_previous_outside_ff5"] = previous_native.notna() & ~previous_native.isin(sessions)
    flags.index.name = "date"
    return adjusted, flags, source


def repair_calendar_returns(
    original: pd.DataFrame,
    adjusted_on_sessions: pd.DataFrame,
    calendar_flags: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Repair identifiable calendar omissions using only current/past prices.

    A cell must have an originally missing return, a native predecessor row
    strictly between the previous and current FF5 sessions but outside the FF5
    calendar, and positive finite adjusted closes at those two adjacent FF5
    sessions. The current/previous adjusted-close ratio minus one is the return.
    Existing observations are preserved exactly. Neither future availability
    nor a return-size cutoff is used; no missing price is filled.
    """
    if not isinstance(original.index, pd.DatetimeIndex) or not original.index.is_unique or not original.index.is_monotonic_increasing:
        raise ValueError("Original returns require ordered unique FF5 dates")
    if not original.columns.is_unique:
        raise ValueError("Original returns require unique security IDs")
    if not adjusted_on_sessions.index.equals(original.index) or not calendar_flags.index.equals(original.index):
        raise ValueError("Adjusted closes and flags must match the FF5 return calendar exactly")
    unknown = adjusted_on_sessions.columns.difference(original.columns)
    if len(unknown):
        raise ValueError(f"Adjusted-close IDs absent from original returns: {list(unknown)}")
    px = adjusted_on_sessions.reindex(columns=original.columns).astype(float)
    previous_px = px.shift(1)
    previous_session = pd.Series(original.index, index=original.index).shift(1)
    native_previous = pd.to_datetime(calendar_flags["native_previous_date"])
    expected_flag = native_previous.notna() & ~native_previous.isin(original.index)
    if not expected_flag.equals(calendar_flags["native_previous_outside_ff5"].astype(bool)):
        raise ValueError("Native calendar flags do not match their documented dates")
    gap_date = (expected_flag & native_previous.gt(previous_session)
                & native_previous.lt(pd.Series(original.index, index=original.index)))
    positive_endpoints = (np.isfinite(px) & np.isfinite(previous_px)
                          & px.gt(0) & previous_px.gt(0))
    mask = original.isna() & positive_endpoints & gap_date.to_numpy()[:, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        candidate = px.div(previous_px).sub(1.0)
    mask &= np.isfinite(candidate)
    corrected = original.mask(mask, candidate)
    observed = original.notna().to_numpy()
    if not np.array_equal(original.to_numpy()[observed], corrected.to_numpy()[observed]):
        raise AssertionError("An originally observed return changed")
    dates = mask.any(axis=1)
    counts = mask.sum(axis=1)
    repaired_values = candidate.to_numpy()[mask.to_numpy()]
    diagnostics = {
        "calendar_rows": len(original), "stock_columns": len(original.columns),
        "mapped_yahoo_columns": len(adjusted_on_sessions.columns),
        "original_missing_cells": int(original.isna().to_numpy().sum()),
        "repaired_cells": int(mask.to_numpy().sum()),
        "repaired_sessions": int(dates.sum()),
        "remaining_missing_cells": int(corrected.isna().to_numpy().sum()),
        "observed_cells_changed": 0,
        "first_repaired_date": str(original.index[dates][0].date()) if dates.any() else None,
        "last_repaired_date": str(original.index[dates][-1].date()) if dates.any() else None,
        "max_repaired_cells_per_session": int(counts.max()),
        "repaired_cells_with_previous_raw_return_missing": int((mask & original.shift(1).isna()).to_numpy().sum()),
        "minimum_repaired_return": float(repaired_values.min()) if len(repaired_values) else None,
        "maximum_repaired_return": float(repaired_values.max()) if len(repaired_values) else None,
        "return_formula": "adjusted_close(current FF5 session) / adjusted_close(previous FF5 session) - 1",
        "units": "decimal total returns inferred from source dividend/split-adjusted close",
        "future_conditions": False, "price_imputation": False, "return_size_cutoff": None,
    }
    for label, start, end in [("development", "2002-01-01", "2018-12-31"),
                              ("followup", "2019-01-01", "2026-09-30")]:
        part = mask.loc[start:end]
        diagnostics[label] = {"repaired_cells": int(part.to_numpy().sum()),
                              "repaired_sessions": int(part.any(axis=1).sum())}
    return corrected, mask, diagnostics


def prepare_and_freeze(repo: Path) -> None:
    """Write an additive source manifest and freeze before any corrected P&L."""
    if FREEZE.exists():
        raise FileExistsError("Correction already frozen; preserve that record and use --stage run")
    verify_frozen_inputs()
    data = load_inputs()
    if not data["returns"].index.equals(data["ff5"].index):
        raise AssertionError("Frozen raw returns do not exactly match the FF5 session calendar")
    source_path = repo / "qmim_hc_snapshot_2026-10-28/raw/public/yahoo/adj_close.parquet"
    native = pd.read_parquet(source_path)
    adjusted, flags, mapping = session_source_inputs(native, data["security_master"], data["ff5"].index)
    adjusted = adjusted.loc[:, adjusted.columns.intersection(data["returns"].columns)]
    corrected, mask, diagnostics = repair_calendar_returns(data["returns"], adjusted, flags)
    # Confirm that every proposed repair has a missing native predecessor price;
    # this directly demonstrates the original pct_change-before-calendar-filter bug.
    native_selected = native.loc[:data["returns"].index[-1], mapping.yahoo].rename(columns=mapping.set_index("yahoo").id)
    native_previous_px = native_selected.shift(1).reindex(index=mask.index, columns=mask.columns)
    unexplained = int((mask & native_previous_px.notna()).to_numpy().sum())
    if unexplained:
        raise AssertionError(f"{unexplained} repairs not explained by the source calendar omission")
    diagnostics["repaired_cells_with_observed_native_predecessor_close"] = unexplained
    CANONICAL_OUT.mkdir(parents=True, exist_ok=True)
    paths = {
        "adjusted": ROOT / "inputs/yahoo_adj_close_sessions.parquet",
        "flags": ROOT / "inputs/yahoo_calendar_flags.parquet",
        "mapping": ROOT / "inputs/yahoo_source_map.csv",
        "corrected_returns": CANONICAL_OUT / "returns_repaired.parquet",
        "repair_mask": CANONICAL_OUT / "repair_flags.parquet",
    }
    adjusted.to_parquet(paths["adjusted"], compression="zstd")
    flags.to_parquet(paths["flags"], compression="zstd")
    mapping.to_csv(paths["mapping"], index=False)
    corrected.to_parquet(paths["corrected_returns"], compression="zstd")
    mask.to_parquet(paths["repair_mask"], compression="zstd")
    pd.DataFrame({"repaired_cells": mask.sum(axis=1),
                  "original_observed_cells": data["returns"].notna().sum(axis=1),
                  "corrected_observed_cells": corrected.notna().sum(axis=1)})\
        .to_csv(CANONICAL_OUT / "repair_by_date.csv", index_label="date")
    save_json(CANONICAL_OUT / "repair_diagnostics.json", diagnostics)
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_label": "Supplied repository original Yahoo adjusted-close panel",
        "source_relative_path": "qmim_hc_snapshot_2026-10-28/raw/public/yahoo/adj_close.parquet",
        "source_sha256": digest(source_path),
        "original_input_manifest_sha256": digest(ROOT / "inputs/manifest.json"),
        "files": {key: {"path": str(path.relative_to(ROOT)), "sha256": digest(path)} for key, path in paths.items()},
        "native_predecessor_rule": "Immediately preceding original native row; never a future row",
    }
    manifest_path = ROOT / "inputs/calendar_repair_manifest.json"
    save_json(manifest_path, manifest)
    tracked = [
        ROOT / "config.json", ROOT / "docs/EXPERIMENT_PROTOCOL.md",
        ROOT / "run_extension.py", ROOT / "run_data_robustness.py",
        ROOT / "src/factor_model.py", ROOT / "src/backtest.py", ROOT / "src/evaluation.py",
        ROOT / "tests/test_data_repair.py", ROOT / "inputs/manifest.json", manifest_path,
        CANONICAL_OUT / "repair_diagnostics.json", *paths.values(),
    ]
    tracked.extend(ROOT / "inputs" / name for name in [
        "returns.parquet", "universe.parquet", "security_master.parquet", "ff5.parquet",
        "ind12.parquet", "ind49.parquet", "rates.parquet", "benchmarks.parquet", "futures.parquet"])
    freeze = {
        "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "stage": "After original raw-input results; before any corrected factor fit or P&L",
        "amendment": "Source-calendar bug correction; no strategy parameter or date changes",
        "prior_primary_results_seen": True,
        "previous_price_proxy_proposal": "Superseded before implementation/run when original adjusted closes were found",
        "source_selection": "Original builder rule: status active and Yahoo ticker present in native source",
        "trigger": "Missing original return; native predecessor is a non-FF5 row between adjacent FF5 sessions; finite positive adjacent session adjusted closes",
        "return_formula": diagnostics["return_formula"],
        "previous_raw_return_required": False,
        "reason_previous_raw_return_not_required": "Three identifiable calendar gaps have missing previous raw return but both required adjusted closes; no future data are needed",
        "future_availability_test": False, "price_fill": False, "return_size_cutoff": None,
        "preserve_observed_returns": True,
        "universe_policy": "Preserve original supplied universe/eligibility unchanged, as-of timing unchanged",
        "additional_factor_fits": 2,
        "books": ["buffer_FF5_unit", "buffer_FF7_unit", "threshold_FF5_unit", "threshold_FF7_unit",
                  "buffer_FF5_risk63", "buffer_FF7_risk63",
                  "buffer_FF5_delay_two_closes", "buffer_FF7_delay_two_closes",
                  "buffer_FF5_double_half_spread", "buffer_FF7_double_half_spread",
                  "buffer_FF5_hard_borrow", "buffer_FF7_hard_borrow", "buffer_FF5_combined", "buffer_FF7_combined"],
        "statistics": "Same original development/follow-up windows, paired bootstrap and settings; no tuning",
        "interpretation": "Lead corrected research result after audit amendment; raw frozen run retained; retrospective, not new holdout",
        "repaired_return_path": str(paths["corrected_returns"].relative_to(ROOT)),
        "repair_diagnostics": diagnostics,
        "sha256": {str(path.relative_to(ROOT)): digest(path) for path in tracked},
    }
    save_json(FREEZE, freeze)
    log(f"Correction frozen: {diagnostics['repaired_cells']:,} cells across {diagnostics['repaired_sessions']} sessions; no corrected model fitted")


def run_corrected(output: Path) -> None:
    verify_frozen_inputs()
    freeze = json.loads(FREEZE.read_text())
    for rel, expected in freeze["sha256"].items():
        if digest(ROOT / rel) != expected:
            raise RuntimeError(f"Supplemental frozen input/code changed: {rel}")
    data = load_inputs()
    repaired_path = ROOT / freeze["repaired_return_path"]
    data["returns"] = pd.read_parquet(repaired_path)
    cfg = json.loads((ROOT / "config.json").read_text())
    output.mkdir(parents=True, exist_ok=True)
    log("Running separately frozen source-calendar correction, original 14-book specification")
    fit_factors(data, cfg, output / "models")
    provenance_path = output / "models/residual_provenance.json"
    provenance = json.loads(provenance_path.read_text())
    provenance.update({"source_calendar_correction": True,
                       "correction_freeze_sha256": digest(FREEZE),
                       "actual_return_input_sha256": digest(repaired_path),
                       "actual_return_input_path": str(repaired_path.relative_to(ROOT))})
    save_json(provenance_path, provenance)
    run_books(data, cfg, output)
    evaluate_books(data, cfg, output)
    make_figures(output)
    run_provenance = json.loads((output / "run_provenance.json").read_text())
    run_provenance.update({"source_calendar_correction": True,
                           "correction_freeze_sha256": digest(FREEZE),
                           "actual_return_input_sha256": digest(repaired_path),
                           "actual_return_input_path": str(repaired_path.relative_to(ROOT)),
                           "runner_sha256": digest(ROOT / "run_extension.py"),
                           "correction_runner_sha256": digest(ROOT / "run_data_robustness.py"),
                           "completed_utc": datetime.now(timezone.utc).isoformat()})
    save_json(output / "run_provenance.json", run_provenance)
    log("Corrected 14-book experiment complete; original raw-input results preserved")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["freeze", "run"], required=True)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--output", type=Path, default=Path("results/calendar_corrected"))
    args = parser.parse_args()
    if args.stage == "freeze":
        if args.repo is None:
            parser.error("--repo is required for the one-time source preparation")
        prepare_and_freeze(args.repo)
    else:
        output = args.output if args.output.is_absolute() else ROOT / args.output
        run_corrected(output)


if __name__ == "__main__":
    main()
