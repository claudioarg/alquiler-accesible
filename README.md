# Alquiler accesible: what income does it take to rent in Buenos Aires City at 30% of income?

A common affordability rule says rent should take at most **30% of household income**. In the
third quarter of 2026 the average listed rent of a used two-room apartment in Buenos Aires City
(CABA) was **ARS 800,094 a month**
([IDECBA, informe 2071, 12 Nov 2026](https://www.estadisticaciudad.gob.ar/eyc/publicaciones/dinamica-del-mercado-de-alquiler-de-departamentos-ciudad-de-buenos-aires-3er-trimestre-de-2026/)).
That is +29.4% in a year in pesos, but Greater Buenos Aires consumer prices rose +33.7% over the
same window, so **in real terms listed 2-room rents fell about -3.2%**.

This project asks: **what household income is needed to rent a typical apartment in CABA within
the 30% rule, how far are renter households and wages from it, and what could close the gap?**

This is a **requirement calculation, not a forecast**. It does not predict rents or incomes and
it does not recommend any option. It shows what each path would require.

Data: rents for the 3rd quarter of 2026 (IDECBA, published 12 Nov 2026); household and labour
incomes from the EPH for the 2nd quarter of 2026 (the latest microdata INDEC has published);
CPI to October 2026; INDEC wage index to August 2026. All downloaded on 2026-12-10 (sizes and
SHA-256 in `data/manifest.json`).

## Findings

All shares and medians come from a sample of 146 renter households, so each is given with a
95% bootstrap interval (2,000 resamples).

- **Income needed (30% rule), city average listed rent:** ARS 1,957,383 a month for 1 room,
  **ARS 2,666,980 for 2 rooms** and ARS 4,160,993 for 3 rooms.
- The median renter household earns about **ARS 2.17 million** a month (EPH, in 3rd-quarter
  2026 prices; interval 1.95 to 2.96 million). The 2-room requirement is about 23% above that
  point estimate, but **the interval includes the requirement**, so the sample cannot rule out
  that the median renter household reaches it.
- **45.9%** of renter households reach the 2-room requirement (interval 37%–56%). This share
  is sensitive to how incomes are uprated: EPH incomes heap at round values just below the
  2-room line, and the share is 41.8% with the older, interview-month CPI factor.
- **One salary is far from it.** The median main-job income of CABA workers is ARS 1,628,792.
  Only 20.7% of workers earn enough on their own to rent 2 rooms within the rule.
- **Size matters more than the average.** If every renter household rented a unit sized to it
  (1 person: 1 room, 2 people: 2 rooms, 3 or more: 3 rooms) at today's average listed rent,
  **33.9% would meet the rule** (interval 25%–43%), and the median burden would be 36.8%. The
  median 2-person renter household already meets it (burden 27.3%). The shortfall is in
  1-person households (burden at the median 31.8%) and above all in households of 3 or more
  (41.8%). The weighted-median renter household has 4 members; at the 3-room rent its burden
  would be 57.5%.
- **Upper-bound transfer cost.** A transfer closing every gap, *if every renter household
  signed a new contract today at the average listed rent*, would cost about
  **ARS 1.5 trillion a year** (interval 1.1 to 1.9 trillion), about **8.7% of the CABA 2026
  budget** (Ley 6929). Most sitting tenants pay older, lower rents, so this is a ceiling. If only
  households signing a new contract in a year were covered, it would be about 0.75 trillion
  with 2-year contracts or 0.50 trillion with 3-year contracts.

![Income needed vs renter incomes](results/income_vs_required.png)

## Data and sources

| Source | What | Period |
|---|---|---|
| [IDECBA, "Dinámica del mercado de alquiler de departamentos", informe 2071 (PDF)](https://www.estadisticaciudad.gob.ar/eyc/wp-content/uploads/2026/11/ir_2026_2071.pdf) | Average listed rent of used 1, 2 and 3 room apartments, city total and by comuna (table C.4), and its year-on-year change (table C.2), from Argenprop listings in pesos. Provisional data | 3rd quarter 2026 |
| [INDEC, EPH microdata](https://www.indec.gob.ar/ftp/cuadros/menusuperior/eph/EPH_usu_2_Trim_2026_txt.zip) | Household income (ITF), size, tenure (II7 = 3, renter), income weights (PONDIH); main-job income (P21) of employed workers (PONDIIO). CABA = aglomerado 32 | 2nd quarter 2026 |
| [INDEC, CPI by region](https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv) | Greater Buenos Aires general level: uprating incomes and deflating rent and wage changes | to October 2026 |
| [INDEC, índice de salarios (total), via the national series API](https://apis.datos.gob.ar/series/api/series/?ids=149.1_TL_INDIIOS_OCTU_0_21&format=csv&start_date=2016-01-01&limit=1000) | Wage index: alternative uprating and observed real wage growth | to August 2026 |
| [Ley 6929 (CABA budget 2026), art. 1](https://boletinoficial.buenosaires.gob.ar/normativaba/norma/828244) | Total current and capital spending, ARS 17,341,466,875,159 (original text; later amended by Ley 6947) | 2026 |

IDECBA's price is not the average asking rent as posted: it is the average price per square
metre times a fixed "base unit" of 30 m² (1 room), 43 m² (2 rooms) and 70 m² (3 rooms).

## Method

1. **Requirement.** Income needed = listed rent / 0.30, for each unit size, city average and
   by comuna.
2. **Incomes.** EPH household incomes for CABA, weighted with PONDIH (INDEC's weight that
   corrects for income non-response; households with weight 0 are left out). The EPH asks
   about income received in the month before the interview, so 2nd-quarter interviews measure
   March-May 2026 incomes. Incomes are multiplied by **1.0859**, the ratio of the average GBA
   CPI in July-September 2026 to March-May 2026. This assumes nominal incomes kept pace with
   prices. Alternatives are shown below: the wage index (factor 1.1012, July-August only,
   because September is not yet published) and the interview-month CPI (1.0615).
3. **Who reaches it.** Weighted share of all households, renter households and employed
   workers (main job only) whose income is at least the requirement. Workers with zero
   main-job income and a positive weight are kept; non-responses already have weight 0.
4. **Size-matched gap.** Each renter household is assigned a unit by size (1 person: 1 room;
   2: 2 rooms; 3 or more: 3 rooms) at the city average listed rent. Gap = rent − 30% of
   income, when positive. Summed with the weights and times 12, it is the annual cost of a
   transfer that closes every gap exactly.
5. **Uncertainty.** The 146 renter households are resampled with replacement 2,000 times
   (weights kept, fixed seed). This ignores the EPH's clustered design, so the true intervals
   are, if anything, wider.
6. **Options and combinations** for the median renter household of each size group whose
   median falls short. Growth paths use observed series, not round numbers: real listed rents
   -3.2% a year (IDECBA C.2 deflated by CPI), real wages +1.5% a year (INDEC wage index,
   August 2025 to August 2026) and -0.1% a year (August 2023 to August 2026).

All assumptions are in `ASSUMPTIONS` in [`alquiler/model.py`](alquiler/model.py).

## Results

### Income needed and who reaches it

| Unit | Average listed rent (ARS/month) | Income needed | All households reaching | Renter households reaching | Workers reaching (one salary) |
|---|---:|---:|---:|---:|---:|
| 1 room | 587,215 | 1,957,383 | 58.6% | 59.2% (49%–68%) | 32.7% |
| 2 rooms | 800,094 | 2,666,980 | 46.1% | 45.9% (37%–56%) | 20.7% |
| 3 rooms | 1,248,298 | 4,160,993 | 21.5% | 15.0% (8%–23%) | 8.0% |

Renter intervals: 95% bootstrap. Income benchmarks (ARS a month, 3rd-quarter 2026 prices):
median household 2,388,895; median renter household 2,171,722; 75th percentile of renter
households 3,746,221; median main-job income 1,628,792.

### Renter households by size

| Members | Unit | Sample | Median income (95% interval) | Rent | Burden at the median | Meeting the rule |
|---|---|---:|---:|---:|---:|---:|
| 1 | 1 room | 60 | 1,845,964 (1.52m–2.08m) | 587,215 | 31.8% | 39.0% |
| 2 | 2 rooms | 44 | 2,931,825 (1.84m–3.80m) | 800,094 | 27.3% | 52.2% |
| 3 or more | 3 rooms | 42 | 2,986,118 (2.13m–3.64m) | 1,248,298 | 41.8% | 17.5% |

### Sensitivity to the uprating

| Uprating of EPH incomes | Factor | Median renter income | Renters reaching 2 rooms | Renters meeting the rule | Annual transfer (ARS trillion) |
|---|---:|---:|---:|---:|---:|
| CPI, March-May base (main) | 1.0859 | 2,171,722 | 45.9% | 33.9% | 1.50 |
| CPI, April-June base (interview months) | 1.0615 | 2,123,002 | 41.8% | 33.4% | 1.55 |
| Wage index, March-May to July-August | 1.1012 | 2,202,369 | 46.0% | 35.7% | 1.47 |
| CPI main × 0.98 | 1.0641 | 2,128,288 | 41.8% | 33.4% | 1.54 |
| CPI main × 0.99 | 1.0750 | 2,150,005 | 44.8% | 33.9% | 1.52 |
| CPI main × 1.01 | 1.0967 | 2,193,440 | 46.0% | 35.7% | 1.48 |

A 1% lower factor moves the 2-room share by about a point, a 2% lower factor by about four: a
heap of incomes sits just below the 2-room line.

### Sensitivity to the 30% threshold

| Maximum rent share | Income needed, 2 rooms | Renter households meeting the rule (size-matched unit) |
|---:|---:|---:|
| 25% | 3,200,376 | 27.9% |
| 30% | 2,666,980 | 33.9% |
| 35% | 2,285,983 | 46.5% |
| 40% | 2,000,235 | 57.3% |

### By comuna (2 rooms)

The 2-room rent ranges from ARS 674,100 in Comuna 8 (income needed 2,247,000) to ARS 882,370 in
Comuna 13 (2,941,233). Full table: [`results/rents_by_comuna.csv`](results/rents_by_comuna.csv).
The EPH does not identify comunas, so incomes are city-wide.

### Options to close the gap

For the median renter household of each size group that falls short. The 2-person group is
left out because its median household already meets the rule.

| Option | 1 person, 1 room (income 1,845,964; burden 31.8%) | 3 or more, 3 rooms (income 2,986,118; burden 41.8%) | Trade-offs and risks |
|---|---|---|---|
| Higher income (wages, a second earner, transfers) | +6%: 4.0 years at +1.5% a year; never at -0.1% | +39%: 22.8 years at +1.5% a year; never at -0.1% | Depends on productivity and the labour market; a second earner is not available to every household |
| Lower listed rents (more supply) | -6%: 1.8 years at the observed -3.2% a year | -28%: 10.1 years at -3.2% a year | Real rents fell in the last year, but one year is not a trend; supply effects are not estimated |
| Cheaper area | Comuna 9, rent 519,608, burden 28% | Comuna 8, rent 887,946, burden 30% (meets the rule) | Longer commutes, fewer listings |
| Smaller unit | none smaller | 2 rooms, rent 800,094, burden 27% | Overcrowding for large households |
| Rent subsidy | 33,426 a month | 352,462 a month | Fiscal cost; a subsidy can be partly captured by landlords through higher rents |

### Combinations that reach the rule

Each row ends with rent at no more than 30% of income; `run.py` checks this at run time and
stops if a row leaves a gap. Trends are the observed ones: real income +1.5% a year, real rents
-3.2% a year.

| Group | Combination | Rent at the end | Income at the end | Subsidy (ARS/month) | Years |
|---|---|---:|---:|---:|---:|
| 1 person, 1 room | A. Income and rent trends only | 563,837 | 1,879,456 | 0 | 1.2 |
| 1 person, 1 room | B. Move to Comuna 9 | 519,608 | 1,845,964 | 0 | 0 |
| 1 person, 1 room | C. Subsidy today | 587,215 | 1,845,964 | 33,426 | 0 |
| 1 person, 1 room | D. 3 years of trends, subsidy for the rest | 532,154 | 1,928,181 | 0 | 3 |
| 3 or more, 3 rooms | A. Income and rent trends only | 991,825 | 3,306,083 | 0 | 7.0 |
| 3 or more, 3 rooms | B. Move to Comuna 8 | 887,946 | 2,986,118 | 0 | 0 |
| 3 or more, 3 rooms | C. Subsidy today | 1,248,298 | 2,986,118 | 352,462 | 0 |
| 3 or more, 3 rooms | D. 3 years of trends, subsidy for the rest | 1,131,251 | 3,119,117 | 195,516 | 3 |

All money in ARS at 3rd-quarter 2026 prices. Full output: [`results/run_output.txt`](results/run_output.txt).

## Limits and what the results do not show

- **Listed rents are for new contracts**, not what sitting tenants pay. Many renter households
  have older contracts at lower rents. The EPH does not ask how much rent is paid, so the gap
  is "what it would take to rent today at the average listed price", not current burdens. The
  transfer cost is therefore an upper bound.
- Listed prices exclude building fees (expensas) and other housing costs, so the true
  requirement is higher. They are asking prices on one portal (Argenprop), in pesos only;
  units listed in dollars (common in the north of the city) are excluded by IDECBA.
- **Small sample.** The EPH has 385 CABA households with a positive income weight in the
  2nd quarter of 2026, of which 146 are renters (42 to 60 per size group). The bootstrap
  intervals are wide and ignore the survey's clustered design. Survey incomes are known to be
  under-reported, which overstates the gap.
- **Income heaping.** EPH incomes cluster at round values. One cluster sits just below the
  2-room requirement, so the share reaching it can move several points with small changes in
  the uprating factor or the rent (see the uprating table).
- Incomes are moved forward with the CPI; the wage index gives slightly higher incomes. Neither
  tracks the incomes of renters exactly.
- The observed trends cover one year (rents) or one to three years (wages); they are not
  forecasts. The 3-year average of real wage growth is slightly negative, and at that pace
  income growth alone never closes any gap.
- The unit-by-size rule is a simplification; households of 5 or more are assigned 3 rooms,
  which understates their need. Within the city, the cheapest comuna is used without
  knowing where each household lives.
- The 30% rule is a convention, not a measure of welfare; the sensitivity table shows how
  much the answer depends on it.
- The budget comparison uses the original 2026 budget law; it is a scale reference only.
- The options are not additive in general, and supply effects on rents, labour-market effects
  and the incidence of subsidies are not modelled.

## How to run

Python 3.11.

```
pip install -r requirements.txt
python run.py                # downloads the raw files into data/ if missing, rebuilds results/
python run.py --download     # forces a fresh download of all raw files
python run.py --share 0.35   # another threshold; tables go to data/share_run/, results/ untouched
pytest
```

Raw data go to `data/` (gitignored), with `data/manifest.json` recording URL, download time,
size and SHA-256 of each file. `run.py` warns if the cached CPI file looks out of date.
Results: `results/requirement.csv`, `results/by_household_size.csv`,
`results/bootstrap_intervals.csv`, `results/uprating_sensitivity.csv`,
`results/share_sensitivity.csv`, `results/options.csv`, `results/combinations.csv`,
`results/rents_by_comuna.csv`, `results/summary.json`, `results/income_vs_required.png`.
`tests/test_readme.py` checks the README numbers against `results/`.

Built with AI assistance.
