#!/usr/bin/env python3
"""Reconcile preserved FF5+2 Extension outputs without rerunning the strategy.

Run this file from the released package root (its location, not the working
directory, determines the input paths). By default it only prints a summary.
Use --output PATH to also create a new JSON audit record. Existing files and
the preserved inputs/results cannot be overwritten by this utility.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(root: Path, *, compact: bool = False, hash_only_data: bool = False, residual_dir: Path | None = None) -> dict:
    corrected = root / "results/calendar_corrected"
    checks = []

    def check(name, flag, details=None):
        checks.append({"check": name, "passed": bool(flag), "details": details})

    def same(a, b, tolerance=2e-12):
        return bool(np.isclose(a, b, rtol=0, atol=tolerance))

    summary = pd.read_csv(corrected / "summary.csv")
    raw = pd.read_csv(root / "results/summary.csv")
    paired = pd.read_csv(corrected / "paired_comparisons.csv")
    books = {
        name: pd.read_csv(corrected / name / "daily.csv", parse_dates=["date"])
        .set_index("date")
        for name in summary.book.unique()
    }
    check("corrected output count", len(summary) == 28 and len(books) == 14)
    max_mean_error = max_vol_error = max_identity_error = 0.0
    for row in summary.itertuples():
        daily = books[row.book].loc[row.start : row.end]
        check(f"{row.book}/{row.period} count", len(daily) == row.n_days)
        mean = daily.net.mean() * 252
        vol = daily.net.std(ddof=1) * np.sqrt(252)
        max_mean_error = max(max_mean_error, abs(mean - row.net_ret_pa))
        max_vol_error = max(max_vol_error, abs(vol - row.net_vol_pa))
        check(
            f"{row.book}/{row.period} net statistics",
            same(mean, row.net_ret_pa)
            and same(vol, row.net_vol_pa)
            and same(mean / vol, row.net_sharpe),
        )
    for name, daily in books.items():
        error = (daily.gross - daily.tcost - daily.borrow - daily.net).abs().max()
        max_identity_error = max(max_identity_error, error)
        check(
            name + " daily accounting",
            error < 2e-12
            and (daily.tcost >= -1e-12).all()
            and (daily.borrow >= -1e-12).all()
            and abs(daily.gross_exposure.iloc[-1]) < 1e-12,
        )

    follow = {
        model: books[f"buffer_{model}_unit"].loc["2019-01-01":"2026-09-30"]
        for model in ("FF5", "FF7")
    }
    check("followup date match", follow["FF5"].index.equals(follow["FF7"].index))
    check(
        "followup horizon",
        len(follow["FF5"]) == 1947
        and follow["FF5"].index[0] == pd.Timestamp("2019-01-02")
        and follow["FF5"].index[-1] == pd.Timestamp("2026-09-30"),
    )
    delta = (follow["FF7"].net - follow["FF5"].net).mean() * 252
    comparison = paired.query(
        "rule=='buffer' and sizing=='unit' and period=='followup'"
    ).iloc[0]
    check("paired mean from daily ledger", same(delta, comparison.mean_diff_pa))
    check(
        "PPT headline rounding",
        round(delta * 100, 2) == 5.03
        and round(comparison.mean_diff_ci95_low * 100, 2) == -5.96
        and round(comparison.mean_diff_ci95_high * 100, 2) == 15.97,
    )
    check(
        "paired interval contains zero",
        comparison.mean_diff_ci95_low < 0 < comparison.mean_diff_ci95_high,
    )
    raw_follow = raw.query("period=='followup'").set_index("book")
    raw_delta = (
        raw_follow.loc["buffer_FF7_unit", "net_ret_pa"]
        - raw_follow.loc["buffer_FF5_unit", "net_ret_pa"]
    )
    check("raw sign reversal", round(raw_delta * 100, 2) == -5.58)
    expected = {
        "buffer_FF5_unit": 3.061,
        "buffer_FF7_unit": 8.095,
        "buffer_FF5_double_half_spread": 1.416,
        "buffer_FF7_double_half_spread": 6.392,
        "buffer_FF5_combined": 0.715,
        "buffer_FF7_combined": 4.830,
    }
    corrected_follow = summary.query("period=='followup'").set_index("book")
    for name, expected_mean in expected.items():
        check(
            name + " PPT mean",
            round(corrected_follow.loc[name, "net_ret_pa"] * 100, 3) == expected_mean,
        )
    attribution = pd.read_csv(corrected / "group_attribution_summary.csv")
    biotech = attribution.query(
        "model=='FF7' and period=='followup' and group=='biotech'"
    ).iloc[0].net_pa
    check("FF7 biotech contribution", round(biotech * 100, 2) == 6.09)
    for model in ("FF5", "FF7"):
        total = attribution.query("model==@model and period=='followup'").net_pa.sum()
        check(
            model + " contribution sum",
            same(total, corrected_follow.loc[f"buffer_{model}_unit", "net_ret_pa"]),
        )

    skipped = []
    residual_dir = residual_dir or corrected / "models"
    if compact and not all((residual_dir / f"residuals_{model}.parquet").is_file() for model in ("FF5", "FF7")):
        skipped.append("Matched residual columns, masks and cell count: regenerate residuals for full check.")
    elif hash_only_data:
        skipped.append("Residual parquet contents: hash-only-data mode.")
    else:
        residual5 = pd.read_parquet(residual_dir / "residuals_FF5.parquet")
        residual7 = pd.read_parquet(residual_dir / "residuals_FF7.parquet")
        check(
            "731 columns",
            len(residual5.columns) == 731 and residual5.columns.equals(residual7.columns),
        )
        check("matched residual masks", residual5.notna().equals(residual7.notna()))
        check("valid cells", int(residual5.notna().to_numpy().sum()) == 1962188)
    if hash_only_data:
        skipped.append("Return repair cell-level verification: hash-only-data mode; frozen data bytes still checked below.")
    else:
        original = pd.read_parquet(root / "inputs/returns.parquet")
        repaired = pd.read_parquet(corrected / "returns_repaired.parquet")
        flags = pd.read_parquet(corrected / "repair_flags.parquet")
        check(
            "repair original calendar/columns",
            original.index.equals(repaired.index) and original.columns.equals(repaired.columns),
        )
        observed = original.notna().to_numpy()
        check(
            "all observed returns preserved",
            np.array_equal(original.to_numpy()[observed], repaired.to_numpy()[observed]),
        )
        added = original.isna() & repaired.notna()
        check("repair mask equals added cells", added.equals(flags.astype(bool)))
        check(
            "repair counts",
            int(added.to_numpy().sum()) == 27837 and int(added.any(axis=1).sum()) == 91,
        )
    report_hashes = {
        "config.json": "f29c598598e8dc7bde2a29a569f57e8ad2cab880b5398cd1dfa7cf4cae06c9da",
        "inputs/manifest.json": "9813c2b96b53c80c936b92181d6dba728d8d1d1f9ac1dba546a7cb86d88066e8",
        "results/calendar_corrected/returns_repaired.parquet": "193314b3e9ba519aa7f7dcb081d324666d6dda9c5493b664617dd4d72a5ae605",
    }
    check("three report hashes", all(sha256(root / p) == v for p, v in report_hashes.items()))
    provenance = json.loads((corrected / "run_provenance.json").read_text(encoding="utf-8"))
    check(
        "run actual repaired hash",
        provenance["actual_return_input_sha256"] == sha256(corrected / "returns_repaired.parquet"),
    )
    check(
        "run code hashes",
        all(sha256(root / path) == value for path, value in provenance["code_sha256"].items()),
    )

    freeze_counts = {}
    for name in ("pre_results_freeze.json", "calendar_repair_freeze.json"):
        freeze = json.loads((root / "validation" / name).read_text(encoding="utf-8"))
        entries = freeze["sha256"]
        mismatches = []
        for relative, expected_hash in entries.items():
            path = (root / relative).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                mismatches.append({"path": relative, "reason": "missing or outside package"})
            elif sha256(path) != expected_hash:
                mismatches.append({"path": relative, "reason": "SHA-256 mismatch"})
        freeze_counts[name] = len(entries)
        check(name + " frozen entries", bool(entries) and not mismatches, mismatches)
    check(
        "corrected run references the calendar freeze",
        provenance["correction_freeze_sha256"]
        == sha256(root / "validation/calendar_repair_freeze.json"),
    )

    return {
        "passed": all(item["passed"] for item in checks),
        "checks": checks,
        "skipped_checks": skipped,
        "compact_mode": compact,
        "hash_only_data": hash_only_data,
        "fresh_checks": "Read-only saved-output reconciliation; no factor fit, backtest, or bootstrap rerun",
        "summary_rows_checked": len(summary),
        "daily_books_checked": len(books),
        "max_annual_net_mean_error": float(max_mean_error),
        "max_annual_net_vol_error": float(max_vol_error),
        "max_daily_accounting_error": float(max_identity_error),
        "followup_net_means_percent": {
            model: float(daily.net.mean() * 252 * 100) for model, daily in follow.items()
        },
        "followup_paired_delta_pp": float(delta * 100),
        "paired_95ci_pp": [
            float(comparison.mean_diff_ci95_low * 100),
            float(comparison.mean_diff_ci95_high * 100),
        ],
        "raw_paired_delta_pp": float(raw_delta * 100),
        "biotech_ff7_contribution_pp": float(biotech * 100),
        "frozen_entries_checked": freeze_counts,
        "archived_test_status": (
            "tests_final.txt records 35 passed; tests_data_repair.txt records 5 passed "
            "before amendment freeze; this utility does not rerun the test suite"
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path,
        help="Create a new JSON audit file at this path; existing files are never overwritten.",
    )
    parser.add_argument("--compact", action="store_true", help="Allow omission of reproducible residual matrices; verify all available saved results and frozen inputs.")
    parser.add_argument("--hash-only-data", action="store_true", help="Check parquet files by frozen hash rather than decoding them; for a basic check without pyarrow.")
    parser.add_argument("--residual-dir", type=Path, help="Read regenerated residuals from this models directory for full verification.")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    try:
        if args.output:
            destination = args.output.resolve()
            if any(destination.is_relative_to(root / folder) for folder in ("inputs", "results")):
                raise ValueError("Audit output must be outside the preserved inputs/ and results/ folders.")
            if destination.exists():
                raise FileExistsError(f"Refusing to overwrite existing file: {destination}")
        report = verify(root, compact=args.compact, hash_only_data=args.hash_only_data, residual_dir=args.residual_dir)
        summary = {key: value for key, value in report.items() if key != "checks"}
        summary["failed_checks"] = [item for item in report["checks"] if not item["passed"]]
        print(json.dumps(summary, indent=2, allow_nan=False))
        if args.output:
            with destination.open("x", encoding="utf-8") as stream:
                stream.write(json.dumps(report, indent=2, allow_nan=False) + "\n")
        return 0 if report["passed"] else 1
    except Exception as error:
        print(json.dumps({"passed": False, "error": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
