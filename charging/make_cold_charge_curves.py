#!/usr/bin/env python3
"""Charging functions at battery temperatures of 25, 10, 5 and 0 C.

Capacity, R0 and R1 of the cell are scaled by temperature_factors.json
(interpolated linearly at 5 C); the OCV curve is kept (its temperature dependence
is not modelled). DJI does not charge a cold battery: the M300's BS60 warms the
TB60 to at least 5 C first (User Manual v4.0, pp. 30-32, 105) and the M100's
TB47D/TB48D only charge from 0 C (User Manual v1.6, pp. 61-63). Charging
therefore happens at max(battery temperature, threshold); colder air adds a
warming time that DJI does not publish, handled as a separate sensitivity.
Usage: python3 make_cold_charge_curves.py <charge_curve_binary>"""
import csv, json, sys
from pathlib import Path
from charge_model import CELL, run, time_to

HERE = Path(__file__).resolve().parent
BIN = sys.argv[1]
fac = json.load(open(HERE / "temperature_factors.json"))["factors"]
pts = sorted((float(k), v) for k, v in fac.items())


def factor(t, key):
    for (t0, a), (t1, b) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return a[key] + (b[key] - a[key]) * (t - t0) / (t1 - t0)
    raise ValueError(t)


def scaled(cell, t):
    return dict(cell, capacity_Ah=cell["capacity_Ah"] * factor(t, "capacity"),
                R0_Ohm=cell["R0_Ohm"] * factor(t, "R0"), R1_Ohm=cell["R1_Ohm"] * factor(t, "R1"))


def table(rows, path):
    grid = [round(0.005 * j, 3) for j in range(201)]
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["soc", "t_from_empty_s"])
        for s in grid:
            w.writerow([s, round(0.0 if s == 0 else time_to(rows, min(s, 0.99999)), 1)])


chg = json.load(open(HERE / "charger_params.json"))
m100cap = 4.5
k = CELL["capacity_Ah"] / m100cap
m100cell = dict(CELL, capacity_Ah=m100cap, R0_Ohm=CELL["R0_Ohm"] * k, R1_Ohm=CELL["R1_Ohm"] * k)
cases = {
    "m300": dict(cell=CELL, i_cc=chg["I_cc_pack_A"], kw=dict(ns=12, np_=4), min_charge_T=5.0),
    "m100_TB47D_100W": dict(cell=m100cell, i_cc=100.0 / 25.2,
                            kw=dict(ns=6, np_=1, v_lim=25.2, i_term=m100cap / 20), min_charge_T=0.0),
    "m100_TB48D_180W": dict(cell=dict(CELL, capacity_Ah=5.7, R0_Ohm=CELL["R0_Ohm"] * CELL["capacity_Ah"] / 5.7,
                                      R1_Ohm=CELL["R1_Ohm"] * CELL["capacity_Ah"] / 5.7), i_cc=180.0 / 25.2,
                            kw=dict(ns=6, np_=1, v_lim=25.2, i_term=5.7 / 20), min_charge_T=0.0),
}
summary = {}
for name, c in cases.items():
    for t in (25.0, 10.0, 5.0, 0.0):
        if t < c["min_charge_T"]:
            continue
        cell = scaled(c["cell"], t)
        kw = dict(c["kw"], cell=cell)
        if "i_term" in kw:
            kw["i_term"] = cell["capacity_Ah"] / 20
        rows = run(BIN, c["i_cc"], 0.0, **kw)
        table(rows, HERE / f"{name}_charge_function_{int(t)}C.csv")
        summary[f"{name}_{int(t)}C"] = {
            "capacity_factor": round(factor(t, "capacity"), 3), "R0_factor": round(factor(t, "R0"), 3),
            "t_20_90_min": round(time_to(run(BIN, c["i_cc"], 0.2, **kw), 0.9) / 60, 1),
            "t_full_from_10pct_min": round(run(BIN, c["i_cc"], 0.1, **kw)[-1][0] / 60, 1),
            "energy_at_full_rel": round(factor(t, "capacity"), 3)}
        print(name, int(t), "C", summary[f"{name}_{int(t)}C"])
json.dump(summary, open(HERE / "cold_charge_summary.json", "w"), indent=2)
