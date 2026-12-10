import math

import numpy as np
import pandas as pd
import pytest

from alquiler.model import (ASSUMPTIONS, bootstrap_renters, by_size_table, check_combinations,
                            combinations, income_benchmarks, median_household, options_table,
                            prepare_households, real_change, real_index_growth, renter_gap,
                            required_income, requirement_table, share_sensitivity,
                            unit_for_size, uprate_factor, uprate_sensitivity, weighted_quantile,
                            weighted_share, worker_incomes, years_of_rent_fall, years_to_close)


def test_required_income_is_rent_over_share():
    assert required_income(300, 0.30) == pytest.approx(1000)
    assert required_income(800_094) == pytest.approx(800_094 / ASSUMPTIONS["max_rent_share"])
    with pytest.raises(ValueError):
        required_income(100, 0)


def test_weighted_quantile_matches_unweighted_and_respects_weights():
    x = [1, 2, 3, 4, 5]
    assert weighted_quantile(x, [1] * 5, 0.5) == 3
    # Heavy weight on 5 pulls the median to 5.
    assert weighted_quantile(x, [1, 1, 1, 1, 10], 0.5) == 5
    # Zero weights are ignored.
    assert weighted_quantile([1, 100], [1, 0], 0.5) == 1
    with pytest.raises(ValueError):
        weighted_quantile([1], [0], 0.5)


def test_weighted_share():
    assert weighted_share([True, False], [3, 1]) == pytest.approx(0.75)


def test_years_to_close():
    assert years_to_close(100, 100, 0.02) == 0
    assert years_to_close(120, 100, 0.02) == 0
    assert years_to_close(100, 121, 0.10) == pytest.approx(2.0)
    assert math.isinf(years_to_close(100, 121, 0.02, r=0.02))
    assert math.isinf(years_to_close(0, 121, 0.02))


def test_unit_for_size():
    assert unit_for_size(1) == "1 room"
    assert unit_for_size(2) == "2 rooms"
    assert unit_for_size(3) == "3 rooms"
    assert unit_for_size(7) == "3 rooms"


def test_uprate_factor_uses_quarter_averages():
    idx = pd.period_range("2026-04", "2026-09", freq="M")
    cpi = pd.Series([100, 100, 100, 110, 110, 110], index=idx, dtype=float)
    assert uprate_factor(cpi, "2026Q2", "2026Q3") == pytest.approx(1.10)
    with pytest.raises(ValueError):
        uprate_factor(cpi, "2026Q2", "2026Q4")


def test_uprate_factor_from_income_months():
    # EPH incomes refer to the month before the interview: base March-May, not April-June.
    idx = pd.period_range("2026-03", "2026-09", freq="M")
    cpi = pd.Series([90, 100, 110, 120, 132, 132, 132], index=idx, dtype=float)
    assert uprate_factor(cpi, ("2026-03", "2026-05"), "2026Q3") == pytest.approx(1.32)
    assert uprate_factor(cpi, "2026Q2", "2026Q3") == pytest.approx(1.20)
    with pytest.raises(ValueError):
        uprate_factor(cpi, ("2026-02", "2026-04"), "2026Q3")


def test_uprate_factor_partial_target_quarter():
    idx = pd.period_range("2026-03", "2026-08", freq="M")
    wages = pd.Series([100, 100, 100, 110, 120, 130], index=idx, dtype=float)
    f, used = uprate_factor(wages, ("2026-03", "2026-05"), "2026Q3", allow_partial=True)
    assert f == pytest.approx(1.25)
    assert [str(m) for m in used] == ["2026-07", "2026-08"]
    with pytest.raises(ValueError):
        uprate_factor(wages, ("2026-03", "2026-05"), "2026Q3")


def test_real_change_and_wage_growth():
    idx = pd.period_range("2025-07", "2026-09", freq="M")
    cpi = pd.Series(np.where(idx < pd.Period("2026-07", "M"), 100.0, 125.0), index=idx)
    r, infl = real_change(0.30, cpi, "2026Q3")
    assert infl == pytest.approx(0.25)
    assert r == pytest.approx(1.30 / 1.25 - 1)
    wages = cpi * np.linspace(1, 1.12, len(cpi))
    g, start, end = real_index_growth(wages, cpi, 12)
    assert g == pytest.approx(1.12 / (1 + 0.12 * 2 / 14) - 1)
    assert (start, end) == ("2025-09", "2026-09")


def test_years_of_rent_fall():
    assert years_of_rent_fall(100, 120, -0.05) == 0
    assert years_of_rent_fall(100, 81, -0.10) == pytest.approx(2.0)
    assert math.isinf(years_of_rent_fall(100, 81, 0.01))


def _hh():
    return pd.DataFrame({"ITF": [1000, 2000, 0, 5000, 3000],
                         "IX_TOT": [1, 2, 3, 2, 1],
                         "II7": [3, 3, 3, 1, 3],
                         "PONDIH": [1, 1, 1, 1, 0]})


def _rents():
    return pd.DataFrame({"1 room": [500.0, 450.0, np.nan], "2 rooms": [800.0, 700.0, 650.0],
                         "3 rooms": [1200.0, 1100.0, 1000.0]},
                        index=["City total", "Comuna 1", "Comuna 8"])


def _city():
    return pd.Series({"1 room": 300.0, "2 rooms": 600.0, "3 rooms": 900.0})


def test_prepare_households_takes_share_argument():
    d = prepare_households(_hh(), 1.0, _city(), share=0.6)
    assert d["required"].tolist() == [500, 1000, 1500, 1000]
    assert ASSUMPTIONS["max_rent_share"] == 0.30  # not changed


def test_worker_incomes_zero_income_rule():
    w = pd.DataFrame({"P21": [100, 0, -9, 50], "PONDIIO": [1, 2, 3, 0]})
    inc, wt = worker_incomes(w, 2.0)
    assert inc.tolist() == [200, 0] and wt.tolist() == [1, 2]
    ASSUMPTIONS["keep_zero_income_workers"] = False
    try:
        inc, _ = worker_incomes(w, 2.0)
        assert inc.tolist() == [200]
    finally:
        ASSUMPTIONS["keep_zero_income_workers"] = True


def test_requirement_table_and_benchmarks():
    d = prepare_households(_hh(), 1.0, _city())
    t = requirement_table(_city(), d, np.array([1000.0, 3000.0]), np.array([1.0, 3.0]))
    row = t.set_index("unit").loc["2 rooms"]
    assert row["required_income"] == pytest.approx(2000)
    # Households with weight: incomes 1000, 2000, 0, 5000 -> two of four reach 2000.
    assert row["share_all_households_reaching"] == pytest.approx(0.5)
    # Renters: 1000, 2000, 0 -> one of three.
    assert row["share_renter_households_reaching"] == pytest.approx(1 / 3)
    assert row["share_workers_main_job_reaching"] == pytest.approx(0.75)
    b = income_benchmarks(d, np.array([1000.0, 3000.0]), np.array([1.0, 3.0]))
    assert b["median_renter_household_income"] == 1000
    assert b["median_main_job_income"] == 3000


def test_share_sensitivity_uses_each_threshold():
    d = prepare_households(_hh(), 1.0, _city())
    s = share_sensitivity(_city(), d).set_index("max_rent_share")
    assert s.loc[0.30, "required_income_reference_unit"] == pytest.approx(2000)
    assert s.loc[0.25, "required_income_reference_unit"] == pytest.approx(2400)
    # At 40%: 1-person 1000 >= 300/0.4=750 yes; 2-person 2000 >= 1500 yes; 0 income no.
    assert s.loc[0.40, "share_renters_meeting_rule"] == pytest.approx(2 / 3)


def test_by_size_and_median_household():
    hh = pd.DataFrame({"ITF": [1000, 2000, 3000, 4000], "IX_TOT": [1, 2, 4, 1],
                       "II7": [3, 3, 3, 3], "PONDIH": [1, 1, 5, 1]})
    d = prepare_households(hh, 1.0, _city())
    t = by_size_table(d, _city()).set_index("members")
    assert t.loc["3 or more", "unit"] == "3 rooms"
    assert t.loc["3 or more", "monthly_gap_at_median"] == pytest.approx(0)
    assert t.loc["1", "median_income"] == 1000  # lower weighted median of 1000 and 4000
    assert t.loc["1", "monthly_gap_at_median"] == pytest.approx(0)
    assert median_household(d)["IX_TOT"] == 4


def test_uprate_sensitivity_moves_with_factor():
    u = uprate_sensitivity(_hh(), {"low": 1.0, "high": 2.0}, _city()).set_index("uprating")
    assert u.loc["high", "median_renter_income"] == 2 * u.loc["low", "median_renter_income"]
    assert u.loc["high", "share_renters_reaching_reference_unit"] >= \
        u.loc["low", "share_renters_reaching_reference_unit"]


def test_bootstrap_is_reproducible_and_brackets_point_estimate():
    rng = np.random.default_rng(0)
    hh = pd.DataFrame({"ITF": rng.integers(500, 5000, 80), "IX_TOT": rng.integers(1, 5, 80),
                       "II7": 3, "PONDIH": rng.integers(1, 10, 80)})
    d = prepare_households(hh, 1.0, _city())
    a = bootstrap_renters(d, _city(), draws=200, seed=1)
    b = bootstrap_renters(d, _city(), draws=200, seed=1)
    pd.testing.assert_frame_equal(a, b)
    point = weighted_quantile(d["income"], d["PONDIH"], 0.5)
    lo, hi = a.loc["median_renter_income", ["low", "high"]]
    assert lo <= point <= hi and lo < hi


def test_options_table():
    o = options_table(_rents(), "2 rooms", 2000.0, 1000.0, {"g": 0.10}, -0.10).set_index("option")
    assert len(o) == 5
    higher = o.filter(like="Higher", axis=0).iloc[0]
    assert higher["requirement"] == "income +33% in real terms"  # 800/0.3 = 2667
    lower = o.filter(like="Lower", axis=0).iloc[0]
    assert lower["requirement"] == "rents -25% in real terms"  # 600/800
    assert "2.7 years" in lower["detail"]  # log(0.75)/log(0.9)
    assert "Cheaper area (Comuna 8, lowest 2 rooms rent)" in o.index
    assert "Smaller unit (1 room, city average)" in o.index
    sub = o.filter(like="subsidy", axis=0).iloc[0]
    assert sub["requirement"] == "200 a month for this household"
    # The smallest unit has no "smaller unit" option.
    assert len(options_table(_rents(), "1 room", 1000.0, 0.0, {"g": 0.1}, -0.1)) == 4


def test_combinations_values():
    c = combinations(_rents(), "2 rooms", 2000.0, 0.02, -0.03)
    assert c["combination"].str.contains("Comuna 8").any()
    # B: cheapest comuna for 2 rooms (650 > 600 = 30% of income), then the same trends.
    b = c.loc[1]
    assert b["rent"] == pytest.approx(650 * 0.97 ** b["years"])
    assert 0 < b["years"] < c.loc[0, "years"]
    assert c.loc[2, "subsidy"] == pytest.approx(200)  # C: 800 - 0.3 * 2000
    # A: rents and incomes move until rent is exactly 30% of income.
    a = c.loc[0]
    assert a["rent"] == pytest.approx(800 * 0.97 ** a["years"])
    assert a["rent"] / a["income"] == pytest.approx(0.30)


def test_check_combinations_raises_on_open_gap():
    bad = pd.DataFrame({"combination": ["x"], "remaining_monthly_gap": [5.0],
                        "burden_after_subsidy": [0.31]})
    with pytest.raises(AssertionError):
        check_combinations(bad)


def test_prepare_households_and_renter_gap():
    rents = pd.Series({"1 room": 300.0, "2 rooms": 600.0, "3 rooms": 900.0})
    d = prepare_households(_hh(), 1.0, rents)
    assert len(d) == 4  # zero income weight dropped
    assert d["affordable"].tolist() == [True, True, False, True]
    assert np.isinf(d.loc[2, "burden"])
    g = renter_gap(d)
    assert g["renter_households"] == 3
    assert g["share_meeting_rule"] == pytest.approx(2 / 3)
    # Only the zero-income 3-person household is short: full 900 a month.
    assert g["annual_gap_pesos"] == pytest.approx(900 * 12)
    assert g["avg_monthly_gap_per_short_household"] == pytest.approx(900)
