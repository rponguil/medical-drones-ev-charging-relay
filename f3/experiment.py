#!/usr/bin/env python3
"""Run the five-city experiment (protocol Section 5) for one city, in parallel, with a
checkpoint: every finished solve is appended to the output file at once, and solves
already in the file are skipped on restart.
Usage: python3 f3/experiment.py CITY N M N_SUBSETS [--workers W] [--dry]
--dry (protocol Section 9) keeps only solve time, status and memory of each solve."""
import argparse, json, os, platform, resource, subprocess, sys, time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cities import City, CITIES  # noqa: E402
from design import jobs  # noqa: E402
from run import mission_record  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OCM_DIR = os.environ.get("OCM_DIR")   # Open Charge Map snapshot (not redistributed)
_W = {}


def _seed(city_name):
    return 20261205 + CITIES.index(city_name)


def _init(city_name, n_missions):
    base = City(city_name)
    _W["base"] = base
    _W["n"] = n_missions
    _W["missions"] = {"base": base.missions(n_missions, seed=_seed(city_name))}


def _variant(name):
    if name not in _W:
        if name == "emergency":
            _W[name] = City(_W["base"].name, hospitals="emergency")
        elif name == "ocm":
            _W[name] = City(_W["base"].name, register="osm+ocm", ocm_dir=OCM_DIR)
        elif name == "ghs":
            # destinations from GHS-POP: its own missions, same seed (protocol 5.4)
            _W[name] = City(_W["base"].name, population="ghs")
            _W["missions"][name] = _W[name].missions(_W["n"], seed=_seed(_W["base"].name))
    return _W[name]


def _subset(f, k):
    """Station subset k at fraction f: each site kept if its uniform draw is below f
    (seed 1000 + k), so the subsets of one k are nested across fractions."""
    sites = _W["base"].sites
    u = np.random.default_rng(1000 + k).random(len(sites))
    return sites[u < f]


def _run(job):
    jid, variant, i, sub, kw = job
    city = _variant(variant)
    o, d = _W["missions"].get(variant, _W["missions"]["base"])[i]
    if len(city.hospitals) == 0:
        rec = {"status": "no_hospitals", "solve_s": 0.0}
    else:
        rec = mission_record(city, o, d, sites=None if sub is None else _subset(*sub), **kw)
    rec.update(job=jid, rss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
    return rec


def run_info():
    gxx = subprocess.run(["g++", "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    import geopandas, rasterio, scipy, shapely
    return {"python": platform.python_version(), "numpy": np.__version__, "scipy": scipy.__version__,
            "geopandas": geopandas.__version__, "shapely": shapely.__version__, "rasterio": rasterio.__version__,
            "g++": gxx, "platform": platform.platform(), "cpu": platform.processor() or platform.machine(),
            "cpus": os.cpu_count()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("city"); ap.add_argument("n", type=int); ap.add_argument("m", type=int)
    ap.add_argument("subsets", type=int); ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if OCM_DIR is None:
        sys.exit("set OCM_DIR to the folder of the Open Charge Map snapshot")
    out_dir = ROOT / "results"; out_dir.mkdir(exist_ok=True)
    out = out_dir / (f"dry_run_{a.city}.jsonl" if a.dry else f"f3_{a.city}.jsonl")
    done = set()
    if out.exists():
        done = {json.loads(line)["job"] for line in open(out)}
    todo = [j for j in jobs(a.n, a.m, a.subsets) if j[0] not in done]
    info = dict(run_info(), city=a.city, n=a.n, m=a.m, subsets=a.subsets, workers=a.workers, dry=a.dry,
                started=time.strftime("%Y-%m-%d %H:%M:%S"), jobs_total=len(todo) + len(done), jobs_done_before=len(done))
    with open(out_dir / "run_info.json", "a") as fh:
        fh.write(json.dumps(info) + "\n")
    print(f"{a.city}: {len(done)} solves already done, {len(todo)} to run with {a.workers} workers", flush=True)
    t0 = time.time()
    with Pool(a.workers, initializer=_init, initargs=(a.city, a.n)) as pool, open(out, "a") as fh:
        for k, rec in enumerate(pool.imap_unordered(_run, todo, chunksize=1), 1):
            if a.dry:
                rec = {x: rec[x] for x in ("job", "status", "solve_s", "rss_mb")}
            fh.write(json.dumps(rec) + "\n"); fh.flush()
            if k % 200 == 0 or k == len(todo):
                el = time.time() - t0
                print(f"  {k}/{len(todo)} solves, {el / 60:.1f} min, about {el / k * (len(todo) - k) / 60:.0f} min left",
                      flush=True)


if __name__ == "__main__":
    main()
