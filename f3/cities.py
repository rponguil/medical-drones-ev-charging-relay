"""City data for the five-city experiment: charging sites, analysis area, hospitals,
population sampler, and the drone configurations. See protocol/experiment_protocol.md."""
import csv, json, math, re
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from shapely.geometry import Point, box
from shapely.prepared import prep
from scipy.cluster.hierarchy import linkage, fcluster
from scipy.spatial.distance import pdist

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CHG = ROOT / "charging"
PROJ = "EPSG:3035"
CITIES = ["ghent", "amsterdam", "barcelona", "berlin", "lisbon"]
EXCLUDED_SPECIALITIES = ("psychiatry", "forensic_psychiatry", "rehabilitation", "physiatry")


def _project(lons, lats):
    g = gpd.GeoSeries(gpd.points_from_xy(lons, lats), crs="EPSG:4326").to_crs(PROJ)
    return np.array([(p.x, p.y) for p in g])


def _dedup(xy, r=50.0):
    if len(xy) < 2:
        return xy
    lab = fcluster(linkage(pdist(xy), method="single"), t=r, criterion="distance")
    return np.array([xy[lab == c].mean(axis=0) for c in sorted(set(lab))])


def hospital_rule(tags, rule):
    """True if the OSM hospital feature belongs to the set (protocol 3.1)."""
    if rule == "emergency":
        return tags.get("emergency") == "yes"
    spec = (tags.get("healthcare:speciality", "") + ";" + tags.get("healthcare", "")).lower()
    return not any(x in spec for x in EXCLUDED_SPECIALITIES)


class City:
    def __init__(self, name, register="osm", hospitals="base", ocm_dir=None, population="census"):
        self.name = name
        self.population = population
        d = json.load(open(RAW / "charging_stations" / f"{name}_stations.json"))
        self.center = (d["center_lon"], d["center_lat"])
        self.radius_m = d["radius_m"]
        full = gpd.read_file(RAW / "osm" / f"{name}_boundary.geojson").to_crs(PROJ).geometry.union_all()
        qc = gpd.GeoSeries([Point(*self.center)], crs="EPSG:4326").to_crs(PROJ).iloc[0]
        self.area = full.intersection(qc.buffer(self.radius_m))      # analysis area (protocol 3.3)
        self._parea = prep(self.area)
        xy = _project([s["lon"] for s in d["stations"]], [s["lat"] for s in d["stations"]])
        if register == "osm+ocm":
            pois = json.load(open(Path(ocm_dir) / f"{name}_ocm.json"))["pois"]
            ll = [(p["AddressInfo"]["Longitude"], p["AddressInfo"]["Latitude"]) for p in pois if p.get("AddressInfo")]
            xy = np.vstack([_dedup(xy), _dedup(_project([a for a, _ in ll], [b for _, b in ll]))])
        self.sites = _dedup(xy)
        h = json.load(open(RAW / "hospitals" / f"{name}_hospitals_raw.json"))["elements"]
        keep = []
        for e in h:
            c = e.get("center", e)
            if "lat" in c and hospital_rule(e.get("tags", {}), hospitals):
                keep.append((c["lon"], c["lat"]))
        self.hospitals = _project([a for a, _ in keep], [b for _, b in keep]) if keep else np.zeros((0, 2))
        self._load_population()

    def _load_population(self):
        if self.population == "census":
            self._load_census()
        elif self.population == "ghs":
            self._load_ghs()
        else:
            raise ValueError(self.population)

    def _load_census(self):
        """Eurostat Census 2021 grid (1 km, EPSG:3035): each cell weighted by its population
        times the share of its area inside the analysis area (protocol 3.4)."""
        x0, y0, x1, y1 = self.area.bounds
        cells, w, bbox = [], [], [math.inf, math.inf, -math.inf, -math.inf]
        for row in csv.DictReader(open(RAW / "population" / f"geostat2021_v3_{self.name}.csv")):
            n, e = map(int, re.search(r"N(\d+)E(\d+)", row["GRD_ID"]).groups())
            bbox = [min(bbox[0], e), min(bbox[1], n), max(bbox[2], e + 1000), max(bbox[3], n + 1000)]
            t = float(row["T"])
            if t <= 0:
                continue
            share = self.area.intersection(box(e, n, e + 1000, n + 1000)).area / 1e6
            if share > 0:
                cells.append((e, n)); w.append(t * share)
        assert bbox[0] <= x0 - 1000 and bbox[1] <= y0 - 1000 and bbox[2] >= x1 + 1000 and bbox[3] >= y1 + 1000, \
            "census extract does not cover the analysis area with 1 km to spare"
        self._cells = np.array(cells, float)
        self._cell_w = np.array(w) / sum(w)

    def _load_ghs(self):
        with rasterio.open(RAW / "population" / f"{self.name}_ghs_pop_2020_3ss.tif") as r:
            a = r.read(1).astype(float)
            tr = r.transform
        a[a < 0] = 0
        rows, cols = np.nonzero(a > 0)
        lons = tr.c + (cols + 0.5) * tr.a
        lats = tr.f + (rows + 0.5) * tr.e
        cxy = _project(lons, lats)
        inside = np.array([self._parea.contains(Point(x, y)) for x, y in cxy])
        self._cell_lonlat = np.column_stack([lons[inside], lats[inside]])
        w = a[rows, cols][inside]
        self._cell_w = w / w.sum()
        self._half = (abs(tr.a) / 2, abs(tr.e) / 2)

    def inside(self, x, y):
        return self._parea.contains(Point(x, y))

    def sample_uniform(self, rng):
        minx, miny, maxx, maxy = self.area.bounds
        while True:
            x, y = rng.uniform(minx, maxx), rng.uniform(miny, maxy)
            if self.inside(x, y):
                return np.array([x, y])

    def sample_population(self, rng):
        if self.population == "census":
            # the cell weight already holds the share inside the area, so only the point is redrawn
            e, n = self._cells[rng.choice(len(self._cell_w), p=self._cell_w)]
            while True:
                x, y = rng.uniform(e, e + 1000), rng.uniform(n, n + 1000)
                if self.inside(x, y):
                    return np.array([x, y])
        while True:
            k = rng.choice(len(self._cell_w), p=self._cell_w)
            lon = self._cell_lonlat[k, 0] + rng.uniform(-self._half[0], self._half[0])
            lat = self._cell_lonlat[k, 1] + rng.uniform(-self._half[1], self._half[1])
            x, y = _project([lon], [lat])[0]
            if self.inside(x, y):
                return np.array([x, y])

    def missions(self, n, seed, min_sep=50.0):
        """n missions (O, D): O uniform, D by population; redraw if O, D or a
        hospital are closer than min_sep to each other (protocol 3.4 and 7)."""
        rng = np.random.default_rng(seed)
        out = []
        while len(out) < n:
            o, d = self.sample_uniform(rng), self.sample_population(rng)
            if np.hypot(*(o - d)) < min_sep:
                continue
            if len(self.hospitals) and (np.min(np.hypot(*(self.hospitals - o).T)) < min_sep
                                        or np.min(np.hypot(*(self.hospitals - d).T)) < min_sep):
                continue
            out.append((o, d))
        return out


def city_jan_capacity(name):
    c = json.load(open(CHG / "city_temperatures.json"))["cities"][name]
    return c["battery_factors_at_jan_mean_min"]["capacity"], c["jan_mean_min_C"]


def _table(path):
    rows = list(csv.DictReader(open(path)))
    return np.array([float(r["soc"]) for r in rows]), np.array([float(r["t_from_empty_s"]) for r in rows])


def charging_table(prefix, charge_temp_C):
    """Charging function at a battery temperature, interpolated linearly between
    the tabulated temperatures (25, 10, 5 and, for the M100, 0 C)."""
    temps = [t for t in (0, 5, 10, 25) if (CHG / f"{prefix}_charge_function_{t}C.csv").exists()]
    t = min(max(charge_temp_C, temps[0]), temps[-1])
    lo = max(x for x in temps if x <= t); hi = min(x for x in temps if x >= t)
    s, a = _table(CHG / f"{prefix}_charge_function_{lo}C.csv")
    if hi == lo:
        return s, a
    _, b = _table(CHG / f"{prefix}_charge_function_{hi}C.csv")
    w = (t - lo) / (hi - lo)
    return s, a + w * (b - a)


M300_EMPTY_WH_PER_M = 21.8 / 1000
M300_MASS_KG = 6.3


def configuration(name, payload_kg=1.0, mass_exponent=1.5):
    """Drone configurations of protocol Section 4."""
    if name == "M300":
        loaded = M300_EMPTY_WH_PER_M * ((M300_MASS_KG + payload_kg) / M300_MASS_KG) ** mass_exponent
        # pack energy of the companion battery study: 11.87 Ah x 44.86 V (protocol Section 11)
        return dict(speed_mps=11.0, wh_per_m=M300_EMPTY_WH_PER_M, wh_per_m_loaded=loaded, pack_wh=532.5,
                    table="m300", charge_threshold_C=5.0)
    if name == "M100-S":
        return dict(speed_mps=6.0, wh_per_m=21.41 / 1000, wh_per_m_loaded=25.78 / 1000, pack_wh=99.9,
                    table="m100_TB47D_100W", charge_threshold_C=0.0)
    if name == "M100-L":
        return dict(speed_mps=6.0, wh_per_m=21.41 / 1000, wh_per_m_loaded=25.78 / 1000, pack_wh=129.96,
                    table="m100_TB48D_180W", charge_threshold_C=0.0)
    raise ValueError(name)
