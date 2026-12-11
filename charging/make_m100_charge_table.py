#!/usr/bin/env python3
"""Charging function of the DJI Matrice 100 TB47D pack (6S, 4500 mAh, 99.9 Wh;
DJI M100 User Manual v1.6, p. 61) with the standard A14-100P1A charger (100 W,
26.3 V; p. 62). The cell is the DRON-ECM cell rescaled to 4.5 Ah (resistances
scale with 1/capacity, same chemistry) - an assumption, as for the cold factors.
The constant-current phase is the charger's 100 W at the 25.2 V charge limit of
the modelled cell. DJI publishes no M100 charging time, so this curve is not
validated against the manufacturer; the M300 curve, built the same way, is
compared with DJI's times in calibration.json.
Options: --battery TB47D|TB48D (TB48D: 5700 mAh, 129.96 Wh, p. 61-63) and
--charger-w 100|180 (180 W is the batteries' maximum charging power, p. 61-63;
the standard charger gives 100 W).
Usage: python3 make_m100_charge_table.py <charge_curve_binary> [--battery B] [--charger-w W]"""
import argparse, csv, json, sys
from pathlib import Path
from charge_model import CELL, run, time_to

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("binary"); ap.add_argument("--battery", default="TB47D", choices=["TB47D", "TB48D"])
ap.add_argument("--charger-w", type=float, default=100.0)
a = ap.parse_args()
BIN = a.binary
CAP, WH = {"TB47D": (4.5, 99.9), "TB48D": (5.7, 129.96)}[a.battery]
TAG = f"{a.battery}_{int(a.charger_w)}W"
k = CELL["capacity_Ah"] / CAP
cell = dict(CELL, capacity_Ah=CAP, R0_Ohm=CELL["R0_Ohm"] * k, R1_Ohm=CELL["R1_Ohm"] * k)
V_LIM = 6 * 4.2
I_CC = a.charger_w / V_LIM
I_TERM = CAP / 20
kw = dict(cell=cell, ns=6, np_=1, v_lim=V_LIM, i_term=I_TERM)
rows = run(BIN, I_CC, 0.0, **kw)
grid = [round(0.005 * j, 3) for j in range(201)]
with open(HERE / f"m100_charge_function_{TAG}.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["soc", "t_from_empty_s"])
    for s in grid: w.writerow([s, round(0.0 if s == 0 else time_to(rows, min(s, 0.99999)), 1)])
res = {"pack": f"{a.battery}, 6S1P of the rescaled DRON-ECM cell", "charger_W": a.charger_w, "capacity_Ah": CAP, "pack_Wh_nominal": WH,
       "I_cc_A": round(I_CC, 3), "V_lim_V": V_LIM, "I_term_A": I_TERM,
       "t_20_90_min": round(time_to(run(BIN, I_CC, 0.2, **kw), 0.9) / 60, 1),
       "t_full_from_10pct_min": round(run(BIN, I_CC, 0.1, **kw)[-1][0] / 60, 1),
       "t_full_from_0pct_min": round(rows[-1][0] / 60, 1),
       "validated_against_dji": False}
json.dump(res, open(HERE / f"m100_charge_summary_{TAG}.json", "w"), indent=2)
print(TAG, {k: res[k] for k in ("I_cc_A", "t_20_90_min", "t_full_from_10pct_min", "t_full_from_0pct_min")})
