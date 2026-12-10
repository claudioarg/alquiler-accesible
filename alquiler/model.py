"""Requirement calculations. Every assumption lives in ASSUMPTIONS.

Functions that depend on the affordability threshold take a `share` argument; when it is None
they use ASSUMPTIONS["max_rent_share"]. Nothing here changes ASSUMPTIONS at run time.
"""
import math

import numpy as np
import pandas as pd

ASSUMPTIONS = {
    # Affordability rule: rent may take at most this share of household income.
    "max_rent_share": 0.30,
    # Other thresholds shown in the sensitivity table.
    "share_sensitivity": [0.25, 0.30, 0.35, 0.40],
    # Unit a household "needs" by number of members (5 or more also map to 3 rooms,
    # which understates their need).
    "unit_by_size": {1: "1 room", 2: "2 rooms"},  # 3 or more members -> "3 rooms"
    "unit_large": "3 rooms",
    # Reference unit for the headline and the options: the most listed size (41.8% of
    # listings in the 3rd quarter of 2026, IDECBA table C.1).
    "reference_unit": "2 rooms",
    # Options and combinations are run for each renter size group (1 member: 1 room,
    # 2 members: 2 rooms, 3 or more: 3 rooms) at the group's weighted median income.
    # The EPH asks about income received in the month before the interview, so 2nd-quarter
    # interviews (April-June 2026) measure incomes of March-May 2026.
    "eph_income_months": ("2026-03", "2026-05"),
    # Employed workers with zero main-job income and a positive weight are kept (they are part
    # of the employed population); P21 == -9 (no answer) already has weight 0 in the EPH.
    "keep_zero_income_workers": True,
    # Combinations: number of years for which growth paths are applied in combination D.
    "combo_years": 3,
    # Contract lengths used to turn the stock subsidy cost into "new contracts in one year".
    # Illustrative: the Civil Code default for housing leases is 2 years; 3 years was the
    # minimum under the 2020 rental law. One year's flow = stock / contract length.
    "contract_years": [2, 3],
    # Bootstrap of the renter-household sample (fixed seed so results reproduce).
    "bootstrap_draws": 2000,
    "bootstrap_seed": 2026,
    # Uprating sensitivity: multiply the main factor by these values to show how the 2-room
    # share moves (EPH incomes heap at round values just below the 2-room requirement).
    "uprate_sensitivity_multipliers": [0.98, 0.99, 1.0, 1.01, 1.02],
    # CABA budget, total current and capital spending for 2026, Ley 6929 art. 1 (original
    # text, sanctioned 27 Nov 2025; later amended by Ley 6947). Pesos, nominal 2026.
    "caba_budget_2026": 17_341_466_875_159,
}


# ---------------------------------------------------------------- helpers
def _share(share):
    share = ASSUMPTIONS["max_rent_share"] if share is None else share
    if not 0 < share <= 1:
        raise ValueError("share must be in (0, 1]")
    return share


def weighted_quantile(x, w, q):
    """Weighted quantile (lower inverse of the weighted CDF). Ignores zero weights."""
    x = np.asarray(x, dtype=float)
    w = np.asarray(w, dtype=float)
    keep = w > 0
    x, w = x[keep], w[keep]
    if len(x) == 0:
        raise ValueError("no observations with positive weight")
    order = np.argsort(x, kind="stable")
    x, w = x[order], w[order]
    cw = np.cumsum(w) / w.sum()
    return float(x[np.searchsorted(cw, q, side="left")])


def weighted_share(mask, w):
    w = np.asarray(w, dtype=float)
    return float(w[np.asarray(mask)].sum() / w.sum())


def required_income(rent, share=None):
    """Monthly household income at which `rent` equals `share` of income."""
    return rent / _share(share)


def years_to_close(income, target, g, r=0.0):
    """Years of real income growth g (rents growing r in real terms) until income >= target."""
    if income >= target:
        return 0.0
    if income <= 0:
        return math.inf
    if g <= r:
        return math.inf
    return math.log(target / income) / math.log((1 + g) / (1 + r))


def years_of_rent_fall(rent, target_rent, r):
    """Years of real rent change r (negative = fall) until rent <= target_rent."""
    if rent <= target_rent:
        return 0.0
    if r >= 0:
        return math.inf
    return math.log(target_rent / rent) / math.log(1 + r)


def _months_avg(series, months, allow_partial=False):
    missing = [m for m in months if m not in series.index]
    if missing and not (allow_partial and len(missing) < len(months)):
        raise ValueError(f"series missing for {missing}")
    present = [m for m in months if m in series.index]
    return float(series.loc[present].mean()), present


def quarter_months(q):
    p = pd.Period(q, freq="Q")
    return list(pd.period_range(p.asfreq("M", "start"), p.asfreq("M", "end"), freq="M"))


def month_range(first, last):
    return list(pd.period_range(first, last, freq="M"))


def uprate_factor(index, from_months, to_quarter, allow_partial=False):
    """Ratio of the average index over to_quarter to its average over from_months.

    from_months: a quarter string ('2026Q2') or a (first, last) month tuple.
    allow_partial: use the months of to_quarter that are available (for wage series that
    lag); returns (factor, months used) in that case.
    """
    if isinstance(from_months, str):
        base_months = quarter_months(from_months)
    else:
        base_months = month_range(*from_months)
    base, _ = _months_avg(index, base_months)
    target, used = _months_avg(index, quarter_months(to_quarter), allow_partial)
    if allow_partial:
        return target / base, used
    return target / base


def real_change(nominal_change, cpi, quarter, years_back=1):
    """Real change of a nominal change over the same window, deflated by quarterly CPI."""
    prev = str(pd.Period(quarter, freq="Q") - 4 * years_back)
    inflation = uprate_factor(cpi, prev, quarter) - 1
    return (1 + nominal_change) / (1 + inflation) - 1, inflation


def real_index_growth(index, cpi, months=12):
    """Annualised real growth of `index` over the last `months` months where both exist."""
    real = (index / cpi).dropna()
    if len(real) <= months:
        raise ValueError("series too short")
    return float((real.iloc[-1] / real.iloc[-1 - months]) ** (12 / months) - 1), \
        str(real.index[-1 - months]), str(real.index[-1])


def unit_for_size(n):
    return ASSUMPTIONS["unit_by_size"].get(int(n), ASSUMPTIONS["unit_large"])


# ---------------------------------------------------------------- households and workers
def prepare_households(hh, factor, city_rents, share=None):
    """CABA households with valid income weight, incomes in rent-quarter pesos."""
    share = _share(share)
    d = hh[hh["PONDIH"] > 0].copy()
    d["income"] = d["ITF"].astype(float) * factor
    d["renter"] = d["II7"] == 3
    d["unit"] = d["IX_TOT"].map(unit_for_size)
    d["rent"] = d["unit"].map(city_rents)
    d["required"] = d["rent"] / share
    d["burden"] = np.where(d["income"] > 0, d["rent"] / d["income"].where(d["income"] > 0),
                           np.inf)
    d["affordable"] = d["income"] >= d["required"]
    d["gap"] = (d["rent"] - share * d["income"]).clip(lower=0)
    return d


def worker_incomes(workers, factor):
    """Main-job income (rent-quarter pesos) and weights of employed workers.

    Keeps rows with a positive weight PONDIIO; zero incomes are kept or dropped according to
    ASSUMPTIONS["keep_zero_income_workers"]. Negative codes (-9, no answer) are always dropped.
    """
    w = workers[workers["PONDIIO"] > 0]
    keep = w["P21"] >= 0 if ASSUMPTIONS["keep_zero_income_workers"] else w["P21"] > 0
    w = w[keep]
    return (w["P21"].astype(float) * factor).values, w["PONDIIO"].astype(float).values


def requirement_table(city_rents, households, workers_income, workers_w, share=None):
    """For each unit: rent, required income, and how many households/workers reach it."""
    renters = households[households["renter"]]
    rows = []
    for unit in city_rents.index:
        req = required_income(city_rents[unit], share)
        rows.append({
            "unit": unit,
            "avg_listed_rent": city_rents[unit],
            "required_income": req,
            "share_all_households_reaching": weighted_share(households["income"] >= req,
                                                            households["PONDIH"]),
            "share_renter_households_reaching": weighted_share(renters["income"] >= req,
                                                               renters["PONDIH"]),
            "share_workers_main_job_reaching": weighted_share(workers_income >= req, workers_w),
        })
    return pd.DataFrame(rows)


def income_benchmarks(households, workers_income, workers_w):
    renters = households[households["renter"]]
    return {
        "median_household_income": weighted_quantile(households["income"],
                                                     households["PONDIH"], 0.5),
        "median_renter_household_income": weighted_quantile(renters["income"],
                                                            renters["PONDIH"], 0.5),
        "p75_renter_household_income": weighted_quantile(renters["income"],
                                                         renters["PONDIH"], 0.75),
        "median_main_job_income": weighted_quantile(workers_income, workers_w, 0.5),
    }


def median_household(households, renters_only=True):
    """Row of the household at the weighted median income (renters by default)."""
    d = households[households["renter"]] if renters_only else households
    d = d.sort_values("income", kind="stable")
    cw = np.cumsum(d["PONDIH"].values) / d["PONDIH"].sum()
    return d.iloc[int(np.searchsorted(cw, 0.5, side="left"))]


def renter_gap(households):
    """Size-matched unit at the city average listed rent, for every renter household.

    Uses the gap column from prepare_households (which applied the threshold).
    """
    r = households[households["renter"]]
    w = r["PONDIH"]
    short = r["gap"] > 0
    annual_cost = float((r["gap"] * w).sum() * 12)
    return {
        "renter_households": float(w.sum()),
        "renter_households_sample": int(len(r)),
        "share_meeting_rule": weighted_share(~short, w),
        "households_short": float(w[short].sum()),
        "median_burden": weighted_quantile(r["burden"], w, 0.5),
        "annual_gap_pesos": annual_cost,
        "avg_monthly_gap_per_short_household": float((r["gap"] * w).sum() / w[short].sum())
        if short.any() else 0.0,
        "annual_gap_share_of_all_household_income": annual_cost
        / float((households["income"] * households["PONDIH"]).sum() * 12),
    }


def by_size_table(households, city_rents, share=None):
    """Renter households by size group: median income, matched unit, burden at the median."""
    share = _share(share)
    r = households[households["renter"]]
    groups = {1: r["IX_TOT"] == 1, 2: r["IX_TOT"] == 2, 3: r["IX_TOT"] >= 3}
    rows = []
    for size, mask in groups.items():
        g = r[mask]
        unit = unit_for_size(size)
        med = weighted_quantile(g["income"], g["PONDIH"], 0.5)
        rent = float(city_rents[unit])
        rows.append({"members": "3 or more" if size == 3 else str(size), "unit": unit,
                     "sample": int(len(g)), "households": float(g["PONDIH"].sum()),
                     "median_income": med, "rent": rent, "burden_at_median": rent / med,
                     "share_meeting_rule": weighted_share(g["gap"] <= 0, g["PONDIH"]),
                     "monthly_gap_at_median": max(rent - share * med, 0.0)})
    return pd.DataFrame(rows)


def share_sensitivity(city_rents, households):
    rows = []
    renters = households[households["renter"]]
    for s in ASSUMPTIONS["share_sensitivity"]:
        req = renters["rent"] / s
        rows.append({"max_rent_share": s,
                     "required_income_reference_unit": required_income(
                         city_rents[ASSUMPTIONS["reference_unit"]], s),
                     "share_renters_meeting_rule": weighted_share(renters["income"] >= req,
                                                                  renters["PONDIH"])})
    return pd.DataFrame(rows)


def uprate_sensitivity(hh, factors, city_rents, share=None):
    """Headline renter results under different uprating factors ({label: factor})."""
    unit = ASSUMPTIONS["reference_unit"]
    req = required_income(city_rents[unit], share)
    rows = []
    for label, f in factors.items():
        d = prepare_households(hh, f, city_rents, share)
        r = d[d["renter"]]
        rows.append({"uprating": label, "factor": f,
                     "median_renter_income": weighted_quantile(r["income"], r["PONDIH"], 0.5),
                     "share_renters_reaching_reference_unit":
                         weighted_share(r["income"] >= req, r["PONDIH"]),
                     "share_renters_meeting_rule": weighted_share(r["gap"] <= 0, r["PONDIH"]),
                     "annual_gap_pesos": float((r["gap"] * r["PONDIH"]).sum() * 12)})
    return pd.DataFrame(rows)


def bootstrap_renters(households, city_rents, draws=None, seed=None, share=None):
    """Bootstrap the renter-household sample (rows resampled with replacement, weights kept).

    Returns a DataFrame with the 2.5%, 50% and 97.5% percentiles of: median renter income,
    share of renters reaching each unit's requirement,
    share meeting the size-matched rule, the annual gap and the median income of each size
    group (1, 2, 3 or more members). Simple random resampling ignores
    the EPH's clustered design, so the intervals are, if anything, too narrow.
    Size groups: 1, 2 and 3 or more members.
    """
    draws = ASSUMPTIONS["bootstrap_draws"] if draws is None else draws
    seed = ASSUMPTIONS["bootstrap_seed"] if seed is None else seed
    r = households[households["renter"]]
    inc, w, gap = r["income"].values, r["PONDIH"].values.astype(float), r["gap"].values
    size = np.minimum(r["IX_TOT"].values, 3)
    reqs = {u: required_income(city_rents[u], share) for u in city_rents.index}
    rng = np.random.default_rng(seed)
    out = []
    n = len(r)
    for _ in range(draws):
        i = rng.integers(0, n, n)
        ii, ww = inc[i], w[i]
        row = {"median_renter_income": weighted_quantile(ii, ww, 0.5),
               "share_meeting_rule": weighted_share(gap[i] <= 0, ww),
               "annual_gap_pesos": float((gap[i] * ww).sum() * 12)}
        for k in (1, 2, 3):
            s = size[i] == k
            row[f"median_income_{k}{'+' if k == 3 else ''}_members"] = (
                weighted_quantile(ii[s], ww[s], 0.5) if s.any() else np.nan)
        for u, req in reqs.items():
            row[f"share_reaching_{u.replace(' ', '_')}"] = weighted_share(ii >= req, ww)
        out.append(row)
    b = pd.DataFrame(out)
    return b.quantile([0.025, 0.5, 0.975]).T.rename(
        columns={0.025: "low", 0.5: "mid", 0.975: "high"})


# ---------------------------------------------------------------- options and combinations
def options_table(rents, unit, income, gap_annual_total, income_growth, rent_change,
                  share=None):
    """Ways to close the gap for a household with `income` renting `unit` at the city average.

    income_growth: {label: real annual growth} for the income paths.
    rent_change: observed real annual change of listed rents.
    """
    share = _share(share)
    smaller = rents.columns[list(rents.columns).index(unit) - 1] \
        if list(rents.columns).index(unit) > 0 else None
    rent = rents.loc["City total", unit]
    req = required_income(rent, share)
    by_comuna = rents.drop(index="City total")[unit].dropna()
    cheapest = by_comuna.idxmin()

    def yrs(x):
        return "never" if math.isinf(x) else f"{x:.1f} years"

    rows = [
        {"option": "Higher income (any source: wages, second earner, transfers)",
         "requirement": f"income +{req / income - 1:.0%} in real terms",
         "detail": "; ".join(f"{yrs(years_to_close(income, req, g))} at {label} ({g:+.1%} a year)"
                             for label, g in income_growth.items())},
        {"option": "Lower listed rents (more supply, slower rent growth)",
         "requirement": f"rents -{1 - share * income / rent:.0%} in real terms",
         "detail": f"{yrs(years_of_rent_fall(rent, share * income, rent_change))} at the "
                   f"observed real change of {rent_change:+.1%} a year"},
        {"option": f"Cheaper area ({cheapest}, lowest {unit} rent)",
         "requirement": f"rent {by_comuna[cheapest]:,.0f}, burden "
                        f"{by_comuna[cheapest] / income:.0%}",
         "detail": f"required income {required_income(by_comuna[cheapest], share):,.0f}"},
    ]
    if smaller is not None:
        r_small = rents.loc["City total", smaller]
        rows.append({"option": f"Smaller unit ({smaller}, city average)",
                     "requirement": f"rent {r_small:,.0f}, burden {r_small / income:.0%}",
                     "detail": f"required income {required_income(r_small, share):,.0f}"})
    rows.append({"option": f"Rent subsidy (transfer covering rent above {share:.0%} of income)",
                 "requirement": f"{max(rent - share * income, 0):,.0f} a month for this household",
                 "detail": f"all renter households, size-matched units: "
                           f"{gap_annual_total:,.0f} a year"})
    return pd.DataFrame(rows)


def check_combinations(df, share=None, tol=1e-6):
    """Raise if any combination leaves rent above the threshold after the subsidy."""
    share = _share(share)
    bad = df[(df["remaining_monthly_gap"] > tol) | (df["burden_after_subsidy"] > share + tol)]
    if len(bad):
        raise AssertionError(f"combinations do not close the gap: {bad['combination'].tolist()}")
    return df


def combinations(rents, unit, income, g, rent_change, share=None):
    """Paths for a household with `income` renting `unit` that end at most `share` of income.

    g: real income growth a year (observed); rent_change: real change of rents a year
    (observed, negative = fall).
    """
    share = _share(share)
    n = ASSUMPTIONS["combo_years"]
    rent = rents.loc["City total", unit]
    by_comuna = rents.drop(index="City total")[unit].dropna()
    cheap_name, cheap = by_comuna.idxmin(), by_comuna.min()
    rows = []

    def row(name, new_rent, new_income, years, subsidy=0.0):
        gap = max(new_rent - share * new_income - subsidy, 0.0)
        rows.append({"combination": name, "rent": new_rent, "income": new_income,
                     "subsidy": subsidy, "years": years,
                     "burden_after_subsidy": (new_rent - subsidy) / new_income,
                     "remaining_monthly_gap": gap})

    # A: observed real income growth and observed real rent change together.
    yrs_a = years_to_close(income, required_income(rent, share), g, rent_change)
    if math.isinf(yrs_a):
        raise ValueError("combination A never closes with these growth rates")
    row(f"A. Income grows {g:+.1%} and rents change {rent_change:+.1%} a year (real, observed)",
        rent * (1 + rent_change) ** yrs_a, income * (1 + g) ** yrs_a, yrs_a)
    # B: move to the cheapest comuna, then the same trends.
    yrs_b = years_to_close(income, required_income(cheap, share), g, rent_change)
    row(f"B. Move to {cheap_name} (cheapest for {unit}), then the same trends",
        cheap * (1 + rent_change) ** yrs_b, income * (1 + g) ** yrs_b, yrs_b)
    # C: subsidy today, nothing else.
    row("C. Subsidy covers the rest today", rent, income, 0.0,
        subsidy=max(rent - share * income, 0.0))
    # D: n years of the observed trends, subsidy covers any remainder.
    inc_d, rent_d = income * (1 + g) ** n, rent * (1 + rent_change) ** n
    row(f"D. {n} years of the same trends, subsidy for the rest", rent_d, inc_d, float(n),
        subsidy=max(rent_d - share * inc_d, 0.0))
    return check_combinations(pd.DataFrame(rows), share)
