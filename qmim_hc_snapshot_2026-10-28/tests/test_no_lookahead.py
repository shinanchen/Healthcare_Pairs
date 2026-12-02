"""No look-ahead: truncating or perturbing rows dated after a cut must not change outputs on or before it.

Pattern from ``~/Downloads/delta-one-monitor/tests/test_research.py`` (prefix + future-perturbation check).
Every later model stage (residuals, pair formation, signals, sizing) should add a case here.
"""

import numpy as np
import pandas as pd
import pytest

from qmim.universe.pit import asof, eligible

CUT = pd.Timestamp("2010-06-30")
DATES = pd.DatetimeIndex(pd.date_range("2008-01-31", "2012-12-31", freq="BME"))


@pytest.fixture(scope="module")
def panels():
    rng = np.random.default_rng(7)
    ids = [f"N{i:02d}" for i in range(30)]
    days = pd.bdate_range("2007-06-01", "2012-12-31")
    market = pd.DataFrame([(d, i) for d in days for i in ids], columns=["date", "id"])
    market["mcap_usd"] = np.exp(rng.normal(22, 1.2, len(market)))
    market["price"] = np.exp(rng.normal(3, 1.0, len(market)))
    mem = []
    for i in ids:
        for d in pd.date_range("2007-06-30", "2012-12-31", freq="QE"):
            mem.append((d, i, rng.choice(["352010", "352020", "351010"]), bool(rng.random() > 0.2)))
    members = pd.DataFrame(mem, columns=["date", "id", "industry", "in_index"])
    return members, market


def _upto(df):
    return df[df["asof_date"] <= CUT].reset_index(drop=True)


def test_prefix_truncation_invariance(panels):
    members, market = panels
    full = eligible(members, market, DATES)
    trunc = eligible(members[members["date"] <= CUT], market[market["date"] <= CUT], DATES)
    pd.testing.assert_frame_equal(_upto(full), _upto(trunc))


def test_future_perturbation_invariance(panels):
    members, market = panels
    full = eligible(members, market, DATES)
    rng = np.random.default_rng(1)
    m2, k2 = members.copy(), market.copy()
    fut_m, fut_k = m2["date"] > CUT, k2["date"] > CUT
    m2.loc[fut_m, "in_index"] = ~m2.loc[fut_m, "in_index"]
    m2.loc[fut_m, "industry"] = "999999"
    k2.loc[fut_k, "mcap_usd"] *= rng.lognormal(0, 1, fut_k.sum())
    k2.loc[fut_k, "price"] = 0.01
    pd.testing.assert_frame_equal(_upto(full), _upto(eligible(m2, k2, DATES)))
    assert not _upto(full).empty


def test_asof_uses_record_on_or_before_date():
    p = pd.DataFrame({"date": pd.to_datetime(["2010-01-01", "2010-03-01"]), "id": ["A", "A"], "v": [1, 2]})
    out = asof(p, pd.DatetimeIndex(["2010-02-27", "2010-03-01"]))
    assert list(out["v"]) == [1, 2]


def test_stale_market_data_excluded():
    members = pd.DataFrame({"date": pd.to_datetime(["2010-01-01"]), "id": ["A"], "industry": ["352020"],
                            "in_index": [True]})
    market = pd.DataFrame({"date": pd.to_datetime(["2010-01-04"]), "id": ["A"], "mcap_usd": [5e9], "price": [50.0]})
    out = eligible(members, market, pd.DatetimeIndex(["2010-01-05", "2010-03-31"]))
    assert list(out["asof_date"]) == [pd.Timestamp("2010-01-05")]
