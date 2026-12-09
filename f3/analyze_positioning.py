#!/usr/bin/env python3
"""Analyses on the position of the drone (protocol Section 11, entry of 8 December 2026),
from results/positioning_CITY.jsonl and results/f3_CITY.jsonl. Same conventions as
f3/analyze.py, and the same bootstrap resamples per city, so every comparison with a cell of
Section 5 is paired. Writes to results/f3_analysis/:
  positioning_checks.csv     completeness, statuses and duplicates per city
  positioning_hospital.csv   (a) drone waiting at a hospital, with and without the network,
                             and the paired difference against the same cell from the
                             uniform origin
  positioning_nonet.csv      (b) share of infeasible missions without any charging site
  positioning_speed.csv      (c) unlimited battery at 6, 11, 15 and 20 m/s, from the uniform
                             origin and from the hospital, with each delay of (d)
  positioning_dispatch.csv   (d) (a) plus 0-3 min from the call to dispatch. Every mission
                             already contains the pickup time (vertical legs and loading), so
                             the delay counts only the time before the drone is dispatched;
                             1 min is the reference (protocol Section 11, entry of 9 December 2026)
  positioning_emergency.csv  (e) as (d) for the M300 at full charge in January, with a drone only
                             at the hospitals tagged emergency=yes, and the paired difference
                             against the base set
Usage: python3 f3/analyze_positioning.py"""
import json, sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import (N, M, B, BOOT_SEED, TARGETS, CITY_TARGET, PICKUP_S, Q, times, field, ci,  # noqa: E402
                     summary, diff, write, OUT, RES)
from cities import City, CITIES  # noqa: E402
from design import CONFIGS, SOC0, TEMPS  # noqa: E402
from positioning import jobs as pos_jobs, HOSP_SOC0  # noqa: E402

SPEEDS = (6, 11, 15, 20)
DELAYS = (0, 1, 2, 3)
DELAY_REF = 1


def load(path):
    recs, dup = {}, 0
    for line in open(path):
        r = json.loads(line)
        dup += r["job"] in recs
        recs[r["job"]] = r
    return recs, dup


def on_target(t, idx, city, row, prefix=""):
    tgt, _ = CITY_TARGET[city]
    if tgt is None:
        return
    ok = (t <= tgt).astype(float)
    row[prefix + "city_target_min"] = tgt
    row[prefix + "ontime_city_target"] = round(float(ok.mean()), 4)
    lo, hi = ci(ok[idx].mean(1))
    row[prefix + "ontime_city_target_lo"], row[prefix + "ontime_city_target_hi"] = round(lo, 4), round(hi, 4)


def ontime_row(t, idx, city):
    row = {}
    for T in TARGETS:
        ok = (t <= T).astype(float)
        row[f"ontime_{T}"] = round(float(ok.mean()), 4)
        lo, hi = ci(ok[idx].mean(1))
        row[f"ontime_{T}_lo"], row[f"ontime_{T}_hi"] = round(lo, 4), round(hi, 4)
    on_target(t, idx, city, row)
    return row


def main():
    rng = np.random.default_rng(BOOT_SEED)          # replays the draws of f3/analyze.py
    n_jobs = len(pos_jobs())
    tabs = {k: [] for k in ("checks", "hospital", "nonet", "speed", "dispatch", "emergency")}
    for city in CITIES:
        idx = rng.integers(0, N, size=(B, N))
        rng.integers(0, N, size=(B, N)); rng.integers(0, M, size=(B, M))   # idx_pop, idx_m
        path = RES / f"positioning_{city}.jsonl"
        if not path.exists():
            print(f"{city}: no positioning run, skipped"); continue
        pos, dup = load(path)
        f3, _ = load(RES / f"f3_{city}.jsonl")
        st = Counter(r["status"] for r in pos.values())
        tabs["checks"].append({"city": city, "records": len(pos), "expected": n_jobs, "duplicates": dup,
                               **{f"status_{k}": v for k, v in sorted(st.items())}})
        if len(pos) < n_jobs:
            print(f"{city}: {len(pos)}/{n_jobs} records, skipped"); continue
        assert st.get("timeout", 0) == 0, (city, st)
        print(f"{city}: {len(pos)} records, statuses {dict(st)}")

        # (a) drone waiting at a hospital, with and without the network
        for c in CONFIGS:
            for s in HOSP_SOC0:
                for T_ in TEMPS:
                    t_o = times(f3, f"main|{c}|{s}|{T_}", N)
                    for scen in ("hosp", "hospnonet"):
                        t = times(pos, f"{scen}|{c}|{s}|{T_}", N)
                        ns = field(pos, f"{scen}|{c}|{s}|{T_}", N, "n_stops")
                        tried = field(pos, f"{scen}|{c}|{s}|{T_}", N, "hospitals_tried")
                        row = {"city": city, "scenario": scen, "config": c, "soc0": s, "temperature": T_}
                        row.update(summary(t, idx))
                        on_target(t, idx, city, row)
                        ok = np.isfinite(t)
                        row["frac_with_stops"] = round(float(np.mean(ok & (np.nan_to_num(ns) > 0))), 4)
                        row["mean_hospitals_tried"] = round(float(np.nanmean(tried)), 3)
                        row.update({"vs_origin_" + k: v for k, v in diff(t, t_o, idx, idx).items()})
                        tabs["hospital"].append(row)
                    if scen == "hospnonet":
                        t_h = times(pos, f"hosp|{c}|{s}|{T_}", N)
                        assert np.all(t_h <= t + 1e-6), (city, c, s, T_)   # the network can only help

        # (b) no charging network, from the uniform origin (every main cell)
        for c in CONFIGS:
            for s in SOC0:
                for T_ in TEMPS:
                    t_n = times(pos, f"nonet|{c}|{s}|{T_}", N)
                    t_o = times(f3, f"main|{c}|{s}|{T_}", N)
                    assert np.all(t_o <= t_n + 1e-6), (city, c, s, T_)
                    a, b_ = np.isinf(t_n).astype(float), np.isinf(t_o).astype(float)
                    row = {"city": city, "origin": "uniform", "config": c, "soc0": s, "temperature": T_,
                           "frac_infeasible_nonet": round(float(a.mean()), 4),
                           "frac_infeasible_network": round(float(b_.mean()), 4)}
                    lo, hi = ci(a[idx].mean(1) - b_[idx].mean(1))
                    row["d_infeasible"] = round(float(a.mean() - b_.mean()), 4)
                    row["d_infeasible_lo"], row["d_infeasible_hi"] = round(lo, 4), round(hi, 4)
                    for T in TARGETS:
                        row[f"ontime_{T}_nonet"] = round(float(np.mean(t_n <= T)), 4)
                        row[f"ontime_{T}_network"] = round(float(np.mean(t_o <= T)), 4)
                    tabs["nonet"].append(row)

        # (c) cruise speed, unlimited battery (geometry of the same missions)
        co = City(city)
        ms = co.missions(N, seed=20261205 + CITIES.index(city))
        O = np.array([o for o, _ in ms]); D = np.array([d for _, d in ms]); H = np.asarray(co.hospitals, float)
        dOH = np.hypot(O[:, None, 0] - H[None, :, 0], O[:, None, 1] - H[None, :, 1])
        dHD = np.hypot(D[:, None, 0] - H[None, :, 0], D[:, None, 1] - H[None, :, 1])
        L = {"uniform": (dOH + dHD).min(1), "hospital": dHD.min(1)}
        t_unl = times(f3, "unlimited|M300", N)
        assert np.allclose((L["uniform"] / 11.0 + PICKUP_S) / 60, t_unl, atol=1e-3), city   # reproduces Section 5.5
        for origin, dist in L.items():
            for v in SPEEDS:
                for dl in DELAYS:
                    t = (dist / v + PICKUP_S) / 60 + dl
                    row = {"city": city, "origin": origin, "speed_mps": v, "delay_min": dl,
                           "median_min": round(float(np.quantile(t, 0.5, **Q)), 3)}
                    row.update(ontime_row(t, idx, city))
                    tabs["speed"].append(row)
        # consistency: the M300 from the hospital without a stop flies the straight line
        t_h = times(pos, "hosp|M300|1.0|ref", N)
        ns = field(pos, "hosp|M300|1.0|ref", N, "n_stops")
        direct = np.isfinite(t_h) & (ns == 0)
        assert np.allclose(t_h[direct], ((L["hospital"] / 11.0 + PICKUP_S) / 60)[direct], atol=1e-3), city

        # (d) dispatch and take-off added to (a)
        for c in CONFIGS:
            for s in HOSP_SOC0:
                for T_ in TEMPS:
                    t = times(pos, f"hosp|{c}|{s}|{T_}", N)
                    for dl in DELAYS:
                        row = {"city": city, "config": c, "soc0": s, "temperature": T_, "delay_min": dl,
                               "median_min": round(float(np.quantile(t + dl, 0.5, **Q)), 3)}
                        row.update(ontime_row(t + dl, idx, city))
                        tabs["dispatch"].append(row)

        # (e) only the emergency hospitals, M300, full charge, January
        t_e = times(pos, "hospemerg|M300|1.0|jan", N)
        t_b = times(pos, "hosp|M300|1.0|jan", N)
        ns = field(pos, "hospemerg|M300|1.0|jan", N, "n_stops")
        He = np.asarray(City(city, hospitals="emergency").hospitals, float)
        dHe = np.hypot(D[:, None, 0] - He[None, :, 0], D[:, None, 1] - He[None, :, 1]).min(1)
        direct = np.isfinite(t_e) & (ns == 0)
        assert np.allclose(t_e[direct], ((dHe / 11.0 + PICKUP_S) / 60)[direct], atol=1e-3), city
        for dl in DELAYS:
            row = {"city": city, "n_hospitals": len(He), "n_hospitals_base": len(H), "delay_min": dl,
                   "frac_infeasible": round(float(np.mean(~np.isfinite(t_e))), 4),
                   "frac_with_stops": round(float(np.mean(np.isfinite(t_e) & (np.nan_to_num(ns) > 0))), 4),
                   "median_min": round(float(np.quantile(t_e + dl, 0.5, **Q)), 3)}
            row.update(ontime_row(t_e + dl, idx, city))
            row.update({"vs_base_" + k: v for k, v in diff(t_e, t_b, idx, idx).items()})
            tabs["emergency"].append(row)
    for k, rows in tabs.items():
        write(f"positioning_{k}.csv", rows)


if __name__ == "__main__":
    main()
