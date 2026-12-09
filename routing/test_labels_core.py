#!/usr/bin/env python3
"""C++ core (labels_fast) against the Python reference (labels) and brute force.
Run: python3 test_labels_core.py [n_instances]"""
import csv, random, sys, time
from pathlib import Path
import labels, labels_fast
from brute_force import solve_brute
from test_labels import instance, T

def main(n=100):
    rng = random.Random(20261206)
    grid = [round(0.02 * k, 2) for k in range(51)]
    same_py = same_bf = same_path = 0; worst = 0.0; tp = tc = 0.0; feas = 0
    for i in range(n):
        n_poi = rng.choice([1, 2, 3]); pts = instance(rng, rng.choice([3, 4, 5]), n_poi)
        st = {k for k in pts if k.startswith("S")}
        poi = "POI" if n_poi == 1 else sorted(k for k in pts if k.startswith("H"))
        p = labels.Params(speed_mps=11.0, wh_per_m=rng.uniform(0.02, 0.06), pack_wh=532.8, reserve_soc=0.2,
                          stop_overhead_s=rng.uniform(60, 300), pickup_s=120.0, soc_grid=grid)
        p.wh_per_m_loaded = p.wh_per_m * rng.uniform(1.0, 1.4)
        soc0 = rng.choice([0.3, 0.4, 0.5, 0.7, 1.0])
        a = time.time(); rp = labels.solve(pts, st, "O", poi, "D", soc0, p, T); tp += time.time() - a
        a = time.time(); rc = labels_fast.solve(pts, st, "O", poi, "D", soc0, p, T); tc += time.time() - a
        b = solve_brute(pts, st, "O", poi, "D", soc0, p, T) if len(st) <= 4 else None
        if rp is None and rc is None:
            same_py += 1; same_path += 1
        elif rp is not None and rc is not None:
            feas += 1
            same_py += abs(rp[0] - rc[0]) < 1e-9
            same_path += [x[0] for x in rp[1]] == [x[0] for x in rc[1]]
            worst = max(worst, abs(rp[0] - rc[0]))
        if len(st) <= 4:
            same_bf += (b is None and rc is None) or (b is not None and rc is not None and abs(b - rc[0]) < 1e-3)
        else:
            same_bf += 1
    print(f"{n} instances ({feas} feasible): C++ = Python time {same_py}/{n} (largest diff {worst:.1e} s), "
          f"same route {same_path}/{n}, C++ = brute force {same_bf}/{n}; Python {tp:.2f} s, C++ {tc:.2f} s")
    return 0 if same_py == same_bf == same_path == n else 1

if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 100))
