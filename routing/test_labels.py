#!/usr/bin/env python3
"""Label search against brute force on random small instances.
Run: python3 test_labels.py [n_instances] [grid_step]"""
import csv, random, sys, time
from pathlib import Path
from labels import Params, ChargingFunction, solve
from brute_force import solve_brute

HERE = Path(__file__).resolve().parent
rows = list(csv.DictReader(open(HERE.parent / "charging" / "m300_charge_function.csv")))
T = ChargingFunction([float(r["soc"]) for r in rows], [float(r["t_from_empty_s"]) for r in rows])


def instance(rng, n_st, n_poi=1):
    pts = {"O": (0.0, 0.0), "D": (rng.uniform(8e3, 16e3), rng.uniform(-4e3, 4e3))}
    for j in range(n_poi):
        pts["POI" if n_poi == 1 else f"H{j}"] = (rng.uniform(2e3, 12e3), rng.uniform(-5e3, 5e3))
    for k in range(n_st):
        pts[f"S{k}"] = (rng.uniform(-1e3, 16e3), rng.uniform(-5e3, 5e3))
    return pts


def main(n=60, step=0.02):
    rng = random.Random(20261205)
    grid = [round(step * k, 4) for k in range(int(round(1 / step)) + 1)]   # coarse default keeps brute force fast
    ok = feas = stops = 0; worst = 0.0; t_lab = t_bf = 0.0
    for i in range(n):
        n_poi = rng.choice([1, 2, 3])
        pts = instance(rng, rng.choice([3, 4]), n_poi)
        st = {k for k in pts if k.startswith("S")}
        poi = "POI" if n_poi == 1 else sorted(k for k in pts if k.startswith("H"))
        p = Params(speed_mps=11.0, wh_per_m=rng.uniform(0.02, 0.06), pack_wh=532.8,
                   reserve_soc=0.2, stop_overhead_s=rng.uniform(60, 300), pickup_s=120.0, soc_grid=grid)
        p.wh_per_m_loaded = p.wh_per_m * rng.uniform(1.0, 1.4)   # payload after the pickup
        soc0 = rng.choice([0.3, 0.4, 0.5, 0.7, 1.0])
        a = time.time(); r = solve(pts, st, "O", poi, "D", soc0, p, T); t_lab += time.time() - a
        a = time.time(); b = solve_brute(pts, st, "O", poi, "D", soc0, p, T); t_bf += time.time() - a
        ra = None if r is None else r[0]
        same = (ra is None and b is None) or (ra is not None and b is not None and abs(ra - b) < 1e-3)   # brute force rounds charge states to 1e-9
        ok += same; feas += b is not None
        if ra is not None and b is not None: worst = max(worst, abs(ra - b))
        if r is not None and any(so > si + 1e-9 for _, si, so in r[1]): stops += 1
        if not same: print(f"MISMATCH instance {i}: labels {ra}, brute force {b}")
    print(f"{ok}/{n} agree ({feas} feasible, {stops} of them with charging stops, {n - feas} infeasible); largest difference {worst:.2e} s; "
          f"labels {t_lab:.1f} s, brute force {t_bf:.1f} s")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 60,
                  float(sys.argv[2]) if len(sys.argv) > 2 else 0.02))
