#!/usr/bin/env python3
"""Check the CC-CV charge model of the M300 pack against DJI's published times.

Base case: the constant-current phase uses the BS60's rated output (2 x 8.9 A,
charger_params.json), so nothing is fitted; the 20%->90% and full-charge times
are predictions compared with DJI's 30 and 60 min. Sensitivity: the current that
would reproduce the 30 min exactly, and what it then predicts for a full charge.
Usage: python3 calibrate_charge.py <charge_curve_binary>
"""
import json, sys
from pathlib import Path
from charge_model import CELL, V_LIM, I_TERM, run as _run, time_to

HERE = Path(__file__).resolve().parent
BIN = sys.argv[1]
CHG = json.load(open(HERE / "charger_params.json"))
DJI_20_90_S = CHG["dji_reference_times_220_240V_min"]["20_to_90_pct"] * 60
DJI_FULL_S = CHG["dji_reference_times_220_240V_min"]["full"] * 60


def run(i_cc, soc0, dt=0.1):
    return _run(BIN, i_cc, soc0, dt)


lo, hi = 1.0, 60.0
for _ in range(40):
    mid = 0.5 * (lo + hi)
    t = time_to(run(mid, 0.20), 0.90)
    lo, hi = (mid, hi) if t > DJI_20_90_S else (lo, mid)
i_fit = 0.5 * (lo + hi)
res = {"V_lim_pack_V": V_LIM, "I_term_pack_A": round(I_TERM, 3)}
for name, i_cc in (("rated", CHG["I_cc_pack_A"]), ("fitted_sensitivity", i_fit)):
    r = {"I_cc_pack_A": round(i_cc, 3), "I_cc_C_rate": round(i_cc / (4 * CELL["capacity_Ah"]), 3),
         "t_20_90_min": round(time_to(run(i_cc, 0.20), 0.90) / 60, 2)}
    for z0 in (0.0, 0.1, 0.2):
        rows = run(i_cc, z0)
        r[f"t_full_from_{int(z0*100)}pct_min"] = round(rows[-1][0] / 60, 1)
    res[name] = r
res["dji_20_90_min"] = DJI_20_90_S / 60
res["dji_full_charge_min"] = DJI_FULL_S / 60
print(json.dumps(res, indent=2))
json.dump(res, open(HERE / "calibration.json", "w"), indent=2)
