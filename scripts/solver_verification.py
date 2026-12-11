#!/usr/bin/env python3
"""Exactness checks of the minimum-time solver, written to results/solver_verification.json:
(1) Python label search (routing/labels.py) against exhaustive enumeration
    (routing/brute_force.py) on random small instances, charging grids of 2 % and 1 %;
(2) C++ core (routing/labels_fast.py) against the Python reference (time and route) on
    random instances, and against exhaustive enumeration on those small enough to enumerate.
Only instances actually compared are counted.
Usage: python3 scripts/solver_verification.py [block ...]"""
import json, random, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "routing"))
import labels, labels_fast  # noqa: E402
from brute_force import solve_brute  # noqa: E402
from test_labels import instance, T  # noqa: E402


def python_vs_brute(n, step, seed):
    rng = random.Random(seed)
    grid = [round(step * k, 4) for k in range(int(round(1 / step)) + 1)]
    out = dict(instances=n, grid_step=step, seed=seed, agree=0, feasible=0, with_stops=0, max_abs_diff_s=0.0)
    for _ in range(n):
        n_poi = rng.choice([1, 2, 3]); pts = instance(rng, rng.choice([3, 4, 5]), n_poi)
        st = {k for k in pts if k.startswith("S")}
        poi = "POI" if n_poi == 1 else sorted(k for k in pts if k.startswith("H"))
        p = labels.Params(speed_mps=11.0, wh_per_m=rng.uniform(0.02, 0.06), pack_wh=532.8, reserve_soc=0.2,
                          stop_overhead_s=rng.uniform(60, 300), pickup_s=120.0, soc_grid=grid)
        p.wh_per_m_loaded = p.wh_per_m * rng.uniform(1.0, 1.4)
        soc0 = rng.choice([0.3, 0.4, 0.5, 0.7, 1.0])
        r = labels.solve(pts, st, "O", poi, "D", soc0, p, T)
        b = solve_brute(pts, st, "O", poi, "D", soc0, p, T)
        ra = None if r is None else r[0]
        same = (ra is None and b is None) or (ra is not None and b is not None and abs(ra - b) < 1e-3)
        out["agree"] += same; out["feasible"] += b is not None
        if ra is not None and b is not None:
            out["max_abs_diff_s"] = max(out["max_abs_diff_s"], abs(ra - b))
        if r is not None and any(so > si + 1e-9 for _, si, so in r[1]):
            out["with_stops"] += 1
    return out


def cpp_vs_python(n, seed):
    rng = random.Random(seed)
    grid = [round(0.02 * k, 2) for k in range(51)]
    out = dict(instances=n, seed=seed, same_time=0, same_route=0, feasible=0, brute_checked=0, brute_agree=0,
               max_abs_diff_s=0.0)
    for _ in range(n):
        n_poi = rng.choice([1, 2, 3]); pts = instance(rng, rng.choice([3, 4, 5]), n_poi)
        st = {k for k in pts if k.startswith("S")}
        poi = "POI" if n_poi == 1 else sorted(k for k in pts if k.startswith("H"))
        p = labels.Params(speed_mps=11.0, wh_per_m=rng.uniform(0.02, 0.06), pack_wh=532.8, reserve_soc=0.2,
                          stop_overhead_s=rng.uniform(60, 300), pickup_s=120.0, soc_grid=grid)
        p.wh_per_m_loaded = p.wh_per_m * rng.uniform(1.0, 1.4)
        soc0 = rng.choice([0.3, 0.4, 0.5, 0.7, 1.0])
        rp = labels.solve(pts, st, "O", poi, "D", soc0, p, T)
        rc = labels_fast.solve(pts, st, "O", poi, "D", soc0, p, T)
        if rp is None and rc is None:
            out["same_time"] += 1; out["same_route"] += 1
        elif rp is not None and rc is not None:
            out["feasible"] += 1
            out["same_time"] += abs(rp[0] - rc[0]) < 1e-9
            out["same_route"] += [x[0] for x in rp[1]] == [x[0] for x in rc[1]]
            out["max_abs_diff_s"] = max(out["max_abs_diff_s"], abs(rp[0] - rc[0]))
        if len(st) <= 4:
            b = solve_brute(pts, st, "O", poi, "D", soc0, p, T)
            out["brute_checked"] += 1
            out["brute_agree"] += (b is None and rc is None) or (b is not None and rc is not None and abs(b - rc[0]) < 1e-3)
    return out


def main():
    """Each block is saved as soon as it finishes, so an interrupted run keeps what it did.
    Usage: python3 scripts/solver_verification.py [block ...]  (default: all three)"""
    blocks = {"python_vs_brute_2pct": lambda: python_vs_brute(100, 0.02, 20261207),
              "cpp_vs_python": lambda: cpp_vs_python(100, 20261206),
              "python_vs_brute_1pct": lambda: python_vs_brute(30, 0.01, 20261208)}
    out = ROOT / "results" / "solver_verification.json"
    for name in (sys.argv[1:] or list(blocks)):
        t0 = time.time()
        r = dict(blocks[name](), elapsed_s=round(time.time() - t0, 1))
        res = json.load(open(out)) if out.exists() else {}   # read again: blocks may run in parallel
        res[name] = r
        json.dump(res, open(out, "w"), indent=1)
        print(name, json.dumps(res[name]), flush=True)

if __name__ == "__main__":
    main()
