#!/usr/bin/env python3
"""Figures of the five-city experiment from the tables of results/f3_analysis/
(written by f3/analyze.py). Writes fig_f3_*.pdf and .png to the same folder.
Usage: python3 f3/figures.py"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TAB = ROOT / "results" / "f3_analysis"
META = {"CreationDate": None, "ModDate": None}          # byte-stable PDFs
plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "pdf.fonttype": 42, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.linewidth": 0.6, "grid.linewidth": 0.4,
                     "grid.color": "#dddddd", "xtick.major.width": 0.6, "ytick.major.width": 0.6})

CITIES = ["ghent", "amsterdam", "barcelona", "berlin", "lisbon"]
LABEL = {"ghent": "Ghent", "amsterdam": "Amsterdam", "barcelona": "Barcelona", "berlin": "Berlin", "lisbon": "Lisbon"}
COLOR = dict(zip(CITIES, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]))   # fixed order per city
MARKER = dict(zip(CITIES, ["o", "s", "^", "D", "v"]))
GREY = "#8c8c8c"
TARGETS = (8, 10, 15)
DOUBLE, SINGLE = 7.16, 3.5          # IEEE column widths, inches
MP = json.load(open(ROOT / "routing" / "mission_params.json"))
PICKUP_MIN = MP["pickup_s"]["base"] / 60


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(TAB / f"{name}.{ext}", bbox_inches="tight", dpi=300, metadata=META if ext == "pdf" else None)
    plt.close(fig)
    print("  wrote", name)


def targets(ax, ymax=1.0):
    for T in TARGETS:
        ax.axvline(T, color=GREY, lw=0.5, ls=":", zorder=0)


def fig_ontime():
    """P(t <= T) against T: one panel per city; M300, M100-L, M100-S at initial charge 0.6 in
    January, and the unlimited-battery curves (the M100-S and M100-L share one)."""
    cur = pd.read_csv(TAB / "ontime_curves.csv")
    fig, axes = plt.subplots(2, 3, figsize=(DOUBLE, 4.2), sharex=True, sharey=True)
    styles = [("M300", "-", 1.6), ("M100-L", "--", 1.4), ("M100-S", (0, (1, 1.2)), 1.4)]
    for ax, city in zip(axes.flat, CITIES):
        c = cur[cur.city == city]
        for cf, ls, lw in styles:
            d = c[(c.config == cf) & (c.soc0.astype(str) == "0.6") & (c.temperature == "jan")]
            ax.plot(d.T_min, d.p_ontime, ls=ls, lw=lw, color=COLOR[city], label=f"{cf}, charge 0.6, January")
        for cf, ls in (("M300", "-"), ("M100-L", "--")):
            d = c[(c.config == cf) & (c.temperature == "unlimited")]
            ax.plot(d.T_min, d.p_ontime, ls=ls, lw=0.8, color=GREY,
                    label=f"{'M300' if cf == 'M300' else 'M100'}, unlimited battery")
        targets(ax)
        ax.axhline(0.9, color=GREY, lw=0.5, zorder=0)
        ax.set_title(LABEL[city], fontsize=8, loc="left")
        ax.set_xlim(0, 180); ax.set_ylim(0, 1)
        ax.set_xticks([0, 30, 60, 90, 120, 150, 180])
        ax.grid(axis="y")
    leg = axes.flat[5]
    leg.axis("off")
    h = [Line2D([], [], color="#333333", ls=ls, lw=lw) for _, ls, lw in styles]
    h += [Line2D([], [], color=GREY, ls=ls, lw=0.8) for ls in ("-", "--")]
    lab = [f"{cf}, charge 0.6, January" for cf, _, _ in styles] + ["M300, unlimited battery", "M100, unlimited battery"]
    h += [Line2D([], [], color=GREY, ls=":", lw=0.5), Line2D([], [], color=GREY, lw=0.5)]
    lab += ["T = 8, 10, 15 min", "P = 0.9"]
    leg.legend(h, lab, loc="center left", frameon=False, handlelength=3.2,
               title="Line colour: city", title_fontsize=7)
    for ax in axes[1, :]:
        ax.set_xlabel("Response-time target T (min)")
    for ax in axes[:, 0]:
        ax.set_ylabel(r"Fraction on time, $P(t \leq T)$")
    save(fig, "fig_f3_ontime_curves")


def fig_range():
    """P(t <= T) against usable range (M300 model, full charge, 25 C), T = 10 and 15 min,
    with the unlimited-battery value and the range bound of protocol Section 11."""
    rf = pd.read_csv(TAB / "range_frontier.csv")
    un = pd.read_csv(TAB / "unlimited.csv")
    un = un[un.config == "M300"]
    cfgf = ROOT / "f3"
    import sys
    sys.path.insert(0, str(cfgf))
    from cities import configuration
    cfg = configuration("M300", 1.0, 1.5)
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.5), sharey=True)
    for ax, T in zip(axes, (10, 15)):
        bound = cfg["speed_mps"] * (T - PICKUP_MIN) * 60 * cfg["wh_per_m_loaded"] / cfg["wh_per_m"] / 1000
        ax.axvline(bound, color=GREY, lw=0.6, ls="--", zorder=0)
        ax.text(bound * 1.03, 0.235 if T == 10 else 0.03, f"bound {bound:.1f} km", fontsize=6.5, color="#555555", va="bottom")
        for city in CITIES:
            d = rf[rf.city == city].sort_values("range_km")
            y, lo, hi = d[f"ontime_{T}"], d[f"ontime_{T}_lo"], d[f"ontime_{T}_hi"]
            ax.fill_between(d.range_km, lo, hi, color=COLOR[city], alpha=0.15, lw=0)
            ax.plot(d.range_km, y, color=COLOR[city], lw=1.4, marker=MARKER[city], ms=4,
                    mec="white", mew=0.6, label=LABEL[city])
            u = float(un[un.city == city][f"ontime_{T}"].iloc[0])
            ax.plot([27], [u], marker=MARKER[city], ms=4, color=COLOR[city], mec="white", mew=0.6, clip_on=False)
        ax.axhline(0.9, color=GREY, lw=0.5, zorder=0)
        ax.set_xscale("log")
        ax.set_xticks([2, 3, 4, 6, 8, 12, 16, 24, 27])
        ax.set_xticklabels(["2", "3", "4", "6", "8", "12", "16", "24", r"$\infty$"])
        ax.minorticks_off()
        ax.set_xlim(1.8, 30); ax.set_ylim(0, 1)
        ax.set_xlabel("Usable range at full charge, R (km)")
        ax.set_title(f"T = {T} min", fontsize=8, loc="left")
        ax.grid(axis="y")
    axes[0].set_ylabel(r"Fraction on time, $P(t \leq T)$")
    axes[0].legend(loc="upper left", frameon=False, ncol=2, columnspacing=1.0)
    save(fig, "fig_f3_range")


def fig_density():
    """M100-L, initial charge 0.6, 25 C: median mission time and infeasible fraction against
    station density under thinning (2.5-97.5 % over 100 subsets; full network: bootstrap)."""
    th = pd.read_csv(TAB / "thinning.csv")
    th = th[th.config == "M100-L"]
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.5))
    for city in CITIES:
        d = th[th.city == city].sort_values("density_per_km2")
        for ax, col, scale in ((axes[0], "median", 1.0), (axes[1], "frac_infeasible", 100.0)):
            y = d[f"{col}_min" if col == "median" else col].astype(float) * scale
            lo = d[f"{col}_lo"].astype(float) * scale
            hi = d[f"{col}_hi"].astype(float) * scale
            ax.errorbar(d.density_per_km2, y, yerr=[y - lo, hi - y], color=COLOR[city], lw=1.4,
                        marker=MARKER[city], ms=4, mec="white", mew=0.6, elinewidth=0.7, capsize=1.5,
                        label=LABEL[city])
    axes[0].set_ylabel("Median mission time (min)")
    axes[1].set_ylabel("Infeasible missions (%)")
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xticks([0.1, 0.2, 0.5, 1, 2, 5])
        ax.set_xticklabels(["0.1", "0.2", "0.5", "1", "2", "5"])
        ax.minorticks_off()
        ax.set_xlim(0.1, 6)
        ax.set_xlabel(r"Charging sites per km$^2$ of analysis area")
        ax.grid(axis="y")
        ax.set_ylim(bottom=0)
    axes[1].legend(loc="upper right", frameon=False)
    save(fig, "fig_f3_density")


def fig_delay():
    """Delay attributable to charging, Delta = t - t_unlimited, January: median and 90th
    percentile per initial charge, one panel per configuration."""
    cd = pd.read_csv(TAB / "charging_delay.csv")
    cd = cd[cd.temperature == "jan"]
    fig, axes = plt.subplots(1, 3, figsize=(DOUBLE, 2.5))
    soc = [1.0, 0.6, 0.3]
    off = np.linspace(-0.24, 0.24, len(CITIES))
    for ax, cf in zip(axes, ("M300", "M100-L", "M100-S")):
        for j, city in enumerate(CITIES):
            d = cd[(cd.config == cf) & (cd.city == city)].set_index("soc0").loc[soc]
            x = np.arange(len(soc)) + off[j]
            ax.vlines(x, d.median_delay_min, d.p90_delay_min, color=COLOR[city], lw=1.0)
            ax.plot(x, d.median_delay_min, ls="none", marker=MARKER[city], ms=4.5, color=COLOR[city],
                    mec="white", mew=0.6, label=LABEL[city])
            ax.plot(x, d.p90_delay_min, ls="none", marker="_", ms=5, color=COLOR[city])
        ax.set_xticks(range(len(soc)))
        ax.set_xticklabels([f"{s:.1f}" for s in soc])
        ax.set_xlabel("Initial state of charge")
        ax.set_title(cf, fontsize=8, loc="left")
        ax.set_ylim(bottom=0)
        ax.grid(axis="y")
    axes[0].set_ylabel(r"Delay $\Delta$ (min): median, 90th pct.")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=5, frameon=False, bbox_to_anchor=(0.5, -0.17),
               columnspacing=1.2, handletextpad=0.4)
    save(fig, "fig_f3_delay")


if __name__ == "__main__":
    fig_ontime(); fig_range(); fig_density(); fig_delay()
