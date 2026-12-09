#!/usr/bin/env python3
"""Analyses on the position of the drone (protocol Section 11, entry of 8 December 2026),
on the same missions as Section 5 (seed of Section 9) and with the same solver.

  hosp|C|S|T|i       a drone waits at every hospital of the base set; the mission flies from
                     that hospital (pickup time at the start) to destination i; the mission time
                     is the minimum over hospitals. Hospitals are tried in increasing straight-line
                     distance to the destination and the search stops when pickup + distance /
                     speed is at least the best time found, so the minimum is exact.
  hospnonet|C|S|T|i  the same with no charging site.
  nonet|C|S|T|i      the mission of Section 5.1 (random origin) with no charging site.
  hospemerg|M300|1.0|jan|i
                     as hosp, but a drone waits only at the hospitals tagged emergency=yes
                     (the set of Section 3.1); same destinations and charging sites (protocol
                     Section 11, entry of 9 December 2026).

Cells: hosp and hospnonet, configurations x initial charge {1.0, 0.6} x {ref, jan};
nonet, every main cell of Section 5.1. Every finished solve is appended to
results/positioning_CITY.jsonl at once; solves already there are skipped on restart.
Usage: python3 f3/positioning.py CITY [--workers W]"""
import argparse, json, sys, time
from multiprocessing import Pool
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cities import City, CITIES, configuration  # noqa: E402
from design import CONFIGS, SOC0, TEMPS  # noqa: E402
from run import mission_record, MP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
N = 1000
HOSP_SOC0 = (1.0, 0.6)
NO_SITES = np.empty((0, 2))
_W = {}


def jobs():
    out = []
    for i in range(N):
        for c in CONFIGS:
            for t in TEMPS:
                for s in HOSP_SOC0:
                    out.append((f"hosp|{c}|{s}|{t}|{i}", i, dict(config=c, soc0=s, temperature=t)))
                    out.append((f"hospnonet|{c}|{s}|{t}|{i}", i, dict(config=c, soc0=s, temperature=t)))
                for s in SOC0:
                    out.append((f"nonet|{c}|{s}|{t}|{i}", i, dict(config=c, soc0=s, temperature=t)))
        out.append((f"hospemerg|M300|1.0|jan|{i}", i, dict(config="M300", soc0=1.0, temperature="jan")))
    return out


def _init(name):
    city = City(name)
    _W["city"] = city
    _W["emergency"] = SimpleNamespace(name=name, hospitals=City(name, hospitals="emergency").hospitals,
                                      sites=city.sites)
    _W["missions"] = city.missions(N, seed=20261205 + CITIES.index(name))


def from_hospitals(city, d, sites, config, soc0, temperature):
    cfg = configuration(config, 1.0, 1.5)
    H = np.asarray(city.hospitals, float)
    dist = np.hypot(*(H - np.asarray(d)).T)
    best, tried, t0 = None, 0, time.time()
    for k in np.argsort(dist, kind="stable"):
        lb = MP["pickup_s"]["base"] + dist[k] / cfg["speed_mps"]
        if best is not None and lb >= best["mission_s"]:
            break
        one = SimpleNamespace(name=city.name, hospitals=H[k:k + 1], sites=city.sites)
        r = mission_record(one, H[k], d, config, soc0, temperature, sites=sites)
        tried += 1
        if r["status"] == "timeout":
            raise RuntimeError(f"timeout at hospital {k}")
        if r["status"] == "ok" and (best is None or r["mission_s"] < best["mission_s"]):
            best = dict(r, hospital=f"H{k}")
    rec = best if best is not None else {"city": city.name, "config": config, "soc0": soc0,
                                         "temperature": temperature, "status": "infeasible"}
    rec.update(solve_s=round(time.time() - t0, 3), hospitals_tried=tried)
    return rec


def _run(job):
    jid, i, kw = job
    city = _W["city"]
    o, d = _W["missions"][i]
    kind = jid.split("|")[0]
    if kind == "hosp":
        rec = from_hospitals(city, d, None, **kw)
    elif kind == "hospemerg":
        rec = from_hospitals(_W["emergency"], d, None, **kw)
    elif kind == "hospnonet":
        rec = from_hospitals(city, d, NO_SITES, **kw)
    else:
        rec = mission_record(city, o, d, sites=NO_SITES, **kw)
    rec["job"] = jid
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("city"); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = ROOT / "results" / f"positioning_{a.city}.jsonl"
    done = {json.loads(line)["job"] for line in open(out)} if out.exists() else set()
    todo = [j for j in jobs() if j[0] not in done]
    print(f"{a.city}: {len(done)} done, {len(todo)} to run with {a.workers} workers", flush=True)
    t0 = time.time()
    with Pool(a.workers, initializer=_init, initargs=(a.city,)) as pool, open(out, "a") as fh:
        for k, rec in enumerate(pool.imap_unordered(_run, todo, chunksize=4), 1):
            fh.write(json.dumps(rec) + "\n"); fh.flush()
            if k % 2000 == 0 or k == len(todo):
                el = time.time() - t0
                print(f"  {k}/{len(todo)}, {el / 60:.1f} min, about {el / k * (len(todo) - k) / 60:.0f} min left", flush=True)
    print(f"{a.city}: POSITIONING_DONE", flush=True)


if __name__ == "__main__":
    main()
