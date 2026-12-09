#!/usr/bin/env python3
"""Illustrative mission (no metric): Ghent, M100-L, initial charge 0.6, January. The mission
is chosen by a fixed rule, the one whose time is the median of that cell in
results/f3_ghent.jsonl. It is solved again with the same code and must reproduce the recorded
time. Writes results/f3_analysis/example_mission.json and fig_f3_example.pdf/.png.
Usage: python3 f3/example_mission.py"""
import json, sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402
from cities import City, CITIES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TAB = ROOT / "results" / "f3_analysis"
CITY, CFG, SOC0, TEMP, N = "ghent", "M100-L", 0.6, "jan", 1000
COLOR, GREY = "#257de0", "#8c8c8c"
META = {"CreationDate": None, "ModDate": None}
plt.rcParams.update({"font.size": 8, "legend.fontsize": 6.5, "xtick.labelsize": 7, "ytick.labelsize": 7,
                     "pdf.fonttype": 42, "axes.linewidth": 0.6})


def main():
    recs = {}
    for line in open(ROOT / "results" / f"f3_{CITY}.jsonl"):
        r = json.loads(line)
        if r["job"].startswith(f"main|{CFG}|{SOC0}|{TEMP}|"):
            recs[int(r["job"].split("|")[-1])] = r
    t = np.array([recs[i]["mission_s"] if recs[i]["status"] == "ok" else np.inf for i in range(N)])
    med = np.quantile(t, 0.5, method="inverted_cdf")
    i = int(np.nonzero(t == med)[0][0])

    city = City(CITY)
    o, d = city.missions(N, seed=20261205 + CITIES.index(CITY))[i]
    captured = {}
    solve0 = run.solve
    run.solve = lambda *a, **k: captured.setdefault("r", solve0(*a, **k))
    rec = run.mission_record(city, o, d, CFG, SOC0, TEMP)
    run.solve = solve0
    assert abs(rec["mission_s"] - recs[i]["mission_s"]) < 0.01, (rec, recs[i])
    unl = run.mission_record(city, o, d, CFG, 1.0, "ref", unlimited=True)

    pts = {"O": tuple(o), "D": tuple(d)}
    pts.update({f"H{j}": tuple(h) for j, h in enumerate(city.hospitals)})
    pts.update({f"S{j}": tuple(x) for j, x in enumerate(city.sites)})
    path = captured["r"][1]                               # [(node, soc_in, soc_out), ...]
    stops = [(n, si, so) for n, si, so in path if so > si + 1e-9]
    info = {"mission_index": i, "mission_min": round(rec["mission_s"] / 60, 1), "n_stops": len(stops),
            "charge_min": round(rec["charge_s"] / 60, 1), "unlimited_min": round(unl["mission_s"] / 60, 1),
            "hospital": rec["hospital"], "unlimited_hospital": unl["hospital"],
            "stops": [{"node": n, "soc_in_pct": round(100 * si, 1), "soc_out_pct": round(100 * so, 1)} for n, si, so in stops],
            "cell_median_min": round(med / 60, 1)}
    json.dump(info, open(TAB / "example_mission.json", "w"), indent=1)
    print(json.dumps(info, indent=1))

    # map, km from the analysis-area centroid
    c0 = np.array(city.area.centroid.coords[0])
    km = lambda p: (np.asarray(p, float) - c0) / 1000
    fig, ax = plt.subplots(figsize=(3.5, 3.3))
    geoms = getattr(city.area, "geoms", [city.area])
    for g in geoms:
        x, y = km(np.array(g.exterior.coords)).T
        ax.plot(x, y, color="#bbbbbb", lw=0.6, zorder=1)
    s = km(city.sites)
    ax.scatter(s[:, 0], s[:, 1], s=2, color="#cfcfcf", lw=0, zorder=2, label="Charging sites")
    h = km(city.hospitals)
    ax.scatter(h[:, 0], h[:, 1], s=14, marker="+", color="#555555", lw=0.8, zorder=3, label="Hospitals")
    hu = km(pts[unl["hospital"]])
    ou, du = km(o), km(d)
    ax.plot([ou[0], hu[0], du[0]], [ou[1], hu[1], du[1]], color=GREY, lw=0.9, ls="--", zorder=4,
            label=f"Unlimited battery, {info['unlimited_min']} min")
    route = km([pts[n] for n, _, _ in path])
    ax.plot(route[:, 0], route[:, 1], color=COLOR, lw=1.5, zorder=5,
            label=f"Minimum-time route, {info['mission_min']} min")
    for k, (n, si, so) in enumerate(stops, 1):
        p = km(pts[n])
        ax.scatter([p[0]], [p[1]], s=28, color=COLOR, edgecolor="white", lw=0.8, zorder=6)
        ax.annotate(f"stop {k}: {100 * si:.0f}$\\to${100 * so:.0f}%", p, xytext=(2, -11), textcoords="offset points",
                    fontsize=6.5, color="#222222", zorder=7)
    hp = km(pts[rec["hospital"]])
    ax.scatter([ou[0]], [ou[1]], s=30, marker="s", color="#333333", zorder=7)
    ax.annotate("O", ou, xytext=(-9, -3), textcoords="offset points", fontsize=7)
    ax.scatter([hp[0]], [hp[1]], s=34, marker="D", color="#333333", zorder=7)
    ax.annotate("H", hp, xytext=(6, -2), textcoords="offset points", fontsize=7)
    ax.scatter([du[0]], [du[1]], s=60, marker="*", color="#333333", zorder=7)
    ax.annotate("D", du, xytext=(4, 2), textcoords="offset points", fontsize=7)
    allp = np.vstack([route, hu[None], ou[None], du[None]])
    pad = 1.2
    ax.set_xlim(allp[:, 0].min() - pad, allp[:, 0].max() + pad)
    ax.set_ylim(allp[:, 1].min() - pad, allp[:, 1].max() + pad)
    ax.set_aspect("equal")
    ax.set_xlabel("km"); ax.set_ylabel("km")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(loc="upper left", frameon=True, framealpha=0.9, edgecolor="none")
    for ext in ("pdf", "png"):
        fig.savefig(TAB / f"fig_f3_example.{ext}", bbox_inches="tight", dpi=300, metadata=META if ext == "pdf" else None)
    print("wrote fig_f3_example")


if __name__ == "__main__":
    main()
