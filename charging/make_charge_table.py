#!/usr/bin/env python3
"""Charging function of the M300 pack for the router: T(s) = time [s] to charge
from SOC 0 to SOC s along the calibrated CC-CV trajectory, on a 0.5 % grid.
A stop that charges from s1 to s2 takes T(s2) - T(s1). Charger: rated BS60 output. The script also checks
that this difference matches a charge started at s1 (path independence).
Usage: python3 make_charge_table.py <charge_curve_binary>
"""
import csv, json, sys
from pathlib import Path
from charge_model import run as _run, time_to

HERE = Path(__file__).resolve().parent
BIN = sys.argv[1]
cal = json.load(open(HERE / "calibration.json"))


def run(i_cc, soc0, dt=0.1):
    return _run(BIN, i_cc, soc0, dt)


i_cc = json.load(open(HERE / "charger_params.json"))["I_cc_pack_A"]   # rated BS60 output
rows = run(i_cc, 0.0)
grid = [round(0.005 * k, 3) for k in range(201)]
T = {s: (0.0 if s == 0 else time_to(rows, min(s, 0.99999))) for s in grid}
with open(HERE / "m300_charge_function.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["soc", "t_from_empty_s"])
    for s in grid: w.writerow([s, round(T[s], 1)])
worst = 0.0
for s1, s2 in [(0.1, 0.5), (0.2, 0.9), (0.3, 0.8), (0.5, 0.95), (0.6, 1.0)]:
    direct = time_to(run(i_cc, s1), min(s2, 0.99999))
    table = T[s2] - T[s1]
    worst = max(worst, abs(direct - table))
    print(f"{s1:.2f}->{s2:.2f}: table {table/60:6.2f} min, direct {direct/60:6.2f} min, diff {direct-table:+.1f} s")
print(f"largest difference {worst:.1f} s")
