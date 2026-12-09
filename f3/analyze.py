#!/usr/bin/env python3
"""Metrics of protocol Sections 6 and 7 from results/f3_CITY.jsonl, for every city whose
run is complete. Writes CSV tables to results/f3_analysis/.
Usage: python3 f3/analyze.py

Conventions
- Times are in minutes. An infeasible or timed-out mission has time +inf: it counts as not
  on time, and a quantile that falls on it is reported as inf.
- Quantiles are empirical (inverted CDF, no interpolation).
- 95 % intervals: percentile bootstrap over missions, 2000 resamples. Within a city the same
  resamples serve every cell, so differences between cells are paired (common random
  numbers). The population-grid sensitivity has its own missions and is resampled
  independently.
- Thinning: the interval is the 2.5-97.5 percentile range over the 100 station subsets.
Added after freezing (protocol Section 11): the saturation range R_sat(T), the median time and
infeasible fraction against station density, and the restriction of the ERC survival reading
to cells whose median delay is at most ERC_MAX_DELAY_MIN."""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from shapely.geometry import Point
from shapely.prepared import prep

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cities import City, CITIES  # noqa: E402
from design import jobs, CONFIGS, SOC0, TEMPS, RANGES_KM, FRACTIONS, SENSITIVITIES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = RES / "f3_analysis"
N, M, K = 1000, 100, 100            # protocol Section 9
TARGETS = (8, 10, 15)               # minutes (protocol Section 6)
CITY_TARGET = {"berlin": (10, 0.90), "amsterdam": (15, 0.95), "ghent": (15, 0.90),
               "lisbon": (8, None), "barcelona": (None, None)}
B, BOOT_SEED = 2000, 20261206
STOP_S, PICKUP_S = 120, 120         # base stop overhead and pickup (routing/mission_params.json)
Q = dict(method="inverted_cdf")
ERC_MAX_DELAY_MIN = 10              # survival reading only up to this median delay (protocol Section 11)
T_GRID = np.round(np.arange(0, 180.01, 0.5), 2)


def load(city):
    path = RES / f"f3_{city}.jsonl"
    if not path.exists():
        return None
    recs = {}
    dup = 0
    for line in open(path):
        r = json.loads(line)
        dup += r["job"] in recs
        recs[r["job"]] = r
    return recs, dup


def times(recs, prefix, n):
    """Mission times (min) of jobs prefix|i, i < n, in mission order; +inf if not ok."""
    t = np.full(n, np.inf)
    for i in range(n):
        r = recs[f"{prefix}|{i}"]
        if r["status"] == "ok":
            t[i] = r["mission_s"] / 60.0
    return t


def field(recs, prefix, n, key):
    return np.array([recs[f"{prefix}|{i}"].get(key, np.nan) if recs[f"{prefix}|{i}"]["status"] == "ok"
                     else np.nan for i in range(n)], float)


def ci(boot):
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return lo, hi


def qfmt(x):
    return "inf" if np.isinf(x) else round(float(x), 3)


def summary(t, idx, prefix=""):
    """Distribution and on-time fractions of one cell, with bootstrap intervals."""
    row = {}
    tb = t[idx]
    row[prefix + "frac_infeasible"] = round(float(np.mean(np.isinf(t))), 4)
    for q, name in ((0.5, "median"), (0.9, "p90"), (0.95, "p95")):
        est = np.quantile(t, q, **Q)
        bq = np.quantile(tb, q, axis=1, **Q)
        row[prefix + f"{name}_min"] = qfmt(est)
        lo, hi = (np.percentile(bq, [2.5, 97.5]) if np.all(np.isfinite(bq)) else
                  (np.quantile(bq, 0.025, **Q), np.quantile(bq, 0.975, **Q)))
        row[prefix + f"{name}_lo"], row[prefix + f"{name}_hi"] = qfmt(lo), qfmt(hi)
    fin = t[np.isfinite(t)]
    row[prefix + "max_feasible_min"] = round(float(fin.max()), 3) if fin.size else "nan"
    for T in TARGETS:
        ok = (t <= T).astype(float)
        row[prefix + f"ontime_{T}"] = round(float(ok.mean()), 4)
        lo, hi = ci(ok[idx].mean(1))
        row[prefix + f"ontime_{T}_lo"], row[prefix + f"ontime_{T}_hi"] = round(lo, 4), round(hi, 4)
    return row


def diff(ta, tb_, idx_a, idx_b):
    """Paired (idx_a is idx_b) or unpaired difference a - b of on-time fractions and medians."""
    row = {}
    for T in TARGETS:
        oa, ob = (ta <= T).astype(float), (tb_ <= T).astype(float)
        row[f"d_ontime_{T}"] = round(float(oa.mean() - ob.mean()), 4)
        lo, hi = ci(oa[idx_a].mean(1) - ob[idx_b].mean(1))
        row[f"d_ontime_{T}_lo"], row[f"d_ontime_{T}_hi"] = round(lo, 4), round(hi, 4)
    ma, mb = np.quantile(ta, 0.5, **Q), np.quantile(tb_, 0.5, **Q)
    row["d_median_min"] = qfmt(ma - mb) if np.isfinite(ma) and np.isfinite(mb) else "nan"
    with np.errstate(invalid="ignore"):   # inf - inf when both medians are infeasible
        bm = np.quantile(ta[idx_a], 0.5, axis=1, **Q) - np.quantile(tb_[idx_b], 0.5, axis=1, **Q)
    if np.all(np.isfinite(bm)):
        lo, hi = ci(bm)
        row["d_median_lo"], row["d_median_hi"] = round(lo, 3), round(hi, 3)
    else:
        row["d_median_lo"] = row["d_median_hi"] = "nan"
    return row


def write(name, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT / name, "w") as fh:
        fh.write(",".join(keys) + "\n")
        for r in rows:
            fh.write(",".join(str(r.get(k, "")) for k in keys) + "\n")
    print(f"  wrote {name} ({len(rows)} rows)")


def checks(city, recs, dup):
    """Protocol Section 7: completeness, status counts, timeouts per cell, constant columns."""
    expected = {j[0] for j in jobs(N, M, K)}
    rows, fam = [], defaultdict(list)
    missing, extra = expected - recs.keys(), recs.keys() - expected
    for jid, r in recs.items():
        p = jid.split("|")
        key = {"main": 4, "full_charge_only": 4, "unlimited": 2, "range": 2, "sens": 3, "thin": None}[p[0]]
        fam["|".join(p[:key]) if key else f"thin|{p[1]}|{p[3]}"].append(r)
    for k, rs in sorted(fam.items()):
        st = Counter(r["status"] for r in rs)
        row = {"city": city, "cell": k, "n": len(rs), "ok": st["ok"], "infeasible": st["infeasible"],
               "timeout": st["timeout"], "other": len(rs) - st["ok"] - st["infeasible"] - st["timeout"],
               "timeout_over_1pct": st["timeout"] > 0.01 * len(rs),
               "max_solve_s": max(r["solve_s"] for r in rs)}
        ok = [r for r in rs if r["status"] == "ok"]
        for col in ("mission_s", "n_stops", "charge_s", "hospital"):
            vals = [r.get(col) for r in ok]
            row[f"{col}_missing"] = sum(v is None for v in vals)
            row[f"{col}_distinct"] = len(set(vals))
        rows.append(row)
    head = {"city": city, "records": len(recs), "duplicates": dup, "missing_jobs": len(missing),
            "unexpected_jobs": len(extra), **Counter(r["status"] for r in recs.values())}
    return head, rows


def density(city_obj):
    """Sites kept per subset and fraction (same draw as f3/experiment.py), total and inside the area."""
    sites = city_obj.sites
    pa = prep(city_obj.area)
    inside = np.array([pa.contains(Point(*s)) for s in sites])
    area_km2 = city_obj.area.area / 1e6
    out = {}
    for k in range(K):
        u = np.random.default_rng(1000 + k).random(len(sites))
        for f in FRACTIONS:
            keep = u < f
            out[(f, k)] = (int(keep.sum()), int((keep & inside).sum()))
    return out, len(sites), int(inside.sum()), area_km2


def main():
    OUT.mkdir(exist_ok=True)
    tables = defaultdict(list)
    rng = np.random.default_rng(BOOT_SEED)
    for city in CITIES:
        got = load(city)
        if got is None or len(got[0]) < len(jobs(N, M, K)):
            print(f"{city}: run not complete ({0 if got is None else len(got[0])} records), skipped")
            continue
        recs, dup = got
        print(f"{city}: {len(recs)} records")
        head, crow = checks(city, recs, dup)
        tables["checks_summary.csv"].append(head)
        tables["checks_cells.csv"].extend(crow)
        idx = rng.integers(0, N, size=(B, N))
        idx_pop = rng.integers(0, N, size=(B, N))
        idx_m = rng.integers(0, M, size=(B, M))
        c = City(city)
        dens, n_sites, n_in, area = density(c)
        tables["city_info.csv"].append({"city": city, "sites": n_sites, "sites_in_area": n_in,
                                        "area_km2": round(area, 2), "hospitals": len(c.hospitals),
                                        "hospitals_emergency": len(City(city, hospitals="emergency").hospitals)})
        tgt, pct = CITY_TARGET[city]

        # unlimited-battery control (5.5), one per configuration
        unl = {cf: times(recs, f"unlimited|{cf}", N) for cf in CONFIGS}
        for cf in CONFIGS:
            tables["unlimited.csv"].append({"city": city, "config": cf, **summary(unl[cf], idx)})
        # main grid (5.1), full-charge-only control (5.5), charging share and delay (Q4)
        for cf in CONFIGS:
            for s in SOC0:
                for te in TEMPS:
                    key = f"{cf}|{s}|{te}"
                    t = times(recs, f"main|{key}", N)
                    tf = times(recs, f"full_charge_only|{key}", N)
                    cell = {"city": city, "config": cf, "soc0": s, "temperature": te}
                    row = dict(cell, **summary(t, idx))
                    if tgt is not None:
                        row["city_target_min"], row["city_target_share"] = tgt, pct if pct else ""
                        row["ontime_city_target"] = round(float(np.mean(t <= tgt)), 4)
                        lo, hi = ci((t <= tgt).astype(float)[idx].mean(1))
                        row["ontime_city_target_lo"], row["ontime_city_target_hi"] = round(lo, 4), round(hi, 4)
                    tables["main_grid.csv"].append(row)
                    tables["full_charge_only.csv"].append(dict(cell, **summary(tf, idx), **diff(tf, t, idx, idx)))
                    # charging share and stops, feasible missions
                    ms = field(recs, f"main|{key}", N, "mission_s")
                    ch = field(recs, f"main|{key}", N, "charge_s")
                    ns = field(recs, f"main|{key}", N, "n_stops")
                    okm = np.isfinite(ms)
                    share = ch[okm] / ms[okm]
                    stop_share = (ch[okm] + ns[okm] * STOP_S) / ms[okm]
                    delay = (t - unl[cf])[okm]
                    tables["charging_delay.csv"].append(dict(
                        cell, n_feasible=int(okm.sum()),
                        frac_with_stop=round(float(np.mean(ns[okm] > 0)), 4),
                        mean_stops=round(float(ns[okm].mean()), 3), max_stops=int(ns[okm].max()),
                        median_charge_share=round(float(np.median(share)), 4),
                        mean_charge_share=round(float(share.mean()), 4),
                        median_stop_share=round(float(np.median(stop_share)), 4),
                        median_charge_min_with_stop=round(float(np.median(ch[okm][ns[okm] > 0]) / 60), 3)
                        if np.any(ns[okm] > 0) else "nan",
                        median_delay_min=round(float(np.median(delay)), 3),
                        p90_delay_min=round(float(np.quantile(delay, 0.9, **Q)), 3),
                        max_delay_min=round(float(delay.max()), 3),
                        frac_delay_over_1min=round(float(np.mean(delay > 1)), 4),
                        # ERC 2025: 3-6 % lower survival to discharge per minute of delay (reading, not a
                        # model), given only for short delays (protocol Section 11)
                        erc_reading_applied=bool(np.median(delay) <= ERC_MAX_DELAY_MIN),
                        survival_reading_lo_pct=round(3 * float(np.median(delay)), 2)
                        if np.median(delay) <= ERC_MAX_DELAY_MIN else "",
                        survival_reading_hi_pct=round(6 * float(np.median(delay)), 2)
                        if np.median(delay) <= ERC_MAX_DELAY_MIN else "",
                        min_delay_check=round(float(delay.min()), 4)))
                    for T in T_GRID:
                        tables["ontime_curves.csv"].append(dict(cell, T_min=T, p_ontime=round(float(np.mean(t <= T)), 4)))
            for T in T_GRID:
                tables["ontime_curves.csv"].append({"city": city, "config": cf, "soc0": "", "temperature": "unlimited",
                                                    "T_min": T, "p_ontime": round(float(np.mean(unl[cf] <= T)), 4)})

        # range frontier (5.2)
        tr = {r: times(recs, f"range|{r}", N) for r in RANGES_KM}
        for r in RANGES_KM:
            tables["range_frontier.csv"].append({"city": city, "range_km": r, **summary(tr[r], idx)})
        for T in TARGETS:
            p = np.array([np.mean(tr[r] <= T) for r in RANGES_KM])
            pb = np.array([(tr[r] <= T).astype(float)[idx].mean(1) for r in RANGES_KM])  # (R, B)
            tables["range_star.csv"].append({"city": city, "T_min": T, "R_star_km": interp_rstar(p),
                                             "R_star_lo": "", "R_star_hi": "",
                                             "p_unlimited_M300": round(float(np.mean(unl["M300"] <= T)), 4),
                                             **_rstar_ci(pb), **_rsat(tr, unl["M300"], T, idx)})

        # thinning (5.3): full network = first M missions of the main cell M*, 0.6, ref
        for cf in ("M300", "M100-L"):
            full = times(recs, f"main|{cf}|0.6|ref", N)[:M]
            row = {"city": city, "config": cf, "fraction": 1.0, "sites_mean": n_sites, "sites_in_area_mean": n_in,
                   "density_per_km2": round(n_in / area, 4)}
            for T in TARGETS:
                row[f"ontime_{T}"] = round(float(np.mean(full <= T)), 4)
                lo, hi = ci((full <= T).astype(float)[idx_m].mean(1))
                row[f"ontime_{T}_lo"], row[f"ontime_{T}_hi"] = round(lo, 4), round(hi, 4)
            row.update(_thin_extra_full(full, idx_m))
            row["interval"] = "bootstrap over missions"
            thin_rows = [row]
            for f in FRACTIONS:
                fr = {T: [] for T in TARGETS}
                med, infe = [], []
                for k in range(K):
                    t = times(recs, f"thin|{f}|{k}|{cf}", M)
                    for T in TARGETS:
                        fr[T].append(np.mean(t <= T))
                    med.append(np.quantile(t, 0.5, **Q))
                    infe.append(np.mean(np.isinf(t)))
                ns_ = np.array([dens[(f, k)] for k in range(K)])
                row = {"city": city, "config": cf, "fraction": f, "sites_mean": round(ns_[:, 0].mean(), 1),
                       "sites_in_area_mean": round(ns_[:, 1].mean(), 1),
                       "density_per_km2": round(ns_[:, 1].mean() / area, 4)}
                for T in TARGETS:
                    a = np.array(fr[T])
                    row[f"ontime_{T}"] = round(float(a.mean()), 4)
                    lo, hi = np.percentile(a, [2.5, 97.5])
                    row[f"ontime_{T}_lo"], row[f"ontime_{T}_hi"] = round(lo, 4), round(hi, 4)
                med, infe = np.array(med), np.array(infe)
                row["frac_infeasible"] = round(float(infe.mean()), 4)
                row["frac_infeasible_lo"], row["frac_infeasible_hi"] = (round(float(x), 4) for x in np.percentile(infe, [2.5, 97.5]))
                row["median_min"] = qfmt(np.quantile(med, 0.5, **Q))
                row["median_lo"], row["median_hi"] = qfmt(np.quantile(med, 0.025, **Q)), qfmt(np.quantile(med, 0.975, **Q))
                row["interval"] = "2.5-97.5 % over subsets"
                thin_rows.append(row)
            tables["thinning.csv"].extend(thin_rows)

        # sensitivities (5.4), each against its base cell
        base_t = {"M100-L": times(recs, "main|M100-L|0.6|jan", N), "M300": times(recs, "main|M300|0.6|jan", N)}
        for name, v, cell, _ in SENSITIVITIES:
            t = times(recs, f"sens|{name}|{v}", N)
            bt = base_t[cell["config"]]
            ix = idx_pop if name == "population" else idx
            row = {"city": city, "factor": name, "value": v, "base_cell": f"{cell['config']}|{cell['soc0']}|{cell['temperature']}",
                   "paired": name != "population", **summary(t, ix), **diff(t, bt, ix, idx)}
            tables["sensitivity.csv"].append(row)
        for cf, bt in base_t.items():
            tables["sensitivity.csv"].append({"city": city, "factor": "base", "value": "", "base_cell": f"{cf}|0.6|jan",
                                              "paired": "", **summary(bt, idx)})
    for name, rows in tables.items():
        write(name, rows)


def interp_rstar(p):
    """Smallest R with P >= 0.9, linear between the grid values (protocol Section 6)."""
    R = np.array(RANGES_KM, float)
    hit = np.nonzero(p >= 0.9)[0]
    if hit.size == 0:
        return f">{RANGES_KM[-1]}"
    j = hit[0]
    if j == 0:
        return f"<={RANGES_KM[0]}"
    return round(float(R[j - 1] + (0.9 - p[j - 1]) / (p[j] - p[j - 1]) * (R[j] - R[j - 1])), 3)


def _rstar_ci(pb):
    """Percentile interval of R* over the bootstrap; a resample with no R* in the grid
    counts as above the largest range, so a bound that falls there is reported as '>24'."""
    vals = [interp_rstar(pb[:, b]) for b in range(pb.shape[1])]
    num = np.array([np.inf if isinstance(v, str) and v.startswith(">") else
                    (RANGES_KM[0] if isinstance(v, str) else v) for v in vals], float)
    lo, hi = np.quantile(num, 0.025, **Q), np.quantile(num, 0.975, **Q)
    f = lambda x: f">{RANGES_KM[-1]}" if np.isinf(x) else round(float(x), 3)
    return {"R_star_lo": f(lo), "R_star_hi": f(hi), "R_star_boot_censored": int(np.isinf(num).sum())}


def _rsat(tr, t_unl, T, idx):
    """Saturation range (protocol Section 11): the smallest range of the grid at which the
    number of missions on time equals its unlimited-battery value, with a bootstrap interval."""
    def first(counts, c_unl):
        hit = np.nonzero(counts >= c_unl)[0]
        return RANGES_KM[hit[0]] if hit.size else np.inf
    c = np.array([np.sum(tr[r] <= T) for r in RANGES_KM])
    cb = np.array([(tr[r] <= T)[idx].sum(1) for r in RANGES_KM])            # (R, B)
    cub = (t_unl <= T)[idx].sum(1)
    boot = np.array([first(cb[:, b], cub[b]) for b in range(idx.shape[0])], float)
    f = lambda x: f">{RANGES_KM[-1]}" if np.isinf(x) else int(x)
    return {"R_sat_km": f(first(c, np.sum(t_unl <= T))),
            "R_sat_lo": f(np.quantile(boot, 0.025, **Q)), "R_sat_hi": f(np.quantile(boot, 0.975, **Q))}


def _thin_extra_full(t, idx_m):
    """Median and infeasible fraction of the full network (first M missions), bootstrap intervals."""
    tb = t[idx_m]
    inf_b = np.isinf(tb).mean(1)
    med_b = np.quantile(tb, 0.5, axis=1, **Q)
    return {"frac_infeasible": round(float(np.mean(np.isinf(t))), 4),
            "frac_infeasible_lo": round(float(np.percentile(inf_b, 2.5)), 4),
            "frac_infeasible_hi": round(float(np.percentile(inf_b, 97.5)), 4),
            "median_min": qfmt(np.quantile(t, 0.5, **Q)),
            "median_lo": qfmt(np.quantile(med_b, 0.025, **Q)), "median_hi": qfmt(np.quantile(med_b, 0.975, **Q))}


if __name__ == "__main__":
    main()
