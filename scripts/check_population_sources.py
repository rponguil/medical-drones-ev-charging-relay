#!/usr/bin/env python3
"""Compare the two population sources of protocol Section 3.4 before freezing:
the Eurostat Census 2021 grid (base) and GHS-POP R2023A (sensitivity).

For each city it reports
  - GHS-POP inside the whole municipal polygon against the official municipal population;
  - both grids inside the analysis area, their correlation on the 1 km census cells and
    the total variation distance between the two destination distributions;
  - the mean distance of an optimal one-to-one matching between 1500 destinations drawn
    from each source, and the same statistic for two samples of one source (the level
    expected from sampling alone).
Writes results/population_source_check.csv.
Usage, from the repository root: python3 scripts/check_population_sources.py"""
import csv, re, sys
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from shapely.geometry import box
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "f3"))
from cities import City, CITIES, RAW, PROJ, _project  # noqa: E402

# Official resident population of the municipality (retrieved 2026-12-05).
OFFICIAL = {
    "ghent": (263687, "1 Jan 2020", "Eurostat urb_cpop1, BE003C (Statbel)"),
    "amsterdam": (872757, "1 Jan 2020", "CBS StatLine 37230ned, GM0363"),
    "barcelona": (1664182, "1 Jan 2020", "INE, Padron municipal, table 2861, 08019"),
    "berlin": (3669491, "1 Jan 2020", "Eurostat urb_cpop1, DE001C (Amt fuer Statistik Berlin-Brandenburg)"),
    "lisbon": (545796, "Census 2021", "INE Portugal, indicator 0011609, 1106"),
}
N = 1500


def ghs_pixels(name):
    with rasterio.open(RAW / "population" / f"{name}_ghs_pop_2020_3ss.tif") as r:
        a = r.read(1).astype(float); tr = r.transform
    a[a < 0] = 0
    rows, cols = np.nonzero(a > 0)
    xy = _project(tr.c + (cols + 0.5) * tr.a, tr.f + (rows + 0.5) * tr.e)
    return xy, a[rows, cols]


def matched(a, b):
    d = cdist(a, b); i, j = linear_sum_assignment(d)
    return d[i, j].mean()


def main():
    out = []
    for name in CITIES:
        cen, ghs = City(name), City(name, population="ghs")
        muni = gpd.read_file(RAW / "osm" / f"{name}_boundary.geojson").to_crs(PROJ).geometry.union_all()
        xy, w = ghs_pixels(name)
        in_muni = gpd.GeoSeries(gpd.points_from_xy(xy[:, 0], xy[:, 1]), crs=PROJ).within(muni).values
        in_area = np.array([cen.inside(x, y) for x, y in xy])
        g = {}
        for (x, y), v in zip(xy[in_area], w[in_area]):
            k = (int(x // 1000) * 1000, int(y // 1000) * 1000); g[k] = g.get(k, 0) + v
        e = {}
        for row in csv.DictReader(open(RAW / "population" / f"geostat2021_v3_{name}.csv")):
            n_, e_ = map(int, re.search(r"N(\d+)E(\d+)", row["GRD_ID"]).groups())
            s = cen.area.intersection(box(e_, n_, e_ + 1000, n_ + 1000)).area / 1e6
            if s > 0:
                e[(e_, n_)] = float(row["T"]) * s
        keys = sorted(set(g) | set(e))
        G = np.array([g.get(k, 0.0) for k in keys]); E = np.array([e.get(k, 0.0) for k in keys])
        rng = np.random.default_rng(7)
        draw = lambda c: np.array([c.sample_population(rng) for _ in range(N)])
        off, when, src = OFFICIAL[name]
        rec = dict(city=name, official_municipal=off, official_date=when, official_source=src,
                   ghs_municipal=round(w[in_muni].sum()), ghs_vs_official_pct=round(100 * (w[in_muni].sum() / off - 1), 1),
                   census_grid_area=round(E.sum()), ghs_area=round(G.sum()),
                   r_1km=round(np.corrcoef(G, E)[0, 1], 3),
                   tv_1km=round(0.5 * np.abs(G / G.sum() - E / E.sum()).sum(), 3),
                   match_m_ghs_census=round(matched(draw(ghs), draw(cen))),
                   match_m_census_census=round(matched(draw(cen), draw(cen))),
                   match_m_ghs_ghs=round(matched(draw(ghs), draw(ghs))))
        print(rec, flush=True)
        out.append(rec)
    (ROOT / "results").mkdir(exist_ok=True)
    with open(ROOT / "results" / "population_source_check.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(out[0])); wr.writeheader(); wr.writerows(out)


if __name__ == "__main__":
    main()
