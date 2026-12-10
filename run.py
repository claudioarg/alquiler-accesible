"""Rebuild every table and figure in results/.

Usage: python run.py [--download] [--share 0.30]
Downloads the raw files into data/ if they are missing (--download forces a fresh copy).
--share changes the affordability threshold for this run only; its tables go to
data/share_run/ and results/ is left untouched.
"""
import argparse
import json
import math
import warnings
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from alquiler import data
from alquiler.model import (ASSUMPTIONS, bootstrap_renters, by_size_table, combinations,
                            income_benchmarks, median_household, options_table,
                            prepare_households, real_change, real_index_growth, renter_gap,
                            requirement_table, share_sensitivity, uprate_factor,
                            uprate_sensitivity, worker_incomes)

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"


def _m(x):
    return f"{x:,.0f}"


def _warn_if_cpi_stale(cpi, today=None):
    """INDEC publishes month m's CPI in the middle of month m+1; warn if older than m-2."""
    today = pd.Period(today or date.today(), freq="M")
    if cpi.index[-1] < today - 2:
        warnings.warn(f"CPI file ends in {cpi.index[-1]}; a newer release is probably out. "
                      "Run `python run.py --download` to refresh it.")


def compute(share=None):
    """Run the whole analysis on the files in data/ and return every table and number."""
    share = ASSUMPTIONS["max_rent_share"] if share is None else share
    manifest = data.download()
    rents = data.load_rents()
    rent_yoy = data.load_rent_yoy()
    hh, workers = data.load_eph()
    cpi = data.load_cpi()
    wages = data.load_wages()
    _warn_if_cpi_stale(cpi)

    unit = ASSUMPTIONS["reference_unit"]
    city = rents.loc["City total"]
    income_months = ASSUMPTIONS["eph_income_months"]

    # Uprating: EPH incomes (March-May) to rent-quarter prices.
    factor = uprate_factor(cpi, income_months, data.RENT_QUARTER)
    factor_interview = uprate_factor(cpi, data.EPH_QUARTER, data.RENT_QUARTER)
    factor_wage, wage_months = uprate_factor(wages, income_months, data.RENT_QUARTER,
                                             allow_partial=True)

    households = prepare_households(hh, factor, city, share)
    w_inc, w_w = worker_incomes(workers, factor)

    req = requirement_table(city, households, w_inc, w_w, share)
    bench = income_benchmarks(households, w_inc, w_w)
    gap = renter_gap(households)
    sens = share_sensitivity(city, households)
    sizes = by_size_table(households, city, share)

    med = median_household(households)

    # Observed real trends.
    rent_real, cpi_yoy = real_change(float(rent_yoy[unit]), cpi, data.RENT_QUARTER)
    g12, g12_from, g12_to = real_index_growth(wages, cpi, 12)
    g36, g36_from, _ = real_index_growth(wages, cpi, 36)
    growth = {f"real wage growth {g12_from} to {g12_to}": g12,
              f"average real wage growth {g36_from} to {g12_to}": g36}

    # Options and combinations for each size group whose median household falls short.
    opts, combos = [], []
    for _, g in sizes[sizes["monthly_gap_at_median"] > 0].iterrows():
        label = f"{g['members']} member(s), {g['unit']}, median income {_m(g['median_income'])}"
        o = options_table(rents, g["unit"], g["median_income"], gap["annual_gap_pesos"],
                          growth, rent_real, share)
        c = combinations(rents, g["unit"], g["median_income"], g12, rent_real, share)
        o.insert(0, "group", label)
        c.insert(0, "group", label)
        opts.append(o)
        combos.append(c)
    opts, combos = pd.concat(opts, ignore_index=True), pd.concat(combos, ignore_index=True)

    up_factors = {f"CPI, {income_months[0]} to {income_months[1]} (main)": factor,
                  f"CPI, {data.EPH_QUARTER} interview months": factor_interview,
                  f"Wage index, {income_months[0]} to {income_months[1]} -> "
                  f"{wage_months[0]} to {wage_months[-1]}": factor_wage}
    for k in ASSUMPTIONS["uprate_sensitivity_multipliers"]:
        if k != 1.0:
            up_factors[f"CPI main x {k:.2f}"] = factor * k
    upsens = uprate_sensitivity(hh, up_factors, city, share)
    boot = bootstrap_renters(households, city, share=share)

    annual_gap = gap["annual_gap_pesos"]
    dl_dates = sorted(v["downloaded_at"][:10] for v in manifest.values())
    summary = {
        "downloaded_on": dl_dates[0] if dl_dates[0] == dl_dates[-1]
        else f"{dl_dates[0]} to {dl_dates[-1]}",
        "downloads": manifest,
        "rent_quarter": data.RENT_QUARTER, "eph_quarter": data.EPH_QUARTER,
        "eph_income_months": list(income_months),
        "cpi_last_month": str(cpi.index[-1]), "wage_index_last_month": str(wages.index[-1]),
        "uprate_factor_eph_to_rent_quarter": factor,
        "uprate_factor_interview_months": factor_interview,
        "uprate_factor_wage_index": factor_wage,
        "max_rent_share": share,
        "reference_unit": unit,
        "reference_rent": float(city[unit]),
        "reference_required_income": float(city[unit] / share),
        "caba_households_sample": int(len(households)),
        "workers_sample": int(len(w_inc)),
        **bench, **gap,
        "reference_income_gap_pct": float(city[unit] / share
                                          / bench["median_renter_household_income"] - 1),
        "median_renter_household_members": int(med["IX_TOT"]),
        "median_renter_household_burden_own_size": float(med["burden"]),
        "rent_yoy_nominal_reference_unit": float(rent_yoy[unit]),
        "cpi_yoy_rent_quarter": cpi_yoy,
        "rent_yoy_real_reference_unit": rent_real,
        "real_wage_growth_12m": g12, "real_wage_growth_36m_annual": g36,
        "annual_gap_share_of_caba_budget_2026": annual_gap / ASSUMPTIONS["caba_budget_2026"],
        **{f"annual_gap_new_contracts_one_year_{n}y": annual_gap / n
           for n in ASSUMPTIONS["contract_years"]},
        "bootstrap": boot.to_dict(orient="index"),
    }
    return dict(rents=rents, req=req, sens=sens, opts=opts, combos=combos, sizes=sizes,
                upsens=upsens, boot=boot, bench=bench, gap=gap, summary=summary,
                households=households, factor=factor, cpi=cpi)


def write_outputs(r, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    s = r["summary"]
    r["rents"].to_csv(out_dir / "rents_by_comuna.csv", float_format="%.0f")
    r["req"].to_csv(out_dir / "requirement.csv", index=False, float_format="%.4f")
    r["sens"].to_csv(out_dir / "share_sensitivity.csv", index=False, float_format="%.4f")
    r["opts"].to_csv(out_dir / "options.csv", index=False)
    r["combos"].to_csv(out_dir / "combinations.csv", index=False, float_format="%.4f")
    r["sizes"].to_csv(out_dir / "by_household_size.csv", index=False, float_format="%.4f")
    r["upsens"].to_csv(out_dir / "uprating_sensitivity.csv", index=False, float_format="%.4f")
    r["boot"].to_csv(out_dir / "bootstrap_intervals.csv", float_format="%.4f")
    (out_dir / "summary.json").write_text(json.dumps(s, indent=2))

    # Figure: income distribution of renter households vs required income per unit.
    req = r["req"]
    renters = r["households"][r["households"]["renter"]].sort_values("income")
    cdf = np.cumsum(renters["PONDIH"]) / renters["PONDIH"].sum()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.step(renters["income"] / 1e6, cdf * 100, where="post", color="#3b5b92",
            label=f"Renter households, CABA (EPH, n={len(renters)}, uprated)")
    for (_, row), c in zip(req.iterrows(), ["#8aa", "#c55", "#a63"]):
        ax.axvline(row["required_income"] / 1e6, color=c, ls="--",
                   label=f"Income needed, {row['unit']}: {row['required_income'] / 1e6:.2f} m")
    ax.set_xlim(0, max(10, req["required_income"].max() / 1e6 * 1.5))
    ax.set_xlabel(f"Monthly household income, millions of pesos ({data.RENT_QUARTER} prices)")
    ax.set_ylabel("% of renter households with lower income")
    ax.set_title(f"Income needed to rent at {s['max_rent_share']:.0%} of income vs renter "
                 "incomes, Buenos Aires City")
    ax.legend(fontsize=8, loc="lower right")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "income_vs_required.png", dpi=130)
    plt.close(fig)

    def fmt(x):
        return f"{x:,.3f}" if abs(x) < 1 else _m(x)

    boot = r["boot"].copy()
    lines = [
        f"Rents: IDECBA, {data.RENT_QUARTER}; incomes: EPH {data.EPH_QUARTER} (income months "
        f"{s['eph_income_months'][0]} to {s['eph_income_months'][1]}) uprated x"
        f"{r['factor']:.4f} (GBA CPI, last month {s['cpi_last_month']}).",
        f"Rule: rent <= {s['max_rent_share']:.0%} of household income.",
        f"Raw files downloaded on {s['downloaded_on']} (see data/manifest.json).",
        "",
        "Required income by unit (city average listed rent of used apartments):",
        r["req"].to_string(index=False, float_format=fmt),
        "",
        "Income benchmarks (pesos a month, rent-quarter prices):",
        *[f"  {k}: {_m(v)}" for k, v in r["bench"].items()],
        f"  weighted-median renter household: {s['median_renter_household_members']} member(s),"
        f" burden {s['median_renter_household_burden_own_size']:.1%} at its size-matched rent",
        "",
        f"Reference: {s['reference_unit']} at {_m(s['reference_rent'])}, needs "
        f"{_m(s['reference_required_income'])} ({s['reference_income_gap_pct']:+.1%} vs median "
        "renter household income)",
        "",
        "Renter households, size-matched unit at city average listed rent:",
        *[f"  {k}: {v:,.4f}" if abs(v) < 10 else f"  {k}: {_m(v)}" for k, v in r["gap"].items()],
        f"  annual_gap_share_of_caba_budget_2026: {s['annual_gap_share_of_caba_budget_2026']:.4f}",
        *[f"  annual_gap_new_contracts_one_year_{n}y: "
          f"{_m(s[f'annual_gap_new_contracts_one_year_{n}y'])}"
          for n in ASSUMPTIONS["contract_years"]],
        "",
        "Renter households by size (size-matched unit, city average listed rent):",
        r["sizes"].to_string(index=False, float_format=fmt),
        "",
        "Bootstrap, renter households (95% interval, "
        f"{ASSUMPTIONS['bootstrap_draws']} resamples):",
        boot.to_string(float_format=fmt),
        "",
        "Real trends:",
        f"  listed {s['reference_unit']} rent, year to {data.RENT_QUARTER}: nominal "
        f"{s['rent_yoy_nominal_reference_unit']:+.1%}, GBA CPI {s['cpi_yoy_rent_quarter']:+.1%}, "
        f"real {s['rent_yoy_real_reference_unit']:+.1%}",
        f"  real wage index growth: last 12 months {s['real_wage_growth_12m']:+.2%}; "
        f"last 36 months {s['real_wage_growth_36m_annual']:+.2%} a year",
        "",
        "Uprating sensitivity:",
        r["upsens"].to_string(index=False, float_format=lambda x: f"{x:,.4f}" if abs(x) < 10
                              else _m(x)),
        "",
        "Sensitivity to the threshold:",
        r["sens"].to_string(index=False, float_format=fmt),
        "",
        "Options (median renter household of each size group that falls short, "
        "size-matched unit):",
        r["opts"].to_string(index=False),
        "",
        "Combinations:",
        r["combos"].to_string(index=False,
                              float_format=lambda x: "inf" if math.isinf(x)
                              else f"{x:,.2f}" if x < 100 else _m(x)),
        "",
        "Rents by comuna:",
        r["rents"].to_string(float_format=_m),
    ]
    out = "\n".join(lines)
    (out_dir / "run_output.txt").write_text(out, encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--share", type=float, default=None)
    args = ap.parse_args()
    if args.share is not None and not 0 < args.share <= 1:
        ap.error("--share must be between 0 and 1")
    if args.download:
        data.download(force=True)
    r = compute(args.share)
    out_dir = RESULTS if args.share is None else ROOT / "data" / "share_run"
    print(write_outputs(r, out_dir))


if __name__ == "__main__":
    main()
