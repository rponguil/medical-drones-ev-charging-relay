# Experiment protocol: public EV charging networks as relay infrastructure for time-critical medical drone missions

Status: frozen on 5 December 2026, after the blind dry run of Section 9. The SHA-256 of this file and of the code and inputs it describes are listed in `protocol/freeze.sha256`. Any change after freezing is recorded in Section 11 with its date and reason.

## 1. Questions

For each of five European cities (Ghent, Amsterdam, Barcelona, Berlin, Lisbon):

- **Q1.** What fraction of medical drone missions reach their destination within a response-time target when the drone may recharge at the existing public EV charging network?
- **Q2.** What minimum flight range does a drone need for at least 90 % of missions to arrive within the target (the range frontier R\*(T))?
- **Q3.** How does that fraction change when the network is thinned, that is, what station density does the target require?
- **Q4.** How much of the mission time is charging, and what does the resulting delay mean for a cardiac-arrest patient?

## 2. Mission

A mission starts at a launch point O, visits one hospital H to pick up the payload, and ends at a destination D.

- **O:** drawn uniformly in the analysis area of the city (the drone is wherever its previous mission ended).
- **H:** any hospital of the city's set. The route chooses the hospital that minimises the total time.
- **D:** drawn in proportion to resident population (Section 3.4).
- The drone flies straight lines between nodes at a constant cruise speed. It may stop at any charging station, charging to any level of a 0.5 % grid, and it must arrive everywhere with at least the reserve state of charge. The hospital has no charger; the charge carried in is carried out.
- **Mission time:** from leaving O to arriving at D. It includes flight, charging stops (fixed overhead plus charging time) and the pickup time at H.
- **Solver:** exact minimum-time label-setting search (`routing/labels.py`), verified against exhaustive enumeration (`routing/brute_force.py`, `routing/test_labels.py`). The search is exact for the stated model, with charging targets restricted to the grid. The experiment runs a C++ implementation of the same algorithm (`routing/labels_core.cc`, called through `routing/labels_fast.py`), which returns the same time and route as `routing/labels.py` and as exhaustive enumeration (`routing/test_labels_core.py`).

## 3. Data

| Item | Source | File |
|---|---|---|
| Charging stations (base) | OpenStreetMap, Overpass API, snapshot of April 2026; nodes within 50 m merged into one site (single linkage) | `data/raw/charging_stations/` |
| Charging stations (sensitivity) | Open Charge Map API v3, snapshot of 4 December 2026 (not redistributed; SHA-256 recorded) | fetched by script |
| City boundaries and analysis area | OpenStreetMap administrative polygons, intersected with the station query disk | `data/raw/osm/` |
| Hospitals | OpenStreetMap `amenity=hospital`, Overpass API, 5 December 2026, same query disk | `data/raw/hospitals/` |
| Population (base) | Eurostat Census 2021 population grid, version 3, 1 km (© European Union) | `data/raw/population/`, rebuilt by `scripts/fetch_geostat_extracts.py` |
| Population (sensitivity) | GHS-POP R2023A, epoch 2020, 3 arcsec (Schiavina, Freire, MacManus 2023, doi:10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE), CC BY 4.0 | `data/raw/population/` |
| Winter temperatures | January 1991–2020: KMI normal (Uccle), KNMI daily data (Schiphol), GHCN-Daily series of Barcelona Airport (AEMET station 0076), DWD monthly data (Berlin-Tempelhof), IPMA normal (Lisbon/Gago Coutinho) | `charging/city_temperatures.json` |

### 3.1 Hospital set

Base rule: every `amenity=hospital` feature except those whose `healthcare:speciality` or `healthcare` tag is psychiatry, forensic psychiatry, rehabilitation or physiatry. Sensitivity: only features tagged `emergency=yes`.

### 3.2 Station set

Base: OpenStreetMap sites. Sensitivity: OpenStreetMap and Open Charge Map merged with the same 50 m rule. Stations outside the analysis area remain usable.

### 3.3 Analysis area

Administrative polygon intersected with the station query disk, in EPSG:3035. O and D are drawn inside it.

### 3.4 Destination sampling

Base: a 1 km cell of the Census 2021 grid is drawn with probability proportional to its population times the share of its area inside the analysis area; D is drawn uniformly inside that cell and redrawn, in the same cell, until it falls inside the analysis area. Sensitivity (Section 5.4): a 3-arcsecond GHS-POP cell whose centre lies in the analysis area is drawn with probability proportional to its population, and D is drawn uniformly inside it (cell and point redrawn if D falls outside).

### 3.5 Data checks made before freezing

- **Population** (`scripts/check_population_sources.py`, `results/population_source_check.csv`). Inside the municipal polygon, GHS-POP differs from the official municipal population by −3.6 % (Ghent), −3.4 % (Amsterdam), +10.5 % (Barcelona), −2.2 % (Berlin) and +4.9 % (Lisbon). Inside the analysis area the two grids correlate at r = 0.88–0.98 on the 1 km cells, but the total variation distance between the two destination distributions is 0.17–0.22 in four cities (0.05 in Lisbon): GHS-POP places population in non-residential areas, such as the port and the Zona Franca of Barcelona, where the census grid has none. The mean distance of an optimal one-to-one matching between 1500 destinations from each source is 735–1021 m in those four cities, against 203–755 m between two samples of one source, and 369 m in Lisbon. The census grid, which counts residents, is therefore the base, and GHS-POP is a sensitivity.
- **Temperature.** Barcelona has no published 1991–2020 normal; its January values are computed from the GHCN-Daily series of the station (928 of 930 days). The same computation over 1981–2010 reproduces the published AEMET normal (mean 9.17 °C against 9.2 °C; mean minimum 4.80 °C against 4.7 °C).

## 4. Drones, batteries and charging

| Configuration | Battery | Cruise | Energy per km (empty / loaded) | Charging |
|---|---|---|---|---|
| M300 | 2 × TB60, 532.8 Wh model energy | 11 m/s | 21.8 Wh/km (median electrical power in the 10–12 m/s bin of 20 M300 flights, Grigoriou et al. 2024, Zenodo doi:10.5281/zenodo.13682870, identified in the companion battery-parameterisation study) / scaled to a 1 kg payload with exponent 1.5 on take-off mass (6.3 kg) | BS60 rated output, 2 × 8.9 A, CC-CV model |
| M100-S | TB47D, 99.9 Wh | 6 m/s | 21.41 / 25.78 Wh/km (measured, 0 and 500 g) | 100 W standard charger, CC-CV model |
| M100-L | TB48D, 129.96 Wh | 6 m/s | 21.41 / 25.78 Wh/km | 180 W (battery maximum charging power), CC-CV model |

- **Charging model:** the equivalent-circuit model and CC-CV charger of gz_ecm_battery_plugin v1.4.0 (doi:10.5281/zenodo.24841796) with the cell parameters identified in the companion battery-parameterisation study (Sony-Murata VTC-6, CMU eVTOL dataset, Bills et al. 2023). For the M300 it is within +5 % (20→90 %) and −7 % (full charge) of DJI's published times, with no fitted parameter; the M100 curves are not validated against the manufacturer, which publishes no charging time.
- **Temperature:** battery capacity and resistances scaled with the factors in `charging/temperature_factors.json`. In flight, the city's January mean daily minimum. Charging happens at max(temperature, threshold): 5 °C for the M300 (the BS60 warms the battery first) and 0 °C for the M100. The warming time is not published and is not modelled in the base case.
- **Mission parameters** (`routing/mission_params.json`): stop overhead 2 min, pickup 2 min, reserve 20 % of the state of charge.

## 5. Design

### 5.1 Main grid (Q1, Q4)

City (5) × configuration (3) × initial state of charge (1.0, 0.6, 0.3) × temperature (25 °C reference, January) = 90 cells. The same N missions (O, D) per city are used in every cell of that city (common random numbers).

### 5.2 Range frontier (Q2)

M300 energy model, initial charge 1.0, 25 °C. The usable range at full charge (empty drone, from full charge down to the reserve) is set to R ∈ {2, 3, 4, 6, 8, 12, 16, 24} km by scaling the pack energy, with the charging function rescaled so that charging power is unchanged. The M300 itself has R = 19.6 km. Same missions as 5.1.

### 5.3 Network thinning (Q3)

M100-L and M300, initial charge 0.6, 25 °C. Station fractions f ∈ {0.10, 0.25, 0.50, 0.75}, 100 independent random subsets per fraction, M missions per subset (the first M missions of 5.1). In subset k each site draws one uniform number (seed 1000 + k) and is kept if the number is below f, so the subsets of one k are nested across fractions and the same subset serves both drones.

### 5.4 Sensitivity analyses

Each one is varied alone from the base cell (M100-L, initial charge 0.6, January; for the two M300 factors, M300, initial charge 0.6, January), on the same missions except for the population grid:

| Factor | Values |
|---|---|
| Reserve | 10 %, 30 % |
| Stop overhead | 1, 3, 5 min |
| Pickup time | 1, 3, 5 min |
| Charging grid | 1 % |
| Station register | OpenStreetMap + Open Charge Map |
| Hospital set | `emergency=yes` only |
| Population grid | GHS-POP (its own N missions, drawn with the same seed) |
| Warming before a cold charge | +5, +10 min per charging stop (January cells) |
| M300 payload | 0.5, 2.0 kg |
| Mass exponent | 1.46, 1.65 (range measured on the M100) |

### 5.5 Controls

- **Unlimited battery:** the same missions with no energy constraint (minimum flight time via the best hospital), for each configuration. The difference to the base result is the time attributable to charging.
- **Full charge only:** every charging stop charges to 100 %, in every cell of 5.1, which measures the value of partial charging.

## 6. Metrics

- Mission time t and its empirical distribution per cell (median, p90, p95, maximum, fraction infeasible).
- **On-time fraction** P(t ≤ T) for T = 8, 10 and 15 min, and as a continuous curve of T. Reference targets:
  - Berlin, 10 min in 90 % of cases (Abgeordnetenhaus Berlin, Drucksache 19/19457, 2024);
  - Netherlands, 15 min in 95 % of A1 cases (Ambulancezorg Nederland, citing the Twaz);
  - Belgium, 15 min in 90 % of cases (federal programming working group, 2017);
  - Portugal, 8 min for priority P1 (announced by INEM, January 2026);
  - Catalonia publishes no official target.
  - These targets are measured from the call, so comparing them with the mission time alone favours the drone.
- **Range frontier** R\*(T): the smallest R with P(t ≤ T) ≥ 0.9, linearly interpolated between the values of 5.2.
- **Density:** P(t ≤ T) against station density (sites per km² of analysis area) under thinning, with 95 % intervals over the 100 subsets.
- **Charging share:** charging time / mission time; number of stops.
- **Delay and survival:** delay Δ = t − t_unlimited. For cardiac arrest, the ERC 2025 Basic Life Support guideline associates each minute of delay to defibrillation with a 3–6 % lower probability of survival to discharge (Resuscitation 215 (2025) 110771, p. 18). Δ is reported with that reading as a range, not as a model of survival.
- Uncertainty: 95 % bootstrap intervals over missions (2000 resamples) for fractions and quantiles.

## 7. Decision rules

- An infeasible mission (no route satisfies the reserve) counts as not on time and is reported separately.
- A solve that exceeds 300 s is stopped and recorded as a timeout. Timeouts count as not on time. If more than 1 % of the solves of a cell time out, the cell is re-run with the 1 % charging grid and both results are reported.
- O or D closer than 50 m to a hospital or to each other is redrawn.
- A city whose hospital set is empty under a rule is reported as such and excluded from that rule's results.
- Each output column is checked for missing or constant values before any figure is made; a column that is entirely zero or constant stops the analysis until explained.

## 8. Reproducibility

- Random seeds: missions per city from seed 20261205 + city index; thinning subsets from seed 1000 + subset index.
- Software versions and the machine are recorded with every run (`results/run_info.json`).
- Every number reported in the article is written by a script to a results file and read from it, not typed by hand.

## 9. Dry run (before freezing)

A blind dry run on a random subsample (Berlin, the city with most sites; 20 missions; every cell of Section 5, with one subset per thinning fraction) measures solve times, memory and the decision-rule counts (infeasible, timeouts); it stores no metric of Section 6 (`f3/experiment.py --dry`, summary by `f3/dry_run.py`). N and M are set from it so that the full design fits the available computing time; both are written here before freezing.

- Result (Berlin, 1440 solves): no timeout (longest solve 24 s), peak memory 1.6 GB per process, about 140 CPU-s per mission for all cells except thinning and about 8 CPU-s per mission and thinning subset. Berlin has the largest analysis area (809 km², against 87–220 km²) and the most sites of the five cities.
- After the change of the destination model to the census grid (Section 3.5), the dry run was repeated blind: every cell in each of the five cities with 3 missions, and Berlin with 20 missions and one thinning subset (1308 solves). No timeout (longest solve 26 s), peak memory 1.6 GB per process, about 148 CPU-s per mission for all cells except thinning, including the population-grid sensitivity.
- N (missions per city): 1000, which gives a 95 % interval of at most ±3.1 percentage points on an on-time fraction of one cell.
- M (missions per thinning subset): 100.

## 10. What is not claimed

- The study does not model airspace restrictions, wind, station occupancy, connector compatibility or the regulatory approval of operations.
- The charging and temperature models for the M100 are not validated against the manufacturer; the temperature factors are transferred from another lithium-ion chemistry.

## 11. Deviations

The version frozen on 5 December 2026 is kept unchanged in `protocol/experiment_protocol_frozen_2026-12-05.md`; its SHA-256 is the one listed for this file in `protocol/freeze.sha256`. The only change to this file is this section.

**7 December 2026.** Three additions to the analysis, made after the results of Section 5 had been inspected. No run, input, design cell or metric of Section 6 was changed; every metric of Section 6 is reported as specified. The additions are computed by `f3/analyze.py`.

1. **Saturation range.** R\*(T) is above 24 km in 14 of the 15 city–target pairs, because even with unlimited battery the M300 arrives within T in fewer than 90 % of missions. Added: the saturation range R_sat(T), the smallest range of the grid of Section 5.2 at which the number of missions on time equals its unlimited-battery value, with a 95 % bootstrap interval. R_sat(T) is bounded by a value that does not depend on the city: a mission on time flies at most v(T − pickup time), so a range of v(T − pickup time) × (loaded / empty energy per km) is enough for every such mission to arrive without a charging stop. For the M300 this bound is 4.9, 6.6 and 10.7 km for T = 8, 10 and 15 min.
2. **Thinning.** For T ≤ 15 min the on-time fraction did not change with station density, because the missions that arrive on time need no charging stop. Added: the median mission time and the fraction of infeasible missions against station density, with the same intervals as Section 6 (2.5–97.5 % over the 100 subsets; bootstrap over missions for the full network).
3. **Survival reading.** The ERC association of 3–6 % lower survival per minute of delay is a per-minute reading; applied to delays of tens of minutes it gives losses above 100 %. The reading is reported only for cells whose median delay Δ is at most 10 min. For the other cells Δ is reported without it.

**7 December 2026 (source of a target).** Section 6 attributes the Portuguese target of 8 min for priority P1 to an announcement by INEM in January 2026. The press report of that announcement (ECO/Lusa, 2 January 2026) describes P1 as requiring an immediate response and gives no time for it. The 8 min target is stated by the president of INEM in June 2026 (Observador, 9 June 2026), which is the source cited in the article. The target value and every result that uses it are unchanged.

**8 December 2026 (correction to the entry of 7 December, item 2).** Item 2 gives as the reason for the unchanged on-time fraction that the missions arriving on time need no charging stop. That holds for the M300 but not for the M100-L: in the full networks, 10 of the 30 M100-L missions that arrive within 15 min (first 100 missions of the cell at initial charge 0.6 and 25 °C, five cities) stop to charge. Removing sites can delay only such missions. Across cities, drones and thinning fractions, the full network included, the on-time fraction at 15 min changes by at most 3.1 percentage points (Barcelona, M100-L: 14.0 % with the full network, 10.9 % with a tenth of the sites), and every thinned value lies inside the bootstrap interval of the full network. No run, metric or result changed; only the stated reason is corrected.

**8 December 2026 (position of the drone).** In Section 5 every mission starts at a uniformly drawn origin and must collect the item at a hospital, so the leg from the origin to the hospital is part of every mission time. After the results had been inspected, and after an unlimited-battery version of analysis (a) below had been computed in a review of the draft, four analyses are added that separate the position of the drone, its cruise speed and the charging network. They use the same 1000 missions per city (seed of Section 9) and the same solver, and are computed by `f3/positioning.py` and `f3/analyze_positioning.py`. They are specified here before they are run.

- (a) **Drone waiting at a hospital.** One drone waits at every hospital of the base set with the item; the mission flies from that hospital, with the pickup time of Section 4 at the start, to the destination of the mission, and the mission time is the minimum over hospitals. Hospitals are tried in increasing straight-line distance to the destination and the search stops when the pickup time plus distance over cruise speed is at least the best time found, so the minimum is exact. Cells: the three configurations × initial charge {1.0, 0.6} × {25 °C, January}.
- (b) **No charging network.** Every main cell of Section 5.1 from the uniform origin, and every cell of (a), solved with no charging site.
- (c) **Cruise speed.** With unlimited battery, from the uniform origin and from the hospital, at 6, 11, 15 and 20 m/s.
- (d) **Dispatch and take-off.** The mission times of (a) plus an added delay of 0, 1, 2 and 3 min. The reference reading is 2 min: 1 min from the emergency call to the dispatch of the drone and 1 min of vertical ascent and descent to a cruise altitude of 60 m at 2 m/s, as assumed by Leung et al. (Resuscitation, 2022).

Metrics are those of Section 6 (on-time fractions at 8, 10 and 15 min and at the city targets, median mission time, share of infeasible missions, charging stops) with the same intervals.

**8 December 2026 (reporting).** Two changes to how results are reported in the article; no metric, run or table is removed from the repository.

1. **Survival reading (Q4).** The missions of Section 5 carry an item held at hospitals, such as blood products. The association of the European Resuscitation Council between delay to defibrillation and survival refers to defibrillators flown from drone bases, a different service. The article therefore names the association once, with that caveat, and the per-cell survival reading remains in `results/f3_analysis/charging_delay.csv`.
2. **Saturation range.** The saturation range of the entry of 7 December, item 1, is reported as a check of the model against its analytical bound, not as a finding. The abstract reports the answers to Q1–Q3 and to the first part of Q4 (the share of mission time spent charging).

**9 December 2026 (reference delay of analysis (d), and hospital set of analysis (a)).** Two changes after the analyses of 8 December had been run and reviewed.

1. **Reference delay.** The pickup time of Section 4 (2 min) already contains the vertical descent and ascent at the hospital (1 min) and loading (1 min). The reference delay of 2 min in (d) also contained 1 min of ascent and descent, so for a drone leaving the hospital the vertical legs were counted twice. The reference is therefore 1 min, the time from the emergency call to dispatch (Leung et al., 2022); with the pickup time, each mission from the hospital carries 3 min of fixed time. The delays of 0, 2 and 3 min remain as the sweep, and the same delays are applied to the uniform origin in (c). No run changes; only the reading of `positioning_dispatch.csv` and `positioning_speed.csv`.
2. **Hospital set.** Analysis (a) uses the base hospital set of Section 3.1. Not every hospital of that set has an emergency department. Analysis (e) is therefore added: the M300 at full charge in January, as in (a), with a drone only at the hospitals tagged emergency=yes (the set of the sensitivity in Section 3.1), the same destinations and charging sites, and the paired difference against the base set. It is computed by `f3/positioning.py` (jobs `hospemerg`) and `f3/analyze_positioning.py` (`positioning_emergency.csv`). This entry was written while the analysis ran and before its results were inspected.

**9 December 2026 (battery parameters; experiment re-run).** After this protocol was frozen, the companion battery study revised its identification of the cell (Sony-Murata VTC-6, CMU eVTOL dataset). The frozen inputs use R0 = 10.97 mΩ, R1 = 35.84 mΩ and τ1 = 1 s, the lower bound of the search, because the time constant could not then be resolved. The revised identification gives R0 = 10.68 mΩ, R1 = 25.65 mΩ and τ1 = 23.3 s, resolved from the relaxation of the C/50 steps of the first reference performance test, and an open-circuit voltage curve corrected with the resistance of those steps (at most 2.0 mV lower than the frozen curve). The capacity is unchanged. Section 4 specifies the charging model with the cell parameters of that study, so the inputs are updated to it:

1. **Charging functions.** Every file of `charging/` derived from the cell (the M300 and M100 charging functions at all temperatures, their summaries and `calibration.json`) is rebuilt with the revised parameters by the same scripts and the same binary. Rebuilt with the frozen parameters, the same scripts reproduce the frozen files byte for byte. Up to about 80 % state of charge the M300 charging function is unchanged; above it the constant-voltage phase is shorter. With the rated BS60 output, charging from 20 to 90 % takes 30.2 min instead of 31.6 min, and from empty to full 50.7 min instead of 55.8 min (DJI: 30 and 60 min).
2. **M300 pack energy.** 532.5 Wh, the value of the companion study (11.87 Ah × 44.86 V), instead of 532.8 Wh (12 × 4 cells × 3.0 Ah × 3.7 V). The usable range of the M300 (Section 5.2) becomes 19.54 km instead of 19.55 km.

The whole experiment of Section 5 and the analyses (a)–(e) of the entries of 8 and 9 December are re-run with these inputs and no other change: same missions, seeds, design cells, solver, settings and machine. The dry run of Section 9 is not repeated; its records (`results/dry_run_*.jsonl`) use the frozen inputs. Every result reported in the article comes from the re-run. The frozen versions of the changed files are kept in `protocol/frozen_2026-12-05/`, and the results of the first run in the history of this repository (commit 5cbc7ce). This entry was written before the re-run was started.

**11 December 2026 (solver verification re-run).** The re-run of the previous entry finished on 10 December. The verification of the solver against exhaustive enumeration (Section 2; `scripts/solver_verification.py`, `results/solver_verification.json`) takes the M300 charging function as input, so it was also re-run with the revised one. The instances and seeds are the same; every compared instance agrees again (100 of 100 and 30 of 30 against enumeration, 100 of 100 between the C++ and Python implementations), and the counts of feasible instances and instances with stops are unchanged, since these depend on energy and not on charging time. The script was changed only to read its output file again before writing it, so that its three blocks could run in parallel.
