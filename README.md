# EU new cars: how far from the CO₂ trajectory to 2035?

This project asks how far the EU new-car market is from the CO₂ trajectory implied by IEA scenarios and EU standards to 2035, and how much of the gap comes from electrification versus more efficient combustion-engine cars.

It was built for the climate data scientist role, so the deliverable is a reproducible pipeline: one command goes from public data (EEA, IEA, EU law) to every table and figure below.

The 5-page paper is in [`paper/main.pdf`](paper/main.pdf); this README has the full results tables and explains how to run the code.

## Short answer

At the 2021–2025 pace, new EU cars average about **86 g/km in 2030**, 36 g/km above the 49.5 g/km target. Under the IEA's Stated Policies they land at **48 g/km** (61% of model draws meeting it), but at about 56 g/km (9% of model draws) under an illustrative blanket multiplier for plug-in hybrids. Under Current Policies they land at **24 g/km**. Almost all of the gap has to be closed by electrification. Closing it with combustion cars alone would require them to cut CO₂ at least 9 times faster than they have since 2021, and most of their recent progress came from regular hybrids, not cleaner petrol or diesel engines.

## Quick start

Python 3.12 or later (the pinned SciPy needs it).

```bash
pip install -r requirements.txt
python main.py                   # about 2 seconds: writes every table and figure to results/
python -m pytest -q              # core and additional audit regression checks
```

Options:

```bash
python main.py --refresh-data    # download the EEA and IEA data again first (internet, about 1 minute)
python main.py --scenario steps  # run only some scenarios, written to results/partial/ (repeat the flag for several)
python main.py --config my.yaml  # run with another set of assumptions
```

To generate the mandatory eight-slide business presentation, run:
```bash
python presentation/build_slides.py
```
The file `presentation/eu_cars_business.pptx` contains figures and slide numbers derived from regenerated CSV results. GitHub Actions also rebuilds and checks the five-page paper from LaTeX, and commits validated deliverables **only on the audit branch**. Read `AUDIT_CHANGELOG.md` for the precise scope and remaining assumptions.

**Interpretation:** Simulated target-meeting percentages are conditional on model inputs, not calibrated compliance probabilities. The `phev_new_rules` multiplier is an illustrative approximation, not the statutory utility factor. The late-November 2026 draft exemption for qualifying PHEVs is not enacted; our assumed 50% and 100% fleet-eligibility cases only affect 2026–2029, with explicit 2028/2029 sensitivity outputs. Neither fraction is estimated from the available data.

Results are deterministic: the same config and data give the same numbers. Each run writes `results/run_info.json` with the git commit, seed, package versions and a hash of every input file, so any result can be traced back to what produced it.

## Repository layout

```
main.py               single entry point: runs the whole analysis
config.yaml           every assumption: years, seed, scenarios, sensitivity variants, risk settings
requirements.txt      pinned dependencies
pytest.ini            test settings (lets `pytest` find `src/`)
src/
  data_processing.py  load EEA/IEA/EU data, EU-27 filter, powertrain classification, yearly drivers
  scenarios.py        turn config scenarios into model inputs (IEA figures anchored to EEA 2025)
  model.py            the mix identity, trend fits with prediction intervals, Monte Carlo paths
  decomposition.py    Shapley split of CO₂ changes; what it would take to meet each target
  metrics.py          tables: CO₂ paths, powertrain shares, gaps
  backtest.py         hide 2024-2025, predict them, compare
  sensitivity.py      rerun everything with one assumption changed
  risk.py             indicative excess-emission exposure in EUR
  visualization.py    all figures
tests/                pytest checks
paper/                the 5-page paper: main.tex (LaTeX source) and main.pdf
data/                 input data and the scripts that download it (see data/README.md)
results/              outputs, rebuilt by main.py: tables/*.csv, figures/*.png, run_info.json
labs/lab5/            the exploratory notebook the pipeline was built from
```

## Pipeline

```mermaid
flowchart LR
  EEA[EEA DISCODATA<br/>new-car CO₂ monitoring] -->|data/eea/fetch_eea.py| E[eea_summary.csv]
  IEA[IEA Global EV<br/>Data Explorer] -->|data/iea/fetch_iea.py| I[iea_ev_cars.csv]
  REP[IEA GEVO 2026 report,<br/>EU regulations] -->|by hand, with page refs| R[iea_report_figures.csv<br/>eu_targets.csv]
  E --> DP[data_processing<br/>EU-27, powertrains, drivers]
  DP --> SC[scenarios<br/>2030 EV share, PHEV path]
  I --> SC
  R --> SC
  CFG[config.yaml] --> SC
  SC --> MC[model<br/>Monte Carlo 2025-2035]
  MC --> DEC[decomposition]
  MC --> MET[metrics]
  MC --> RISK[risk]
  SC --> SENS[sensitivity]
  DP --> BT[backtest]
  DEC --> OUT[results/<br/>tables + figures]
  MET --> OUT
  RISK --> OUT
  SENS --> OUT
  BT --> OUT
```

## Input data

All inputs are in `data/` (about 2.3 MB, retrieved 21 October 2026). [`data/README.md`](data/README.md) explains where every number comes from and how it was checked against independent sources.

| File | Content | Source |
|---|---|---|
| `data/eea/eea_summary.csv` | New cars 2010–2025 by year × country × fuel type × fuel mode (which identifies regular hybrids): registrations, CO₂ (WLTP and NEDC), mass, power | EEA CO₂ monitoring (Regulation 2019/631), aggregated on the EEA's SQL server |
| `data/iea/iea_ev_cars.csv` | EV sales and shares, Europe and EU history, Europe projections to 2035 | IEA Global EV Outlook 2026, Data Explorer (CC BY 4.0) |
| `data/iea/iea_report_figures.csv` | Figures from the report text: EU 7M EVs in 2030, 2035 shares, 11 g/km proposal | IEA Global EV Outlook 2026, with page numbers |
| `data/eu/eu_targets.csv` | EU fleet targets: 93.6 / 49.5 / 0 g/km in force, 11 g/km proposed for 2035 | Regulations 2019/631, 2023/851, 2025/1214 |

2025 EEA data is provisional.

## Outputs

| File in `results/` | What it shows |
|---|---|
| `tables/co2_paths.csv` | Average CO₂ 2021–2035: observed, then percentiles per scenario |
| `tables/powertrain_shares.csv` | Sales share of BEV / PHEV / combustion: observed, then per scenario |
| `tables/gaps.csv` | 2030 and 2035 gaps to the targets and between scenarios, with the chance of meeting each target |
| `tables/decomposition.csv` | Shapley split of each CO₂ change by factor |
| `tables/required_levers.csv` | EV share, or combustion-car CO₂, that would meet each target, with today's PHEV values and under the new PHEV test rules |
| `tables/combustion_profile.csv`, `combustion_drivers.csv` | Combustion cars: mass, power, CO₂ per kg, hybrid share, and what drove their CO₂ |
| `tables/backtest.csv`, `backtest_summary.csv` | 2024–2025 predicted from earlier years only, against what happened |
| `tables/sensitivity.csv` | Every scenario rerun with one assumption changed |
| `tables/exposure.csv` | Indicative excess-emission premiums in EUR |
| `tables/scenario_inputs.csv`, `drivers_observed.csv`, `observed_co2.csv` | The assumptions and observed inputs behind everything else |
| `figures/fig_uncertainty.png` | Fan chart: observed CO₂ and the three scenarios to 2035 |
| `figures/fig_decomposition.png` | Where the CO₂ cut comes from |
| `figures/fig_powertrain_shares.png` | Powertrain mix per scenario |
| `figures/fig_combustion.png` | Combustion cars: heavier, but cleaner per kg |
| `figures/fig_backtest.png` | Back-test |
| `figures/fig_sensitivity.png` | Which assumption moves the 2030 result |
| `figures/fig_uncertainty_paper.png`, `fig_decomposition_paper.png` | Smaller versions of the fan chart and the 2030 decomposition, sized for the paper |

## Method

The average CO₂ of new cars is written as a powertrain mix:

> CO₂ = s × f × c_PHEV + (1 − s) × c_comb

where *s* is the EV share of sales (battery-electric + plug-in hybrid), *f* the plug-in hybrid part of EV sales, *c_PHEV* and *c_comb* the CO₂ of plug-in hybrids and of combustion cars. Battery-electric cars count as 0 g/km; "combustion" includes regular (non-plug-in) hybrids. On 2020–2025 data the formula reproduces the observed averages within 0.02 g/km.

We project these **drivers**, not the CO₂ curve: a straight-line trend on average CO₂ fitted on 2010–2020 missed all five years 2021–2025 (Lab 5), because the market moves in policy steps.

| Input | Slow (2021–25 pace) | IEA Stated Policies (STEPS) | IEA Current Policies (CPS) |
|---|---|---|---|
| EV share 2030 | Linear trend 2021–2025 with its prediction interval: about 35% | IEA's 7M EU EVs in 2030 (GEVO 2026, p. 233) ÷ market size: Triangular(54%, 66%, 75%) for the largest / 2025 / smallest market of 2019–2025 | S-curve from 27.5% (2025) to 99% (2035), read in 2030: about 86%, same market-size spread |
| EV share 2026–2035 | S-curve (straight line in logit) through 2025 and the 2030 draw, continued to 2035 | same | same |
| PHEV part of EVs | Stays at 36% | 36% → 4.2% in 2035 (IEA Europe) | 36% → 0.7% in 2035 (IEA Europe) |
| Combustion-car CO₂ | Linear trend 2021–2025 (−1.35 g/km per year) with its prediction interval: about 125.5 g/km in 2030 | same draws | same draws |
| PHEV CO₂ | Fixed at 2025 (32 g/km) | same | same |

STEPS includes the December 2025 proposal to relax 2035 to −90%; CPS keeps current law (−100%). That is why CPS has *more* EVs. Each scenario is 5,000 Monte Carlo draws; every input has its own seeded random stream, so adding a scenario never changes the others. The "chance of meeting" a target is the share of draws that meet it: a probability under these assumptions, not a forecast. Unless marked otherwise, results use today's official PHEV values; the new PHEV test rules are reported next to them where they change a result (sections 5 and 6, and the gap-closing levers below).

Each CO₂ change is split exactly between the four factors with a Shapley decomposition: each factor's contribution is its average effect over every order in which the factors can be switched, so contributions add up to the total and don't depend on an arbitrary order. "Electrification" = EV share + EV mix (BEVs replacing PHEVs).

To add or change a scenario, edit `config.yaml`; no code changes are needed.

## Results

### 1. How far: CO₂ in 2030 and 2035

![Average CO₂ of new EU-27 cars, observed 2010-2025 and projected to 2035 by scenario](results/figures/fig_uncertainty.png)

| g/km (WLTP) | 2030 median (90% interval) | Chance of meeting 49.5 | 2035 median (90% interval) | Chance of meeting 11 (proposal) |
|---|---|---|---|---|
| Slow (2021–25 pace) | 85.5 (70.6–100.1) | 1% | 72.5 (44.8–100.3) | 0% |
| IEA STEPS | 48.0 (39.7–57.3) | 61% | 13.0 (7.8–21.9) | 31% |
| IEA CPS | 23.7 (12.8–35.7) | 100% | 1.6 (0.4–5.0) | 100% |

- At the current pace the market is 36 g/km above the 2030 target (90%: 21–51) and 73 g/km above the 2035 target in force.
- The choice of scenario matters more than the uncertainty within it. In 2030, Slow and CPS are 62 g/km apart, while the 90% band inside one scenario is 18–30 g/km wide.
- No scenario meets the 2035 target of 0 g/km, because a few plug-in hybrids remain even in CPS. STEPS ends close to the proposed 11 g/km, so it matches the proposed 90% cut rather than the 100% in current law.
- The 2025 average (98.5 g/km) is already above the 93.6 g/km target. That alone is not a compliance failure: compliance is per manufacturer, averaged over 2025–2027 (Regulation 2025/1214), with pooling.

#### Why the history looks like steps

CO₂ fell slowly until 2016, then *rose* in 2017–2019 as buyers moved from diesel to petrol after Dieselgate and SUVs grew from 29% to 35% of sales in 2017–2018 (EEA: +0.4 and +2.0 g/km in 2017 and 2018, NEDC; our EU-27 data: +0.4 and +2.2). It collapsed in 2020–2021 when the 95 g/km target started and EV sales jumped from about 3% to 18%. It stalled in 2024, when Germany's purchase subsidy (Umweltbonus) ended early, on 17 December 2023, and the battery-electric share dipped. It fell again in 2025 as the 93.6 g/km target began. Sources: [EEA 2018 assessment](https://www.eea.europa.eu/data-and-maps/indicators/average-co2-emissions-from-motor-vehicles/assessment-2); [Eurofound, Umweltbonus](https://static.eurofound.europa.eu/covid19db/cases/DE-2016-27_3945.html).

### 2. How much comes from electrification vs combustion cars

![Shapley decomposition of CO₂ changes](results/figures/fig_decomposition.png)

| Change in average CO₂ | Total | Electrification | Cleaner combustion cars | Cleaner PHEVs |
|---|---|---|---|---|
| Observed 2021→2025 | −17.3 g/km | 72% | 25% | 3% |
| Slow 2025→2030 | −13.1 | 69% | 31% | – |
| STEPS 2025→2030 | −50.3 | 94% | 6% | – |
| CPS 2025→2030 | −74.5 | 96% | 4% | – |

#### What would close the 2030 gap at the current pace

Either lever alone would have to do this (`required_levers.csv`, with today's PHEV values and under the new PHEV test rules):

- More EVs: a 67% EV share instead of 35% (82% under the new rules, at the Slow pace's PHEV mix). STEPS gets there with today's values (65% median, 64% needed for its own mix), but not under the new rules, which raise its bar to 71%.
- Cleaner combustion cars: they would have to fall from 131.6 to 70 g/km by 2030, a cut of 12.3 g/km per year, 9 times the 1.35 observed since 2021. Under the new rules: 58 g/km, a cut of 14.6 g/km per year, about 11 times.

#### Why combustion cars improve so slowly

From 2021 to 2025 their CO₂ fell 5.6 g/km:
- Better efficiency per kg removed −10.7 g/km, but cars got 55 kg heavier, which added back +5.1 g/km, about half.
- Regular hybrids went from 23% to 48% of combustion sales. More hybrids (−2.8 g/km) and cleaner hybrids (−2.1) explain almost all of the fall, while plain petrol and diesel cars barely changed (139.2 → 138.1 g/km).

![Combustion cars indexed to 2019](results/figures/fig_combustion.png)

Note: the scenarios share the same combustion-car path, so the gap *between* scenarios is electrification by construction. The split between EVs and combustion cars comes from the history, the projected changes and the "what would close the gap" calculation, not from comparing scenarios.

### 3. What the market has to look like

![Powertrain mix per scenario](results/figures/fig_powertrain_shares.png)

In 2030, combustion cars are 65% of sales at the current pace, 35% in STEPS and 15% in CPS. In 2035, STEPS reaches **86% battery-electric**, matching the IEA report's "battery-electric above 85%" for the EU (p. 200), a figure the model was not fitted to.

### 4. Back-test on 2024–2025

Fit on 2021–2023 only, predict 2024 and 2025, compare with what happened (`backtest_summary.csv`):

| Trained on | Model | Mean error, average CO₂ | 2 years inside the 90% band | Band width |
|---|---|---|---|---|
| 2021–2023 | Driver model (this pipeline) | 3.1 g/km | 2 of 2 | about 40 g/km |
| 2021–2023 | Trend on average CO₂ | 2.7 g/km | 2 of 2 | about 38 g/km |
| 2019–2023 | Driver model | 13.8 g/km | 1 of 2 | about 29 g/km |
| 2019–2023 | Trend on average CO₂ | 15.8 g/km | 2 of 2 | about 43 g/km |

![Back-test](results/figures/fig_backtest.png)

- Over two years, the driver model is no more accurate than a simple trend. Both miss by up to 5 g/km when trained on 2021–2023, and by 13–16 g/km when 2019–2020 is included, because the 2020 jump makes the trend too steep.
- The bands are very wide (about 40 g/km) because three training points can't support a narrow one, so "inside the band" proves little here.
- Combustion cars beat their trend in 2025 (131.6 against 134.6 predicted, outside the band) as regular hybrids kept gaining share.
- The driver model's advantage is that it can take the IEA scenarios as inputs and split the result by cause, which a trend on the total cannot.

### 5. Sensitivity: which assumptions matter

![Sensitivity of the 2030 STEPS result](results/figures/fig_sensitivity.png)

STEPS 2030 (baseline 48.0 g/km, 61% chance of meeting 49.5), one assumption changed at a time:

| Assumption | 2030 median | Chance of meeting 49.5 |
|---|---|---|
| Market size: 13.0M (lower EV share) / 9.3M (higher) | 61.6 / 35.8 | 0% / 100% |
| PHEV CO₂ at real-world level (4× the 2025 test value) | 60.5 | not comparable* |
| Official PHEV CO₂ rises with the new test rules (2026, 2028)** | 55.7 | 9% |
| PHEV part of EVs stays at 36% | 51.3 | 37% |
| Combustion cars stop improving / improve twice as fast | 50.0 / 45.8 | 46% / 73% |

\* The target is set on test values. The 4× factor comes from the same study as the new-rules case below (real-world fuel use about 300% above the old official values), so the two are consistent. The [European Commission's first report on real-world CO₂ (March 2024)](https://climate.ec.europa.eu/news-other-reads/news/first-commission-report-real-world-co2-emissions-cars-and-vans-using-data-board-fuel-consumption-2024-03-18_en) found a lower 3.5× for cars registered in 2021; with it, the new-rules case would give 54.2 g/km and a 17% chance instead of 55.7 g/km and 9%.

\*\* New utility factors ([Commission Regulation (EU) 2023/443](https://eur-lex.europa.eu/eli/reg/2023/443); [explainer by T&E](https://www.transportenvironment.org/discover/eu-to-end-undercounting-of-plug-in-hybrid-emissions/)) assume less electric driving, for all new cars from 2026 and again from 2028. Real-world fuel use is about 300% above the old official values, about 100% above the official values under the first step and about 40% above them under the second ([Plötz et al. 2025, Fraunhofer ISI / Öko-Institut / ifeu](https://www.oeko.de/fileadmin/oekodoc/PHEV2025_Policy_Brief_EN_final.pdf)), so official PHEV CO₂ becomes about 2.0× and then 2.86× its 2025 value. Set in `config.yaml` (`phev_new_rules`).

The 2030 result is on the edge of the target, and two things drive it: how many EVs are sold (about ±13 g/km) and how plug-in hybrids are counted. The new PHEV test rules alone move STEPS from a 61% to a 9% chance of meeting the target. Combustion-car assumptions move it by about 2 g/km.

### 6. Transition risk: indicative exposure in EUR

Regulation 2019/631 charges €95 per g/km above target per new car. Treating the whole EU-27 market as one pool, with 10.6M cars a year and 2025–2027 averaged, each scenario is valued twice: with today's official PHEV values, and with the new PHEV test rules (section 5). Medians, from `exposure.csv`:

| Scenario | PHEV values | 2025–2027 | 2030 | 2035 (target 0) | 2035 (if 11 g/km) | Total 2025–2035 (90% interval) |
|---|---|---|---|---|---|---|
| Slow | today's | €7.1bn | €36bn | €73bn | €62bn | **€236bn** (97–386) |
| Slow | new rules | €14bn | €44bn | €83bn | €72bn | **€299bn** (179–432) |
| IEA STEPS | today's | 0 | 0 (39% chance of some exposure) | €13bn | €2.0bn | **€13bn** (8–30) |
| IEA STEPS | new rules | 0 | €6.3bn (91% chance of some exposure) | €15bn | €4.3bn | **€22bn** (10–45) |
| IEA CPS | today's | 0 | 0 | €1.6bn | 0 | **€1.6bn** (0.4–5.1) |
| IEA CPS | new rules | 0 | 0 | €2.0bn | 0 | **€2.0bn** (0.8–5.5) |

This is an indicator, not a forecast of fines: it is what the market would pay if all carmakers pooled perfectly. Without pooling, carmakers above target can't offset against those below, which pushes it up. Mass-based targets, zero-emission vehicle credits (to 2029), eco-innovations and derogations push it down.

## Conclusion

### How far is the market from the trajectory?

At the 2021–2025 pace it is far off: about 86 g/km in 2030 against a 49.5 g/km target (+36 g/km, 1% chance of meeting it), and still about 73 g/km in 2035. Both IEA scenarios reach the 2030 target with today's official PHEV values: Stated Policies only just (48 g/km, 61% chance), Current Policies comfortably (24 g/km). Once the new PHEV test rules apply, Stated Policies probably misses it (9% chance). Stated Policies ends near the proposed 11 g/km in 2035, and only Current Policies gets close to 0. No scenario reaches exactly 0 g/km, because some plug-in hybrids remain.

### How much of the gap comes from each lever?

Almost all of it is electrification. Electrification drove 72% of the observed fall in 2021–2025 and drives 94–96% of the projected fall in the IEA scenarios. Combustion cars cannot make up the difference. To close the 2030 gap alone, they would have to cut CO₂ 9 times faster than since 2021, or about 11 times under the new PHEV rules. Their recent progress came mostly from the switch to regular hybrids, while heavier cars cancelled about half of the efficiency gains and plain petrol and diesel cars barely improved.

### What decides the outcome

Which EV path the market follows matters far more than the uncertainty within any one path. Within a scenario, the 2030 result is most sensitive to the EV share (±13 g/km with market size) and to how plug-in hybrids are counted (+7.8 g/km under the new official test rules, +12.5 at real-world values). Combustion-car assumptions move it by only about 2 g/km. The indicator to watch is therefore EV sales growth over the next few years: even the Stated Policies share of about 65% in 2030, which is not enough under the new PHEV rules (71% needed), means adding 7.5 points of EV share a year, three times the 2.4 points a year of 2021–2025. At the current pace, the market-level exposure to excess-emission premiums would reach roughly €236bn over 2025–2035, against about €13bn under Stated Policies (€299bn and €22bn under the new PHEV test rules).

### What the pipeline adds

The analysis runs from public data to every number above with one command, records what produced each result, and takes a new scenario, a new data year or a different assumption as a change in `config.yaml`. The back-test shows that projecting the drivers is no more accurate than a simple trend over two years, but the driver model can take policy scenarios as inputs and explain the result by cause.

## Limitations

- The IEA does not give EU EV shares for 2030. We rebuild the STEPS share from 7 million cars and the market size, and the CPS share is our own S-curve assumption. This input drives the range (section 5).
- Plug-in hybrids use their 2025 official test value (32 g/km) in all scenarios. That value is far below real-world use, and the new test rules will raise it from 2026 and 2028; this rise is approximate and shown only as a sensitivity case (section 5), although it changes the 2030 conclusion for STEPS. Some cars registered in 2025 already follow the first step, so the full multiplier may slightly overstate the rise; with the Commission's lower real-world factor (3.5×) the STEPS chance would be 17% rather than 9%.
- Trends use 5 points (2021–2025), and the back-test shows trends on 3 points have very wide bands (section 4). We reject a trend for the average but use trends for the Slow EV share and for combustion-car CO₂: these drivers move more smoothly than the average. The EV share and combustion-car CO₂ are drawn independently.
- The STEPS range comes from dividing a fixed 7 million EVs by different market sizes. A larger market would probably also mean more EVs, so this range is likely too wide.
- All scenarios share one combustion-car path, so they differ only in electrification.
- IEA Europe projections are applied to the EU-27. The IEA projects Europe only, which includes the UK, Norway, Iceland and Switzerland, so the 2035 PHEV part (4.2% STEPS, 0.7% CPS) is a Europe number used for the EU. In 2025 plug-ins were 33% of EV sales in Europe and 35% in the EU. Each extra point of PHEV part in 2030 adds about 0.2 g/km.
- The IEA's 2035 EU figures are rounded ("over 90%", "nearly 100%") and cover cars and vans together.
- 2010–2018 are converted from the older NEDC test with one factor (1.21), and are only used as context.
- 2025 EEA data is provisional.
- The analysis is at EU level: country only selects the EU-27, and registration dates are grouped by year.
- The exposure figure treats the market as one pool and ignores credits and mass-based targets; its "new rules" version inherits the approximate PHEV multipliers (section 6).

## Origin

The model was first built in the Lab 5 notebook (`labs/lab5/lab5.ipynb`, 21 October 2026). The pipeline reproduces its numbers exactly when given the same random draws. Its own run differs only by Monte Carlo noise (STEPS 2030: 48.0 g/km in both, 60% vs 61% chance of meeting the target), because each input now has its own random stream.
