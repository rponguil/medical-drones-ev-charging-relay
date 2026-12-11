# Can Public Electric-Vehicle Charging Networks Relay Time-Critical Medical Drones? Exact Minimum-Time Routing in Five European Cities

Code, inputs, frozen protocol and results for the article of the same title (submitted to
*IEEE Transactions on Intelligent Transportation Systems*). The manuscript itself is not
part of this repository.

A medical item held at hospitals is flown to population-weighted destinations in Ghent,
Amsterdam, Barcelona, Berlin and Lisbon. An exact label-setting search over (node, phase,
state of charge) returns the minimum mission time, with partial charging at any public EV
charging site. The experiment (725,000 solves) follows a protocol frozen on 5 December
2026; later additions and changes are declared, with date and reason, in Section 11 of the
protocol. The battery inputs were updated on 9 December 2026 to the final cell parameters of
the companion battery study, and the whole experiment was re-run (Section 11).

## Layout

```text
protocol/   experiment_protocol.md            protocol with its Section 11 (deviations and added analyses)
            experiment_protocol_frozen_2026-12-05.md   the protocol as frozen
            freeze.sha256                      SHA-256 of the protocol, code and inputs at freezing
            frozen_2026-12-05/                 frozen versions of the inputs changed on 9 December 2026
routing/    label-setting solver (labels.py; C++ core labels_core.cc via labels_fast.py),
            exhaustive enumeration (brute_force.py), tests, mission parameters
charging/   CC-CV charge model of the packs (charge_curve.cc), charging functions per pack,
            charger and temperature, temperature factors
drones/     cruise energy of the DJI Matrice 100 from recorded delivery flights
f3/         cities and missions (cities.py), experimental cells (design.py), one solve (run.py),
            the experiment (experiment.py), dry run, analysis, position analyses, figures
scripts/    numbers of the article (f3_numbers.py), solver verification, projection error,
            population-source check, input rebuilding, Open Charge Map download
data/raw/   charging-station, hospital, boundary and population extracts (see data/raw/README.md)
results/    raw solve records (*.jsonl), analysis tables and figures (f3_analysis/),
            the number manifest (numbers_f3.json) and its LaTeX form (latex/)
```

## Environment

Every number of the article was produced with Python 3.12.3 on Linux x86_64 (Ubuntu 24.04,
glibc 2.39) and g++ 13.3.0, with the package versions pinned in `requirements.txt`;
`results/run_info.json` records the environment of every run. Other platforms were not
checked.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

The C++ core of the solver is compiled by `routing/labels_fast.py` on first use
(into `routing/_build/`).

The charging functions in `charging/` are stored and need not be rebuilt. To rebuild them,
`charging/charge_curve.cc` needs the header `BatteryPack.hh` of gz_ecm_battery_plugin
v1.4.0 (doi:10.5281/zenodo.24841796):

```bash
g++ -O2 -std=c++17 -I <plugin>/include -o charging/charge_curve charging/charge_curve.cc
cd charging
python3 make_charge_table.py ./charge_curve
python3 make_cold_charge_curves.py ./charge_curve
for b in TB47D TB48D; do for w in 100 180; do
  python3 make_m100_charge_table.py ./charge_curve --battery $b --charger-w $w
done; done
python3 calibrate_charge.py ./charge_curve
```

Built this way, the scripts reproduce every stored file of `charging/` byte for byte. With
the cell parameters of `protocol/frozen_2026-12-05/charging/` they reproduce the frozen
files, also byte for byte.

## Checking the frozen inputs

```bash
# code, inputs and protocol as frozen on 5 December 2026; files changed later (protocol
# Section 11) are checked through their frozen copies
python3 scripts/check_freeze.py                 # add --ocm-dir DIR to check the Open Charge Map snapshot
# every file of this repository
sha256sum -c CHECKSUMS.sha256
```

`data/raw/README.md` is part of the freeze and is kept as frozen; the "notebooks" it
mentions are the analysis code of this repository.
In the frozen files of `charging/`, "DRON-ECM" names the companion battery study whose
identified cell parameters (Sony-Murata VTC-6, CMU eVTOL dataset) the charge model uses.

## Reproducing the results

From the stored solve records (minutes):

```bash
python3 f3/analyze.py                 # tables of protocol Sections 6-7 -> results/f3_analysis/
python3 f3/analyze_positioning.py     # added analyses (a)-(e) of Section 11 -> results/f3_analysis/positioning_*.csv
python3 scripts/projection_error.py   # planar against geodesic distances -> projection_error.csv
python3 f3/figures.py                 # Figs. 2-5
python3 f3/example_mission.py         # Fig. 1; re-solves the mission and checks the stored time
python3 scripts/f3_numbers.py         # every number and table body of the article -> results/latex/
```

`scripts/f3_numbers.py` writes `results/numbers_f3.json` and, for LaTeX, one macro per number
(`results/latex/numbers_f3.tex`) and the table bodies (`results/latex/tab_*.tex`). It
asserts the comparisons the text states (for example, which city meets its target in which
analysis), so it stops if a result no longer supports the wording.

From scratch (hours; times measured with the workers given, on a 12-thread x86_64 machine):

```bash
export OCM_DIR=data/thirdparty/ocm
OCM_API_KEY=<key> python3 scripts/fetch_ocm_snapshot.py   # see "Open Charge Map" below
for c in ghent amsterdam barcelona berlin lisbon; do
  python3 f3/experiment.py $c 1000 100 100 --workers 6     # 11 min (Barcelona) to 616 min (Berlin)
done
bash scripts/run_positioning.sh                            # 10 workers; 5 min (Barcelona) to 485 min (Berlin)
python3 scripts/solver_verification.py                     # solver against exhaustive enumeration (about 3.3 h)
```

Both runners append each finished solve to `results/*.jsonl` at once and skip solves
already there, so an interrupted run resumes. `f3/experiment.py CITY 20 20 1 --dry` repeats
the blind dry run of protocol Section 9.

## Where each table and figure comes from

| Article | File | Produced by |
|---|---|---|
| Table I (cities) | `results/latex/tab_cities.tex` | `f3/analyze.py` (`city_info.csv`), `scripts/f3_numbers.py` |
| Table II (drones) | macros in `results/latex/numbers_f3.tex` | `f3/cities.py` (`configuration`), `routing/mission_params.json` |
| Table III (sensitivity) | `results/latex/tab_sens.tex` | `f3/analyze.py` (`sensitivity.csv`) |
| Table IV (main cells) | `results/latex/tab_main.tex` | `f3/analyze.py` (`main_grid.csv`, `unlimited.csv`) |
| Table V (position and speed) | `results/latex/tab_pos.tex` | `f3/analyze_positioning.py` (`positioning_speed.csv`, `positioning_dispatch.csv`) |
| Fig. 1 (example mission) | `results/f3_analysis/fig_f3_example.pdf` | `f3/example_mission.py` |
| Fig. 2 (on-time curves) | `results/f3_analysis/fig_f3_ontime_curves.pdf` | `f3/figures.py` |
| Fig. 3 (charging delay) | `results/f3_analysis/fig_f3_delay.pdf` | `f3/figures.py` |
| Fig. 4 (range) | `results/f3_analysis/fig_f3_range.pdf` | `f3/figures.py` |
| Fig. 5 (station density) | `results/f3_analysis/fig_f3_density.pdf` | `f3/figures.py` |
| Solver verification | `results/solver_verification.json` | `scripts/solver_verification.py` |

Every other number in the text is a macro of `results/latex/numbers_f3.tex`, with the same
key in `results/numbers_f3.json`.

## Data sources and licences

- **Charging stations, hospitals, boundaries:** OpenStreetMap extracts, © OpenStreetMap
  contributors, ODbL 1.0. They are versioned here so that a clone works on the bytes used
  in the article, not on what OpenStreetMap returns today.
- **Population:** Eurostat Census 2021 population grid, version 3, © European Union
  (`scripts/fetch_geostat_extracts.py` rebuilds the extracts and checks their SHA-256);
  GHS-POP R2023A crops, European Commission JRC, CC BY 4.0 (sensitivity only).
- **Open Charge Map:** used in one sensitivity and not redistributed, because part of it
  comes from providers whose licences do not allow redistribution. The SHA-256 of the
  snapshot of 4 December 2026 are at the end of `protocol/freeze.sha256`; a new download
  will differ, and the stored records (`results/f3_CITY.jsonl`) hold the results of the
  recorded snapshot. The download needs a free API key.
- **Matrice 100 flights:** Rodrigues et al., *Sci. Data* 8:155 (2021), data
  doi:10.1184/R1/12683453, CC BY 4.0; `drones/m100_cruise_energy.py` derives the cruise
  energy from the flight table of that deposit, which is not redistributed.

The code is released under the MIT licence (`LICENSE`). The results, tables and figures
produced by it are released under CC BY 4.0.

## Citation

See `CITATION.cff`. Please cite the article, not only the repository.
