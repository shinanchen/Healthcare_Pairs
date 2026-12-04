# Haoran Zhuang — FF5+2 Healthcare Pairs Extension

**GitHub-ready contribution package · 4 December 2026**

This package contains Haoran's Extension code, frozen data snapshots, saved
results, and the two final slides aligned with the updated group deck
`HF_Presentation_Healthcare_Pairs_Pitch (3).pptx`. The personal reflection is submitted separately and is not included in the shared repository.

中文交接说明：`docs/HANDOFF_CN.md`。

## Scope and main finding

The research question is whether healthcare-relative and industry-relative
factors improve a matched FF5 pairs experiment. This is the calendar-corrected
November 12 **K=10 absolute-z rank-buffer** comparison. It is distinct from the
team's current **signed 5+5** headline backtest. FF7 in filenames means FF5+2.
The specification has not been changed to match the later presentation.

The corrected follow-up covers **2 January 2019–30 September 2026 (1,947
sessions)**. Annual net P&L / fixed capital is **3.0610% for FF5** and **8.0953%
for FF5+2**. The paired annual difference is **+5.0343 percentage points**, with
conditional 95% stationary-bootstrap interval **[-5.9571, +15.9699] pp**.
The interval includes zero: the higher point estimate does not establish
superiority. These are arithmetic P&L statistics, not compounded returns.
Primary net includes trading and stock-borrow costs; financing is separate.

Sources: `results/calendar_corrected/summary.csv` and `paired_comparisons.csv`.
The audited calendar repair added 27,837 missing cells on 91 sessions, changed
no observed return, and reversed the raw comparison from -5.58 to +5.03 pp/year.
Both sets of summary results and the main paired daily P&L series are preserved. Development results remain negative in both models;
FF5+2's follow-up net P&L is concentrated in biotech. The follow-up had already
been examined and is not a new holdout.

## File guide

| Location | Purpose |
|---|---|
| `src/factor_model.py` | Relative factors, matched rolling fits, lagged coefficients and residuals |
| `src/backtest.py` | Pair formation, buffer/threshold rules, executed positions and cost ledger |
| `src/evaluation.py` | Performance, paired inference, risk sizing and conditional funding |
| `src/figures.py` | Research figures |
| `run_data_robustness.py` | Corrected final-experiment entry point |
| `run_extension.py` | Shared engine; direct execution reproduces the original raw-input experiment |
| `config.json`, `requirements.txt` | Frozen settings and pinned numerical/test dependencies |
| `inputs/` | Input snapshots, source manifests, adjusted closes and calendar flags |
| **`results/calendar_corrected/`** | **Final results supporting the PPT** |
| Other files directly under `results/` | Preserved raw-input summaries and primary paired daily P&L |
| `slides/Haoran_Extension_Submission.pptx` | Current editable main slide and appendix |
| `slides/Haoran_Extension_Submission.pdf` | Matching two-page preview |
| `slides/Speaker_Notes.md` | Notes extracted from the current PPTX |
| `docs/EXPERIMENT_PROTOCOL.md`, `docs/DATA_QUALITY.md` | Original protocol and calendar amendment |
| `docs/Extension_Report.pdf`, `docs/RESULTS_REPORT.md` | Existing technical background; optional reference, not a separately required paper |
| `tests/` | Existing 35 implementation tests |
| `verify_results.py` | Saved-output reconciliation and freeze-hash verification; compact and full modes |
| `validation/` | Scientific freeze records, historical receipts and current compact-package checks |
| `SUBMISSION_MANIFEST.json` | Current file sizes and SHA-256 hashes |

The relevant shared accounting code and the original November 12 worked
example are included because both factor arms need the same implementation.
This package contains only the Extension slides, not the complete team deck.

## Run the code

Open a terminal in this package's root folder. Python 3.12 and the pinned
requirements were used. Reading the PPT, report or CSVs does not
require running code.

Create an environment:

```bash
python -m venv .venv
```

Activate on macOS/Linux: `source .venv/bin/activate`.
In Windows PowerShell: `.\.venv\Scripts\Activate.ps1`.
Then:

```bash
python -m pip install -r requirements.txt
python -m pytest tests -q
python verify_results.py --compact
```

Installing dependencies may need internet access. Numerical calculations use
included snapshots and need no data API, login, live refresh or original team
repository. The verifier reconciles saved ledgers, summary numbers, slide
rounding, the calendar repair and both scientific freezes. Compact mode explicitly skips the residual-matrix checks because those large generated files are not included. For a basic check without a parquet reader, use `python verify_results.py --compact --hash-only-data`; this skips cell-level data checks but verifies the frozen data hashes.
It does not refit the models or regenerate the bootstrap interval.
To save an additional receipt: `python verify_results.py --compact --output local_checks.json`.

Reproduce the complete corrected experiment in a **new output folder**:

```bash
python run_data_robustness.py --stage run --output results_reproduced
```

This refits both factor models and runs the original 14-book experiment,
statistics and figures. Optional raw-input comparison:

```bash
python run_extension.py --output results_raw_reproduced
```

Always specify a new output folder to preserve the delivered results.
Keep the packaged folder structure: the corrected runner verifies frozen
files at their recorded relative paths, including the corrected return
snapshot under `results/calendar_corrected/`.

`prepare_inputs.py --repo ...` and `run_data_robustness.py --stage freeze` are
historical input-preparation utilities, not normal reproduction steps.
`reproduction/build_report.py` is optional; it additionally needs ReportLab
and DejaVu fonts. The existing report PDF is already included for reference.
No separate long research paper is required for the course submission.

## Presentation placement

In the 17-page final group deck based on the supplied `(3)` version, including
the cover:

- Own slide 1, **Extension: Do Healthcare Factors Help?**, is group **slide 10**,
  after Results and before Recommendation.
- Own slide 2, **Appendix: Extension Checks**, is group **slide 16**, after
  Risk by Year and before References.
- The old proposal on source slide 9 is removed.

The slides focus on the added factors, paired effect and uncertainty, with
Extension-specific controls in the appendix. The notes match this layout.

## GitHub upload and compact release

Upload the `haoran_extension/` folder, not this ZIP itself, to the team's private repository. Keep it separate from the shared root files. The code, configuration, input snapshots, two scientific freezes, retained numerical outputs and slides are byte-for-byte unchanged from the standalone delivery. The read-only verifier has compact-mode options; packaging changes do not change the research specification.

This compact edition keeps all input data required to rerun both models, the repaired return snapshot and flags, all 14 corrected daily ledgers and 28 summary rows, both sets of summary tables, the two original primary daily ledgers, selected corrected pairs for the primary arms, main figures, source records, tests, and the final two slides. Large generated residuals, candidate matrices, trade/position ledgers and other intermediate files are omitted; use the reproduction commands above to regenerate them. Optional report rebuilding may require a full regenerated output tree. The full standalone archive retains the omitted historical files. Personal reflection is separate.

After regenerating the corrected experiment, you can run the full saved-output verifier against the regenerated residuals without replacing the delivered results:

```bash
python verify_results.py --residual-dir results_reproduced/models
```

The historical receipts `validation/tests_submission.txt` and `validation/submission_numeric_checks.json` describe the earlier full package, not a fresh full backtest. See `validation/github_package_checks.json` for checks performed on this compact release. `SUBMISSION_MANIFEST.json` lists the current package files and SHA-256 values; `validation/omitted_generated_files.txt` records removals. The two scientific freeze records are unchanged.

Input snapshots retain their source terms. Only share them with authorized course-project collaborators where the data licenses permit; do not publish restricted commercial data publicly. If any data cannot be redistributed, coordinate lawful access with the team instead of uploading it.
