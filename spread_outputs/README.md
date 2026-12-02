# FF5 Candidate Spread Data

This package contains calculated candidate spreads for the 2002–2014 development period, using the saved US FF5 residual panel from `qmim_hc_snapshot_2026-10-28`. Formation history begins in 2001. The 2015–2025 evaluation period is excluded.

The package contains exactly three files:

| File | Contents |
|---|---|
| `spreads.parquet` | Daily residual inputs, cumulative paths, spread values and validity flags. |
| `pair_definitions.csv` | Securities, industry, dates, spread coefficient, formation statistics and coverage flags for each pair/batch. |
| `README.md` | Calculation rules, column definitions, reading example and limitations. |

There are 2,739 distinct candidate pairs across 26 formation batches, producing 19,706 pair/batch combinations and 7,438,720 daily records. Of these records, 4,191,336 have valid cumulative spreads. These are candidate pairs, not selected trading positions.

## Calculation

### Residual input

Use the existing `derived/processed/residual_ff5_daily.parquet`. Residuals are decimal daily factor-adjusted returns; do not divide by 100 or subtract RF again.

The source residual calculation estimates an intercept-inclusive FF5 regression over the preceding 252 panel rows, requiring at least 126 valid observations. Slopes are shrunk 30% toward the contemporaneous reference-pool mean, retaining the original 756 security columns. Day t uses estimates through the previous panel row:

```text
beta_used[i,t-1] = 0.7 * beta[i,t-1] + 0.3 * reference_mean_beta[t-1]
u[i,t] = stock_total_return[i,t] - RF[t] - beta_used[i,t-1]' * FF5[t]
```

Alpha is estimated but not subtracted from u. These are factor-adjusted returns, not guaranteed zero-mean or exactly factor-neutral residuals after shrinkage.

### Candidates and dates

1. Form batches at the final US FF5 observation of June and December, from December 2001 through June 2014.
2. Use the most recent `elig_core` membership observed on or before formation. Use the source GICS industry labels; exclude Unclassified.
3. Enumerate all distinct pairs within each industry. Do not select candidates using correlation, stationarity tests, later coverage or profitability.
4. The formation period is the preceding 12 calendar months, capped at the last 252 US FF5 sessions, requiring at least 240 scheduled sessions.
5. Follow-through covers the next six calendar months, ending in June or December. Formation windows overlap; follow-through windows do not.

### Spread

For each pair/batch, use a shared formation-period origin. Set both cumulative paths to zero immediately before the first included session:

```text
cum_A[t] = sum of u_A from the shared origin through t
cum_B[t] = sum of u_B from the shared origin through t
spread[t] = cum_A[t] - cum_B[t]
```

The coefficient h is fixed at 1. A and B are ordered by security ID, not by prior performance. Continue the same cumulative paths into follow-through. Reset at the next formation batch. Do not concatenate cumulative levels from different batches.

The spread is a difference of cumulative arithmetic factor-adjusted returns. It is not a dollar-price difference, compounded investment value or realized strategy return. The fixed coefficient and window conventions specify this calculation version; they still need agreement before a formal strategy test.

### Formation statistics

For complete formation paths, calculate the mean and sample standard deviation (`ddof=1`) of formation-period spread levels. These statistics use only formation observations and remain fixed for any subsequent follow-through calculations. No z-scores or trading signals are included.

## Missing data and validity

Missing observations are not replaced with observable zero returns. If either leg is missing on a scheduled session, both cumulative paths and the spread are NaN from that session through batch end. They do not restart when later daily inputs become available.

- `daily_inputs_valid`: both residual inputs are finite on this date.
- `spread_valid`: both cumulative paths are uninterrupted from the shared origin through this date.
- `formation_path_complete`: every scheduled formation observation has both inputs.
- `formation_usable_for_screening`: the formation path is complete, has at least 240 common observations and has a positive finite sample standard deviation. This is a data-quality condition, not a stationarity or investment test.

`daily_inputs_valid=True` does not guarantee `spread_valid=True`. Do not drop missing sessions and continue accumulation, or use future follow-through completeness to choose pairs.

## Columns

### spreads.parquet

| Column | Meaning |
|---|---|
| `date` | US FF5 session date. |
| `formation_id` | String identifier for the formation batch, formatted YYYYMMDD. |
| `pair_id` | Stable pair identifier, A followed by B. |
| `phase` | `formation` or `follow_through`. |
| `u_A`, `u_B` | Saved daily factor-adjusted returns of the two legs. |
| `cum_A`, `cum_B` | Cumulative arithmetic residual paths within this batch. |
| `spread` | `cum_A - cum_B`. |
| `daily_inputs_valid` | Both current residual inputs exist. |
| `spread_valid` | Cumulative paths remain complete through this date. |

### pair_definitions.csv

Join to the daily table using both `formation_id` and `pair_id`. The combination is unique in this table.

| Columns | Meaning |
|---|---|
| `id_A`, `id_B`, `name_A`, `name_B` | Security identifiers and names. |
| `industry`, `model`, `h` | Source industry label, FF5 model and fixed coefficient 1. |
| `formation_date`, `eligibility_asof` | Batch decision date and source eligibility observation date. |
| `formation_start`, `formation_end` | Included formation sessions. |
| `follow_start`, `follow_end` | Follow-through session bounds. |
| `n_formation_sessions`, `n_common_formation` | Scheduled formation observations and observations with both residuals. |
| `formation_path_complete`, `formation_usable_for_screening` | Formation data-quality flags, defined above. |
| `formation_mu`, `formation_sigma` | Formation mean and sample standard deviation; missing for incomplete formation paths. |
| `first_missing_date`, `n_valid_follow_spread` | Retrospective coverage diagnostics. Do not use future values of these fields for formation-time selection. |
| `identity_check_status`, `classification_status` | Source security-qualification and classification limitations. |
| `selection_status`, `config_version` | Candidate-only status and calculation version. |

## Read in Python

Requires pandas and pyarrow. Run from the directory containing the three extracted files:

```python
from pathlib import Path
import pandas as pd

folder = Path('.')
# Read only the requested pair/batch instead of loading the entire daily table.
one = pd.read_parquet(
    folder / 'spreads.parquet',
    filters=[('formation_id', '==', '20081231'),
             ('pair_id', '==', 'MRK__PFE')],
).sort_values('date').copy()
definitions = pd.read_csv(
    folder / 'pair_definitions.csv',
    dtype={'formation_id': str},
)

# A is MRK and B is PFE in this example.
parameters = definitions.loc[
    (definitions['formation_id'] == '20081231') &
    (definitions['pair_id'] == 'MRK__PFE')
].iloc[0]

# This checks data usability, not whether the pair should be traded.
if parameters['formation_usable_for_screening']:
    one['z'] = (
        (one['spread'] - parameters['formation_mu'])
        / parameters['formation_sigma']
    )
    one.loc[one['phase'] != 'follow_through', 'z'] = float('nan')
```

## Verification and remaining limits

Every daily record was rechecked against the saved residual inputs, cumulative arithmetic and missing-path rule. Every pair/batch was checked against source eligibility, industry membership, session dates, security names and formation statistics. This verifies output construction, not the completeness of the original inputs.

Known source-calendar gaps remain: empty US holiday rows in raw prices cause some reopening-day returns to be missing. These inputs require correction and dependent residual/spread rebuilding before final backtesting. Genuine price-history gaps also remain; this package does not silently fill either kind.

The source pool is an approximate US candidate pool. Issuer domicile/security type is not fully verified, and industry classifications are current/proxy rather than fully historical point-in-time. Candidate eligibility is therefore not a guarantee of a historically investable universe or borrow availability.

Pair selection, mean-reversion testing, signal rules, execution, actual leg sizing, transaction costs, financing and portfolio returns are outside these outputs. The healthcare/industry-factor extension is not included. The original snapshot was not modified.
