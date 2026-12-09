#!/usr/bin/env python3
"""Error of the planar distances in ETRS89-LAEA (EPSG:3035) against geodesic distances on
the WGS84 ellipsoid, for the legs the experiment flies: origin to every hospital and every
hospital to the destination, over the 1000 missions per city of Section 5.
Writes results/f3_analysis/projection_error.csv.
Usage: python3 scripts/projection_error.py"""
import csv, sys
from pathlib import Path

import numpy as np
from pyproj import Geod, Transformer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "f3"))
from cities import City, CITIES, PROJ  # noqa: E402

N = 1000
inv = Transformer.from_crs(PROJ, "EPSG:4326", always_xy=True)
geod = Geod(ellps="WGS84")


def ratios(a, b):
    """planar / geodesic length for the point pairs a[i] -> b[i] (projected metres)."""
    lon1, lat1 = inv.transform(a[:, 0], a[:, 1]); lon2, lat2 = inv.transform(b[:, 0], b[:, 1])
    _, _, g = geod.inv(lon1, lat1, lon2, lat2)
    p = np.hypot(*(a - b).T)
    keep = g > 100.0
    return p[keep] / g[keep]


def main():
    out = []
    for name in CITIES:
        c = City(name)
        ms = c.missions(N, seed=20261205 + CITIES.index(name))
        O = np.array([o for o, _ in ms]); D = np.array([d for _, d in ms]); H = np.asarray(c.hospitals, float)
        k = len(H)
        r = np.concatenate([ratios(np.repeat(O, k, 0), np.tile(H, (N, 1))),
                            ratios(np.tile(H, (N, 1)), np.repeat(D, k, 0))])
        out.append({"city": name, "legs": len(r), "min_ratio": round(float(r.min()), 6),
                    "max_ratio": round(float(r.max()), 6),
                    "max_abs_error_pct": round(float(np.abs(r - 1).max() * 100), 3)})
        print(out[-1])
    path = ROOT / "results" / "f3_analysis" / "projection_error.csv"
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)


if __name__ == "__main__":
    main()
