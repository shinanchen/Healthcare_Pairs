"""Meaningful causal/source checks for the source-calendar bug correction."""
import numpy as np
import pandas as pd
import pytest

from run_data_robustness import session_source_inputs, repair_calendar_returns


def example():
    dates = pd.to_datetime(["2024-01-12", "2024-01-16", "2024-01-17", "2024-01-18"])
    native_dates = pd.to_datetime(["2024-01-12", "2024-01-15", "2024-01-16", "2024-01-17", "2024-01-18"])
    native = pd.DataFrame({"A": [100., np.nan, 103., 104., 105.],
                           "B": [200., np.nan, 180., 190., 195.],
                           "DEAD": [50., np.nan, 55., 56., 57.]}, index=native_dates)
    master = pd.DataFrame({"id": ["A.N", "B.N", "DEAD.N"],
                           "yahoo": ["A", "B", "DEAD"], "status": ["active", "active", "inactive"]})
    returns = pd.DataFrame({"A.N": [.01, np.nan, 104 / 103 - 1, 105 / 104 - 1],
                            "B.N": [.02, np.nan, np.nan, 195 / 190 - 1],
                            "DEAD.N": [.03, np.nan, .01, .01]}, index=dates)
    px, flags, mapping = session_source_inputs(native, master, dates)
    return native, master, returns, px, flags, mapping


def test_repairs_adjacent_session_total_return_preserving_observed_and_other_sources():
    _, _, raw, px, flags, mapping = example()
    repaired, mask, diag = repair_calendar_returns(raw, px, flags)
    assert set(mapping.id) == {"A.N", "B.N"}
    assert repaired.iloc[1]["A.N"] == pytest.approx(.03)
    assert repaired.iloc[1]["B.N"] == pytest.approx(-.10)
    assert pd.isna(repaired.iloc[1]["DEAD.N"])
    assert pd.isna(repaired.iloc[2]["B.N"])  # Genuine session gap, no price-only fill.
    observed = raw.notna().to_numpy()
    np.testing.assert_array_equal(raw.to_numpy()[observed].view(np.uint64), repaired.to_numpy()[observed].view(np.uint64))
    assert diag["repaired_cells"] == 2
    assert int(mask.to_numpy().sum()) == 2


def test_no_future_return_or_price_availability_condition():
    native, master, raw, px, flags, _ = example()
    before, _, _ = repair_calendar_returns(raw, px, flags)
    changed_native = native.copy()
    changed_native.loc[raw.index[2]:, :] = np.nan
    changed_raw = raw.copy()
    changed_raw.loc[raw.index[2]:, :] = np.nan
    px2, flags2, _ = session_source_inputs(changed_native, master, raw.index)
    after, _, _ = repair_calendar_returns(changed_raw, px2, flags2)
    pd.testing.assert_frame_equal(before.iloc[:2], after.iloc[:2])


def test_requires_positive_finite_adjacent_prices_and_no_multisession_bridge():
    _, _, raw, px, flags, _ = example()
    px.loc[raw.index[0], "A.N"] = np.nan
    px.loc[raw.index[1], "B.N"] = -180.
    repaired, mask, _ = repair_calendar_returns(raw, px, flags)
    assert not mask.to_numpy().any()
    pd.testing.assert_frame_equal(repaired, raw)


def test_no_arbitrary_return_cap_or_previous_raw_return_requirement():
    _, _, raw, px, flags, _ = example()
    raw.loc[raw.index[0], "A.N"] = np.nan
    px.loc[raw.index[1], "A.N"] = 160.
    repaired, mask, diag = repair_calendar_returns(raw, px, flags)
    assert repaired.loc[raw.index[1], "A.N"] == pytest.approx(.60)
    assert mask.loc[raw.index[1], "A.N"]
    assert diag["repaired_cells_with_previous_raw_return_missing"] == 1


def test_source_flags_must_match_native_dates_and_calendar():
    _, _, raw, px, flags, _ = example()
    flags.loc[raw.index[1], "native_previous_outside_ff5"] = False
    with pytest.raises(ValueError, match="flags"):
        repair_calendar_returns(raw, px, flags)
