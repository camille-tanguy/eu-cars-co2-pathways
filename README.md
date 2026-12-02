# EU new cars: how far from the CO₂ trajectory to 2035?

**Research question.** How far is the EU new-car market from the CO₂ trajectory implied by IEA scenarios and EU standards to 2035, and how much of the gap comes from electrification versus more efficient combustion-engine cars?

**Role:** data scientist.

| Folder | Content |
|---|---|
| [`data/`](data/) | EEA, IEA and EU-target data. [`data/README.md`](data/README.md) explains where every number comes from and how it was checked. |
| [`results/`](results/) | Tables and figures produced by `python main.py` |

---

## Main figure

![Average CO2 of new EU-27 cars, observed 2010-2025 and projected to 2035 by scenario](results/figures/fig_uncertainty.png)

`results/figures/fig_uncertainty.png`, rebuilt by `python main.py`. It is the Lab 5 figure (21 October 2026) produced by the pipeline instead of the notebook. Same data, method and scenarios; two things differ: colour-blind-safe scenario colours, and each input now has its own random stream, so the bands move by Monte Carlo noise (up to about 2 g/km at the band edges, a few tenths of a g/km on the medians). The Lab 5 original is kept in `labs/lab5/`.

- **Black line:** observed average WLTP CO₂ of new EU-27 cars, 2010–2025. Values for 2010–2018 are converted from the older NEDC test.
- **Coloured lines:** medians for 2026–2035 in three scenarios. The darker band is the 50% interval, the lighter band the 90% interval (5,000 simulations each).
- **Dashed step line:** the EU fleet targets in force (93.6 / 49.5 / 0 g/km).
- **Diamond:** the proposed 2035 target of 11 g/km.

### What the figure shows

**1. Policy steps, not smooth trends, drive the history.** CO₂ fell slowly until 2016, then *rose* in 2017–2019. The EEA puts this down mainly to buyers moving from diesel to petrol (after Dieselgate) and the growing share of SUVs, most of them petrol: SUVs went from 29% to 35% of sales between 2017 and 2018. The EEA measured +0.4 g/km in 2017 and +2.0 in 2018 (NEDC); our EU-27 data gives +0.4 and +2.2. CO₂ then collapsed in 2020–2021, when the 95 g/km target started and EV sales went from about 3% to 18% in two years. It stalled in 2024, when the EEA reports that the battery-electric share dipped; Germany's purchase subsidy (Umweltbonus) had ended early, on 17 December 2023, after a court ruling on the federal budget. It dropped again in 2025 as the 93.6 g/km target began. A straight-line trend fitted on 2010–2020 missed all five years of 2021–2025 (Lab 5, Part B). That's why we project the *drivers* of CO₂ instead of the CO₂ curve itself.

Sources: [EEA, average CO₂ emissions from new cars, 2018 assessment](https://www.eea.europa.eu/data-and-maps/indicators/average-co2-emissions-from-motor-vehicles/assessment-2); [Eurofound, Germany: Umweltbonus](https://static.eurofound.europa.eu/covid19db/cases/DE-2016-27_3945.html).

**2. The 2025 average (98.5 g/km) is above the 93.6 g/km target.** That does not mean the EU failed. Compliance is checked per manufacturer, averaged over 2025–2027 (Regulation (EU) 2025/1214), with pooling and credits. But it shows the market starts this period behind the line.

**3. Which scenario we end up in matters far more than the uncertainty within a scenario.** In 2030 the gap between the slow scenario (86 g/km) and IEA Current Policies (23 g/km) is 62 g/km. The 90% band inside one scenario is only 18–31 g/km wide.

| 2030, g/km | Median | 90% interval | Chance of meeting 49.5 |
|---|---|---|---|
| Slow (EV share keeps its 2021–25 pace, about 35% in 2030) | 85.7 | 69.7–100.8 | 1% |
| IEA Stated Policies (includes the 2035 relaxation, about 66% EV) | 48.0 | 39.6–57.4 | 60% |
| IEA Current Policies (current law, about 86% EV) | 23.4 | 12.6–35.7 | 100% |

**4. 2035:**
- **Current Policies** reaches about **1.5 g/km** (90% interval 0.4–5.0), close to the 0 target.
- **Stated Policies** ends at **13 g/km** (7.7–22.0), near the proposed 11 g/km but far from 0. So the IEA's Stated Policies is roughly a "−90% world", not a "−100% world".
- **Slow** is still at **73 g/km**, so continuing the current pace would leave the 2035 target out of reach.

**5. First answer to the research question: it's almost all electrification.** Splitting the 2025→2030 drop at median inputs:

| Scenario | Total drop | Electrification | Cleaner combustion cars |
|---|---|---|---|
| Stated Policies | −50 g/km | 94% | 6% (about −3 g/km) |
| Current Policies | −75 g/km | 96% | 4% |
| Slow | −13 g/km | 67% | 33% |

Combustion cars improve by only about 1.35 g/km per year, and there are fewer and fewer of them, so their contribution stays small. This is a rough split at the medians, averaging over the order in which the two effects are applied. A proper decomposition is still to do.

---

## Modelling notes

The average CO₂ of new cars is written as a powertrain mix:

> CO₂ = EV share × (PHEV part of EVs × PHEV CO₂) + (1 − EV share) × combustion-car CO₂

Fully electric cars count as 0 g/km. "Combustion" includes regular (non-plug-in) hybrids. Applied to the 2020–2025 data, this formula reproduces the observed averages to within 0.01 g/km.

| Input | How it's set |
|---|---|
| EV share in 2030 | **Stated Policies:** IEA gives about 7 million EU electric cars in 2030 (GEVO 2026, p. 233), divided by the market size. The 2025 market (10.6M) gives the most likely value; the smallest and largest markets of 2019–2025 (9.3M / 13.0M) give the ends, so Triangular(54%, 66%, 75%). **Current Policies:** S-curve from 27.5% in 2025 to 99% in 2035, about 86% in 2030, with the same market-size spread. **Slow:** linear trend of 2021–2025 with its prediction interval. |
| EV share 2026–2035 | S-curve (straight line in logit) through 2025 and the 2030 value, continued to 2035. This lands at about 91% (Stated Policies) and 99% (Current Policies) in 2035, matching the IEA's "over 90%" and "nearly 100%" (p. 200). |
| Combustion-car CO₂ | Linear trend of 2021–2025 (−1.35 g/km per year) with its prediction interval: about 125.5 g/km in 2030. Same in all scenarios. |
| PHEV CO₂ | Fixed at its 2025 value (32 g/km). |
| **PHEV part of EV sales** | **Goes down in a straight line from 36% (2025) to the IEA's 2035 level: 4.2% in Stated Policies, 0.7% in Current Policies** (IEA Europe projections, `data/iea/iea_ev_cars.csv`). Stays at 36% in the slow scenario, which has no IEA path. |

### Fix: plug-in hybrids shrink over time (21 October 2026)

The first version of the model kept the PHEV part of EV sales at its 2025 value (36%) all the way to 2035. That is not realistic: the IEA has plug-in hybrids almost gone by 2035. With 36% plug-ins at 32 g/km, Current Policies ended at about 13 g/km in 2035 instead of near 0.

We now let the PHEV part fall gradually to the IEA's 2035 level. This also changes 2030, because in 2030 the plug-in part is already down to about 20% (Stated Policies):

| 2030, Stated Policies | Before fix | After fix |
|---|---|---|
| Median | 51.3 g/km | **48.0 g/km** |
| 90% interval | 43.2–60.3 | 39.6–57.4 |
| Chance of meeting 49.5 | 36% | **60%** |
| Current Policies median | 28.2 | 23.4 |
| Current Policies 2035 | about 13 | **1.5** |

The headline flips from "just misses" to "just meets" the 2030 target. That shows how sensitive the 2030 result is to the plug-in assumption, and it should be mentioned in the paper.

### Limitations

- **The EU 2030 EV share is not given by the IEA.** It is rebuilt from 7 million cars and the market size (Stated Policies) or from an S-curve (Current Policies). This is the input that drives the range.
- **Official test values for plug-in hybrids** (about 32 g/km) are far below their real-world emissions, so electrification looks better than it is.
- **The combustion-car trend uses only 5 points** (2021–2025), right after Part B showed that trends can fail. It's less risky here, because there is no policy break for combustion cars, but it's still short.
- **Europe projections are applied to the EU-27.** The IEA data explorer has EU history but projections only for *Europe*, which also includes the UK, Norway, Iceland and Switzerland. So the 2035 PHEV part of EV sales (4.2% Stated Policies, 0.7% Current Policies) is a Europe number used for the EU. The two regions differ a little: in 2025 plug-ins were 33% of EV sales in Europe and 35% in the EU (36% in our EEA data). Norway is almost all battery-electric, which pulls Europe's share down. The effect is small: each extra point of PHEV part in 2030 adds about 0.2 g/km (0.66 EV share × 1% × 32 g/km). This is an *integration* data gap: both sources exist, but their regions don't match.
- **The IEA's 2035 EU figures are rounded** ("over 90%", "nearly 100%") and cover cars and vans together.
- **2010–2018 are converted** from NEDC with a single factor (1.21).
- **2025 EEA data is provisional.**
