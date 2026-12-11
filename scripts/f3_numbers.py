#!/usr/bin/env python3
"""Every number of the manuscript, read from the results files and written to
results/numbers_f3.json (the manifest) and, for LaTeX, to OUT/numbers_f3.tex (one macro per
number, used as \\V{key}) and OUT/tab_*.tex (table bodies).
Usage: python3 scripts/f3_numbers.py [OUT]   (OUT defaults to results/latex)"""
import csv, json, sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
TAB = RES / "f3_analysis"
sys.path.insert(0, str(ROOT / "f3"))
from cities import configuration, M300_MASS_KG  # noqa: E402
from design import RANGES_KM, FRACTIONS, SENSITIVITIES  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else RES / "latex"
CITIES = ["ghent", "amsterdam", "barcelona", "berlin", "lisbon"]
NAME = {"ghent": "Ghent", "amsterdam": "Amsterdam", "barcelona": "Barcelona", "berlin": "Berlin", "lisbon": "Lisbon"}
V = {}                                   # key -> formatted value (LaTeX)


def rows(name):
    return list(csv.DictReader(open(TAB / name)))


def put(key, value):
    assert key not in V, key
    V[key] = value


def f(x, d=1):
    return f"{float(x):.{d}f}"


def pct(x, d=1):
    return f"{100 * float(x):.{d}f}"


def rng_pct(vals, d=1):
    return f"{pct(min(vals), d)}--{pct(max(vals), d)}"


def rng_f(vals, d=1):
    return f"{f(min(vals), d)}--{f(max(vals), d)}"


def by(table, **kw):
    out = [r for r in table if all(str(r[k]) == str(v) for k, v in kw.items())]
    assert len(out) == 1, (kw, len(out))
    return out[0]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    main_g, unl, cd = rows("main_grid.csv"), rows("unlimited.csv"), rows("charging_delay.csv")
    rs, rf, th, sens, info = rows("range_star.csv"), rows("range_frontier.csv"), rows("thinning.csv"), \
        rows("sensitivity.csv"), rows("city_info.csv")
    temps = json.load(open(ROOT / "charging" / "city_temperatures.json"))["cities"]
    vf = RES / "solver_verification.json"
    ver = json.load(open(vf)) if vf.exists() else {}
    mp = json.load(open(ROOT / "routing" / "mission_params.json"))

    # --- design and computation
    put("N", "1000"); put("M", "100"); put("K", "100"); put("Bboot", "2000")
    put("nSites", f"{sum(int(by(info, city=c)['sites']) for c in CITIES):,}".replace(",", "{,}"))
    solves, solve_s = 0, []
    ontime_stops = {(c, cf): [0, 0] for c in CITIES for cf in ("M300", "M100-L")}
    for c in CITIES:
        for line in open(RES / f"f3_{c}.jsonl"):
            r = json.loads(line)
            solves += 1
            p = r["job"].split("|")
            if p[0] == "main" and p[2:4] == ["0.6", "ref"] and p[1] in ("M300", "M100-L") and int(p[4]) < 100 \
                    and r["status"] == "ok" and r["mission_s"] <= 15 * 60:
                ontime_stops[(c, p[1])][0] += 1
                ontime_stops[(c, p[1])][1] += r["n_stops"] > 0
            if not r["job"].startswith("unlimited"):
                solve_s.append(r["solve_s"])
    s = np.array(solve_s)
    put("nSolves", f"{solves:,}".replace(",", "{,}"))
    put("solveMedian", f(np.median(s), 2)); put("solveMax", f(s.max(), 1))
    put("solveP99", f(np.percentile(s, 99), 1)); put("cpuHours", f(s.sum() / 3600, 0))
    put("timeouts", "0")

    # --- solver verification
    # a block not yet run leaves its macros undefined, and LaTeX stops on them
    for k, name in (("vA", "python_vs_brute_2pct"), ("vB", "python_vs_brute_1pct")):
        if name in ver:
            d = ver[name]
            put(f"{k}n", str(d["instances"])); put(f"{k}agree", str(d["agree"]))
            put(f"{k}feas", str(d["feasible"])); put(f"{k}stops", str(d["with_stops"]))
    if "cpp_vs_python" in ver:
        cc = ver["cpp_vs_python"]
        put("vCn", str(cc["instances"])); put("vCtime", str(cc["same_time"])); put("vCroute", str(cc["same_route"]))
        put("vCbf", str(cc["brute_checked"])); put("vCbfagree", str(cc["brute_agree"]))

    # --- drones and charging
    for cf, key in (("M300", "Mthree"), ("M100-S", "Ms"), ("M100-L", "Ml")):
        c = configuration(cf, 1.0, 1.5)
        put(f"{key}pack", f(c["pack_wh"], 1)); put(f"{key}speed", f(c["speed_mps"], 0))
        put(f"{key}whkm", f(c["wh_per_m"] * 1000, 2)); put(f"{key}whkmL", f(c["wh_per_m_loaded"] * 1000, 2))
        put(f"{key}rangeE", f(c["pack_wh"] * (1 - mp["reserve_soc"]["base"]) / c["wh_per_m"] / 1000, 1))
    tab = [x for x in csv.DictReader(open(ROOT / "charging" / "m300_charge_function.csv"))]
    t = {round(float(x["soc"]), 3): float(x["t_from_empty_s"]) / 60 for x in tab}
    put("chgMthreeTwentyNinety", f(t[0.9] - t[0.2], 1)); put("chgMthreeFull", f(t[1.0] - t[0.0], 1))
    put("chgMthreeTwentyNinetyErr", f(100 * ((t[0.9] - t[0.2]) / 30 - 1), 0))
    put("chgMthreeFullErr", f(100 * ((t[1.0] - t[0.0]) / 60 - 1), 0))
    for k, fn in (("chgMs", "m100_charge_summary_TB47D_100W.json"), ("chgMl", "m100_charge_summary_TB48D_180W.json")):
        d = json.load(open(ROOT / "charging" / fn))
        key20 = next(x for x in d if "20" in x and "90" in x)
        put(f"{k}TwentyNinety", f(d[key20], 1))
    put("stopMin", f(mp["stop_overhead_s"]["base"] / 60, 0)); put("pickupMin", f(mp["pickup_s"]["base"] / 60, 0))
    put("reservePct", f(100 * mp["reserve_soc"]["base"], 0))

    # --- cities
    lines = []
    for c in CITIES:
        i, tp = by(info, city=c), temps[c]
        put(f"{c}Sites", i["sites"]); put(f"{c}Area", f(i["area_km2"], 0))
        put(f"{c}Hosp", i["hospitals"]); put(f"{c}HospEm", i["hospitals_emergency"])
        dens = int(i["sites_in_area"]) / float(i["area_km2"])
        put(f"{c}Dens", f(dens, 2)); put(f"{c}Tjan", f(tp["jan_mean_min_C"], 1))
        put(f"{c}Cap", f(tp["battery_factors_at_jan_mean_min"]["capacity"], 2))
        lines.append(f"{NAME[c]} & {i['sites']} & {f(i['area_km2'], 0)} & {f(dens, 2)} & {i['hospitals']} ({i['hospitals_emergency']}) "
                     f"& ${f(tp['jan_mean_min_C'], 1)}$ & {f(tp['battery_factors_at_jan_mean_min']['capacity'], 2)} \\\\")
    (OUT / "tab_cities.tex").write_text("\n".join(x for x in lines if x) + "\n\\bottomrule\n")

    # --- main results table: unlimited M300 and the three drones at charge 0.6 in January
    def cell(r, k, d=1, p=True):
        g = (lambda x: pct(x, d)) if p else (lambda x: x if x == "inf" else f(x, d))
        kb = "median" if k == "median_min" else k
        v, lo, hi = r[k], r.get(f"{kb}_lo"), r.get(f"{kb}_hi")
        if not p and v == "inf":
            return r"$>$max"
        if lo in (None, ""):
            return g(v)
        return f"{g(v)} ({g(lo)}--{g(hi) if hi != 'inf' else '$>$max'})"
    lines = []
    for c in CITIES:
        u = by(unl, city=c, config="M300")
        lines.append(f"\\multirow{{4}}{{*}}{{{NAME[c]}}} & M300, unlimited battery & {pct(u['frac_infeasible'])} & "
                     f"{cell(u, 'median_min', 1, False)} & {cell(u, 'ontime_10')} & {cell(u, 'ontime_15')} \\\\")
        for cf in ("M300", "M100-L", "M100-S"):
            r = by(main_g, city=c, config=cf, soc0="0.6", temperature="jan")
            lines.append(f" & {cf} & {pct(r['frac_infeasible'])} & {cell(r, 'median_min', 1, False)} & "
                         f"{cell(r, 'ontime_10')} & {cell(r, 'ontime_15')} \\\\")
        lines.append("\\midrule" if c != CITIES[-1] else "")
    (OUT / "tab_main.tex").write_text("\n".join(x for x in lines if x) + "\n\\bottomrule\n")

    # --- headline ranges
    u10 = [float(by(unl, city=c, config="M300")["ontime_10"]) for c in CITIES]
    u15 = [float(by(unl, city=c, config="M300")["ontime_15"]) for c in CITIES]
    u8 = [float(by(unl, city=c, config="M300")["ontime_8"]) for c in CITIES]
    put("unlTenRange", rng_pct(u10)); put("unlFifteenRange", rng_pct(u15)); put("unlEightRange", rng_pct(u8))
    put("unlFifteenMax", pct(max(u15)))
    for c in CITIES:
        u = by(unl, city=c, config="M300")
        for T in (8, 10, 15):
            put(f"{c}UnlOn{T}", pct(u[f"ontime_{T}"]))
        put(f"{c}UnlMedian", f(u["median_min"], 1))
        um = by(unl, city=c, config="M100-L")
        put(f"{c}UnlMhMedian", f(um["median_min"], 1))
    put("unlMedianRange", rng_f([float(by(unl, city=c, config="M300")["median_min"]) for c in CITIES]))
    put("unlMhMedianRange", rng_f([float(by(unl, city=c, config="M100-L")["median_min"]) for c in CITIES]))
    for cf, key in (("M300", "Mthree"), ("M100-L", "Ml"), ("M100-S", "Ms")):
        rr = [by(main_g, city=c, config=cf, soc0="0.6", temperature="jan") for c in CITIES]
        med = [float(r["median_min"]) for r in rr if r["median_min"] != "inf"]
        put(f"{key}MedRange", rng_f(med, 0) if cf != "M300" else rng_f(med, 1))
        put(f"{key}InfRange", rng_pct([float(r["frac_infeasible"]) for r in rr]))
        put(f"{key}OnFifteenRange", rng_pct([float(r["ontime_15"]) for r in rr]))
        put(f"{key}OnTenRange", rng_pct([float(r["ontime_10"]) for r in rr]))
    # gap between M300 at 0.6 in January and its unlimited curve
    gaps = [float(by(unl, city=c, config="M300")["ontime_15"]) - float(by(main_g, city=c, config="M300", soc0="0.6", temperature="jan")["ontime_15"]) for c in CITIES]
    put("MthreeGapFifteenMax", f"{100 * max(gaps):.1f}")
    # city targets
    put("berlinTargetOn", pct(by(unl, city="berlin", config="M300")["ontime_10"]))
    put("amsterdamTargetOn", pct(by(unl, city="amsterdam", config="M300")["ontime_15"]))
    put("ghentTargetOn", pct(by(unl, city="ghent", config="M300")["ontime_15"]))
    put("lisbonTargetOn", pct(by(unl, city="lisbon", config="M300")["ontime_8"]))
    # soc 1.0, reference: M100 fraction feasible, for the feasibility statement
    for cf, key in (("M100-L", "Ml"), ("M100-S", "Ms")):
        put(f"{key}InfFullRange", rng_pct([float(by(main_g, city=c, config=cf, soc0="1.0", temperature="ref")["frac_infeasible"]) for c in CITIES]))
        put(f"{key}InfLowRange", rng_pct([float(by(main_g, city=c, config=cf, soc0="0.3", temperature="jan")["frac_infeasible"]) for c in CITIES]))

    # --- charging share and delay (January)
    for cf, key in (("M300", "Mthree"), ("M100-L", "Ml"), ("M100-S", "Ms")):
        for s0, sk in (("1.0", "Full"), ("0.6", "Mid"), ("0.3", "Low")):
            rr = [by(cd, city=c, config=cf, soc0=s0, temperature="jan") for c in CITIES]
            put(f"{key}{sk}DelayRange", rng_f([float(r["median_delay_min"]) for r in rr]))
            put(f"{key}{sk}ShareRange", rng_pct([float(r["median_charge_share"]) for r in rr], 0))
            put(f"{key}{sk}StopRange", rng_pct([float(r["frac_with_stop"]) for r in rr], 0))
    for c in CITIES:
        r = by(cd, city=c, config="M300", soc0="0.6", temperature="jan")
        put(f"{c}MthreeMidDelay", f(r["median_delay_min"], 1)); put(f"{c}MthreeMidDelayPninety", f(r["p90_delay_min"], 1))
        r = by(cd, city=c, config="M100-L", soc0="0.6", temperature="jan")
        put(f"{c}MlMidDelay", f(r["median_delay_min"], 1))
    r = by(cd, city="amsterdam", config="M300", soc0="0.6", temperature="jan")
    put("amsErcLo", f(r["survival_reading_lo_pct"], 1)); put("amsErcHi", f(r["survival_reading_hi_pct"], 1))
    applied = [r for r in cd if r["erc_reading_applied"] == "True" and float(r["median_delay_min"]) > 0]
    put("ercMaxLo", f(max(float(r["survival_reading_lo_pct"]) for r in applied), 0))
    put("ercMaxHi", f(max(float(r["survival_reading_hi_pct"]) for r in applied), 0))
    put("ercMaxDelay", f(10, 0))

    # --- full-charge-only control, reference cell
    fco = rows("full_charge_only.csv")
    for cf, key in (("M100-L", "fcoMlMid"), ("M100-S", "fcoMsMid")):
        put(key, rng_f([float(by(fco, city=c, config=cf, soc0="0.6", temperature="jan")["d_median_min"]) for c in CITIES], 0))

    # --- range frontier
    put("rStarAbove", str(sum(r["R_star_km"].startswith(">") for r in rs))); put("rStarPairs", str(len(rs)))
    r = by(rs, city="lisbon", T_min="15")
    put("lisbonRstar", f(r["R_star_km"], 1)); put("lisbonRstarLo", f(r["R_star_lo"], 1)); put("lisbonRstarHi", f(r["R_star_hi"], 1))
    for T in (8, 10, 15):
        vals = {r["R_sat_km"] for r in rs if r["T_min"] == str(T)}
        assert len(vals) == 1, vals
        put(f"rSat{T}", vals.pop())
        c3 = configuration("M300", 1.0, 1.5)
        put(f"rBound{T}", f(c3["speed_mps"] * (T - mp["pickup_s"]["base"] / 60) * 60 * c3["wh_per_m_loaded"] / c3["wh_per_m"] / 1000, 1))
    put("rTwoInfRange", rng_pct([float(by(rf, city=c, range_km="2")["frac_infeasible"]) for c in CITIES]))
    put("rSixInfMax", pct(max(float(by(rf, city=c, range_km="6")["frac_infeasible"]) for c in CITIES)))
    put("MthreeRangeNative", f(configuration("M300", 1.0, 1.5)["pack_wh"] * (1 - mp["reserve_soc"]["base"]) / configuration("M300", 1.0, 1.5)["wh_per_m"] / 1000, 1))

    # --- thinning (M100-L)
    full = {c: by(th, city=c, config="M100-L", fraction="1.0") for c in CITIES}
    tenth = {c: by(th, city=c, config="M100-L", fraction="0.1") for c in CITIES}
    nl = [c for c in CITIES if c != "lisbon"]
    put("thinInfFullRange", rng_pct([float(full[c]["frac_infeasible"]) for c in nl]))
    put("thinInfTenthRange", rng_pct([float(tenth[c]["frac_infeasible"]) for c in nl]))
    put("thinLisbonInfTenth", pct(tenth["lisbon"]["frac_infeasible"]))
    put("thinMedIncRange", rng_f([float(tenth[c]["median_min"]) - float(full[c]["median_min"]) for c in CITIES], 0))
    put("berlinThinMedFull", f(full["berlin"]["median_min"], 0)); put("berlinThinMedTenth", f(tenth["berlin"]["median_min"], 0))
    d3 = []
    for c in CITIES:
        m = [float(by(th, city=c, config="M300", fraction=str(x))["median_min"]) for x in (0.1, 0.25, 0.5, 0.75)]
        d3.append(max(m) - min(m))
    put("thinMthreeMedSpread", f(max(d3), 2))
    # on-time fraction at 15 min: spread over every fraction, the full network included; every
    # thinned mean must lie inside the bootstrap interval of the full network
    o15 = []
    for c in CITIES:
        for cf in ("M300", "M100-L"):
            v = [float(by(th, city=c, config=cf, fraction=x)["ontime_15"]) for x in ("1.0",) + tuple(map(str, FRACTIONS))]
            o15.append(max(v) - min(v))
            fu = by(th, city=c, config=cf, fraction="1.0")
            assert all(float(fu["ontime_15_lo"]) <= x <= float(fu["ontime_15_hi"]) for x in v[1:]), (c, cf, v, fu)
    put("thinOnFifteenSpread", pct(max(o15)))
    # missions on time within 15 min in the full network (first M missions of the main cell, 0.6, ref)
    # and how many of them stop to charge; only those can be slowed down by removing sites
    for cf, key in (("M300", "Mthree"), ("M100-L", "Ml")):
        tot = sum(ontime_stops[(c, cf)][0] for c in CITIES); st = sum(ontime_stops[(c, cf)][1] for c in CITIES)
        put(f"thin{key}OnTime", str(tot)); put(f"thin{key}OnTimeStops", str(st))
    assert sum(ontime_stops[(c, "M300")][1] for c in CITIES) == 0
    put("densTenthRange", rng_f([float(tenth[c]["density_per_km2"]) for c in CITIES], 2))
    put("densFullRange", rng_f([float(full[c]["density_per_km2"]) for c in CITIES], 2))

    # --- sensitivity table (M100-L base unless noted): change in median time, min
    label = {("reserve", "0.1"): "Reserve 10\\,\\%", ("reserve", "0.3"): "Reserve 30\\,\\%",
             ("stop_s", "60"): "Stop overhead 1 min", ("stop_s", "180"): "Stop overhead 3 min",
             ("stop_s", "300"): "Stop overhead 5 min", ("pickup_s", "60"): "Pickup 1 min",
             ("pickup_s", "180"): "Pickup 3 min", ("pickup_s", "300"): "Pickup 5 min",
             ("grid", "0.01"): "Charging grid 1\\,\\%", ("register", "osm+ocm"): "OSM + Open Charge Map",
             ("hospitals", "emergency"): "Emergency hospitals only", ("population", "ghs"): "GHS-POP destinations$^\\dagger$",
             ("warming_s", "300"): "Warming +5 min per stop", ("warming_s", "600"): "Warming +10 min per stop",
             ("payload_kg", "0.5"): "M300 payload 0.5 kg$^\\ast$", ("payload_kg", "2.0"): "M300 payload 2.0 kg$^\\ast$",
             ("mass_exponent", "1.46"): "Mass exponent 1.46$^\\ast$", ("mass_exponent", "1.65"): "Mass exponent 1.65$^\\ast$"}
    lines = []
    base_l = [by(sens, city=c, factor="base", base_cell="M100-L|0.6|jan") for c in CITIES]
    base_3 = [by(sens, city=c, factor="base", base_cell="M300|0.6|jan") for c in CITIES]
    lines.append("Base median, M100-L (min) & " + " & ".join(f(r["median_min"], 1) for r in base_l) + " \\\\")
    lines.append("Base median, M300$^\\ast$ (min) & " + " & ".join(f(r["median_min"], 1) for r in base_3) + " \\\\ \\midrule")
    for name, v, cellb, _ in SENSITIVITIES:
        vv = str(v)
        rr = [by(sens, city=c, factor=name, value=vv) for c in CITIES]
        def g(r):
            d, lo, hi = r["d_median_min"], r["d_median_lo"], r["d_median_hi"]
            if d == "nan":
                return "--"
            sig = lo != "nan" and (float(lo) > 0 or float(hi) < 0)
            s_ = f"${float(d):+.1f}$"
            return s_ if sig else f"({s_})"
        lines.append(f"{label[(name, vv)]} & " + " & ".join(g(r) for r in rr) + " \\\\")
    (OUT / "tab_sens.tex").write_text("\n".join(x for x in lines if x) + "\n\\bottomrule\n")
    s_ = {(r["city"], r["factor"], r["value"]): r for r in sens}
    put("sensWarmTenMax", f(max(float(s_[(c, "warming_s", "600")]["d_median_min"]) for c in CITIES), 1))
    put("sensEmAms", f(s_[("amsterdam", "hospitals", "emergency")]["d_median_min"], 1))
    put("sensOcmRange", rng_f([float(s_[(c, "register", "osm+ocm")]["d_median_min"]) for c in CITIES]))
    ocm = [float(s_[(c, "register", "osm+ocm")]["d_median_min"]) for c in CITIES]
    put("sensOcmMaxShort", f(-min(ocm), 1)); put("sensOcmMaxLong", f(max(max(ocm), 0.0), 1))
    put("sensOcmMaxLongS", f(60 * max(max(ocm), 0.0), 1))
    assert max(ocm) <= 0, "text: adding Open Charge Map lengthens the median in none of the cities"
    # text: the GHS-POP destinations give no change whose interval excludes zero
    assert all(float(s_[(c, "population", "ghs")]["d_median_lo"]) <= 0 <= float(s_[(c, "population", "ghs")]["d_median_hi"]) for c in CITIES)
    put("sensGridMax", f(max(float(s_[(c, "grid", "0.01")]["d_median_min"]) for c in CITIES), 1))

    # --- illustrative mission (f3/example_mission.py)
    ex = json.load(open(TAB / "example_mission.json"))
    put("exMission", f(ex["mission_min"], 1)); put("exUnl", f(ex["unlimited_min"], 1))
    put("exStops", str(ex["n_stops"])); put("exCharge", f(ex["charge_min"], 1))
    put("exSoutOne", f(ex["stops"][0]["soc_out_pct"], 1)); put("exSoutTwo", f(ex["stops"][1]["soc_out_pct"], 1))
    assert ex["n_stops"] == 2 and ex["mission_min"] == ex["cell_median_min"]

    # --- position of the drone (protocol Section 11, 8 December 2026; f3/analyze_positioning.py).
    # Optional: if a table is missing its macros stay undefined and LaTeX stops on them.
    if (TAB / "positioning_dispatch.csv").exists() and \
            {r["city"] for r in rows("positioning_dispatch.csv")} == set(CITIES):
        positioning()

    # --- planar distances against geodesic ones (scripts/projection_error.py)
    pe = rows("projection_error.csv")
    put("projErrMax", f(max(float(r["max_abs_error_pct"]) for r in pe), 1))
    put("projErrMaxCity", NAME[max(pe, key=lambda r: float(r["max_abs_error_pct"]))["city"]])
    # --- pack energy and mass. DJI M300 User Manual v4.0: TB60, 274 Wh each, two per flight.
    # DJI M100 User Manual v1.6, pp. 60-61: TB47D 600 g, TB48D 676 g.
    dji_m300_wh = 2 * 274.0
    put("MthreePackDji", f(dji_m300_wh, 0))
    put("MthreePackBelow", f(100 * (1 - configuration("M300", 1.0, 1.5)["pack_wh"] / dji_m300_wh), 1))
    assert abs(configuration("M300", 1.0, 1.5)["pack_wh"] - 532.5) < 1e-9   # 11.87 Ah x 44.86 V, companion study
    # reference take-off mass of the M300 consumption scaling: airframe without batteries (3.6 kg)
    # plus two TB60 batteries (1.35 kg each), DJI M300 RTK User Manual v4.0, pp. 103 and 105
    assert abs(M300_MASS_KG - (3.6 + 2 * 1.35)) < 1e-9
    put("MthreeRefMass", f(M300_MASS_KG, 1))
    tb47, tb48, m_low = 0.600, 0.676, 3.68          # m_low: lightest take-off mass of the M100 flights
    put("tbMassDiff", f(1000 * (tb48 - tb47), 0))
    put("tbMassEffect", f(100 * (((m_low + tb48 - tb47) / m_low) ** 1.5 - 1), 0))

    # --- write
    json.dump(V, open(RES / "numbers_f3.json", "w"), indent=1, ensure_ascii=False)
    with open(OUT / "numbers_f3.tex", "w") as fh:
        fh.write("% Generated by repositorio/scripts/f3_numbers.py from repositorio/results. Do not edit.\n")
        for k, v in V.items():
            fh.write(f"\\expandafter\\def\\csname v@{k}\\endcsname{{{v}}}\n")
    print(f"{len(V)} numbers; tables: tab_cities, tab_main, tab_sens -> {OUT}")


def positioning():
    hos, non, spd, dsp, emg = (rows(f"positioning_{k}.csv") for k in ("hospital", "nonet", "speed", "dispatch", "emergency"))
    chk = rows("positioning_checks.csv")
    assert all(int(r["records"]) == int(r["expected"]) and int(r["duplicates"]) == 0 for r in chk), chk
    DL = "1"                                                        # reference: call to dispatch (min); pickup is in the mission
    put("posDelay", DL); put("posDelayMax", "3")
    nm = {"M300": "Mthree", "M100-S": "Ms", "M100-L": "Ml"}
    for cf, k in nm.items():
        for T in (8, 10, 15):
            v = [float(by(dsp, city=c, config=cf, soc0="1.0", temperature="jan", delay_min=DL)[f"ontime_{T}"]) for c in CITIES]
            put(f"posH{k}On{T}", rng_pct(v))
            v0 = [float(by(dsp, city=c, config=cf, soc0="1.0", temperature="jan", delay_min="0")[f"ontime_{T}"]) for c in CITIES]
            put(f"posH{k}On{T}NoDelay", rng_pct(v0))
        r = [by(hos, city=c, scenario="hosp", config=cf, soc0="1.0", temperature="jan") for c in CITIES]
        put(f"posH{k}Stops", rng_pct([float(x["frac_with_stops"]) for x in r]))
        put(f"posH{k}Inf", rng_pct([float(x["frac_infeasible"]) for x in r]))
        put(f"posH{k}Med", rng_f([float(by(dsp, city=c, config=cf, soc0="1.0", temperature="jan", delay_min=DL)["median_min"]) for c in CITIES]))
        rn = [by(hos, city=c, scenario="hospnonet", config=cf, soc0="1.0", temperature="jan") for c in CITIES]
        put(f"posHNonet{k}Inf", rng_pct([float(x["frac_infeasible"]) for x in rn]))
        put(f"posHNonet{k}On15", rng_pct([float(x["ontime_15"]) for x in rn]))
        put(f"posHNet{k}On15", rng_pct([float(x["ontime_15"]) for x in r]))
        r6 = [by(hos, city=c, scenario="hosp", config=cf, soc0="0.6", temperature="jan") for c in CITIES]
        put(f"posH{k}SixOn15", rng_pct([float(x["ontime_15"]) for x in r6]))
        put(f"posH{k}SixStops", rng_pct([float(x["frac_with_stops"]) for x in r6]))
    # city targets, M300 from the hospital, full charge, January, reference delay
    for c in ("berlin", "amsterdam", "ghent", "lisbon"):
        r = by(dsp, city=c, config="M300", soc0="1.0", temperature="jan", delay_min=DL)
        put(f"{c}PosTarget", pct(r["ontime_city_target"]))
        put(f"{c}PosTargetLo", pct(r["ontime_city_target_lo"])); put(f"{c}PosTargetHi", pct(r["ontime_city_target_hi"]))
        r3 = by(dsp, city=c, config="M300", soc0="1.0", temperature="jan", delay_min="3")
        put(f"{c}PosTargetThree", pct(r3["ontime_city_target"]))
    # paired gain against the uniform origin, M300, full charge, January, no added delay
    for T in (10, 15):
        g = [by(hos, city=c, scenario="hosp", config="M300", soc0="1.0", temperature="jan") for c in CITIES]
        put(f"posGainMthree{T}", rng_f([100 * float(x[f"vs_origin_d_ontime_{T}"]) for x in g], 1))
        assert all(float(x[f"vs_origin_d_ontime_{T}_lo"]) > 0 for x in g)
    # speed against position, unlimited battery
    for v in (15, 20):
        for T in (10, 15):
            put(f"posSpeedO{v}On{T}", rng_pct([float(by(spd, city=c, origin="uniform", speed_mps=str(v), delay_min="0")[f"ontime_{T}"]) for c in CITIES]))
    put("posSpeedBerlinO20On10", pct(by(spd, city="berlin", origin="uniform", speed_mps="20", delay_min="0")["ontime_10"]))
    for v in (6, 11):
        for T in (10, 15):
            put(f"posSpeedH{v}On{T}", rng_pct([float(by(spd, city=c, origin="hospital", speed_mps=str(v), delay_min="0")[f"ontime_{T}"]) for c in CITIES]))
    # city targets at the reference delay, unlimited battery: random position at 20 m/s, hospital at 6 m/s
    frac = {"berlin": 0.90, "amsterdam": 0.95, "ghent": 0.90}
    for c in ("berlin", "amsterdam", "ghent", "lisbon"):
        u20 = by(spd, city=c, origin="uniform", speed_mps="20", delay_min=DL)
        h6 = by(spd, city=c, origin="hospital", speed_mps="6", delay_min=DL)
        h11 = by(spd, city=c, origin="hospital", speed_mps="11", delay_min=DL)
        put(f"{c}SpeedTwentyTarget", pct(u20["ontime_city_target"]))
        put(f"{c}HospSixTarget", pct(h6["ontime_city_target"]))
        # waiting at the hospital at 11 m/s beats a random position at 20 m/s (disjoint intervals),
        # except in Ghent, where both meet the target
        if c == "ghent":
            assert min(float(h11["ontime_city_target_lo"]), float(u20["ontime_city_target_lo"])) > frac[c]
        else:
            assert float(h11["ontime_city_target_lo"]) > float(u20["ontime_city_target_hi"]), c
    # wording checks: at 20 m/s from a random position only Ghent meets its target; Berlin needs 11 m/s at the hospital
    assert float(by(spd, city="ghent", origin="uniform", speed_mps="20", delay_min=DL)["ontime_city_target_lo"]) > frac["ghent"]
    for c in ("amsterdam", "berlin"):
        assert float(by(spd, city=c, origin="uniform", speed_mps="20", delay_min=DL)["ontime_city_target_hi"]) < frac[c], c
    assert float(by(spd, city="berlin", origin="hospital", speed_mps="6", delay_min=DL)["ontime_city_target_hi"]) < frac["berlin"]
    for c in frac:   # the M300 at the hospital meets every target with the reference delay; Berlin misses with 3 min
        assert float(by(dsp, city=c, config="M300", soc0="1.0", temperature="jan", delay_min=DL)["ontime_city_target_lo"]) > frac[c], c
    assert float(by(dsp, city="berlin", config="M300", soc0="1.0", temperature="jan", delay_min="3")["ontime_city_target"]) < frac["berlin"]
    assert all(float(by(hos, city=c, scenario="hosp", config="M300", soc0="1.0", temperature="jan")["frac_with_stops"]) == 0 for c in CITIES)
    assert all(float(by(non, city=c, config="M300", soc0="0.6", temperature="jan")["frac_infeasible_network"]) == 0 for c in CITIES)
    # only the hospitals with an emergency department (M300, full charge, January)
    for c in CITIES:
        r = by(emg, city=c, delay_min=DL)
        assert float(r["frac_infeasible"]) == 0 and float(r["frac_with_stops"]) == 0, c
        put(f"{c}HospEmergN", r["n_hospitals"]); put(f"{c}HospBaseN", r["n_hospitals_base"])
        if r["ontime_city_target"]:
            put(f"{c}EmergTarget", pct(r["ontime_city_target"]))
            put(f"{c}EmergTargetLo", pct(r["ontime_city_target_lo"])); put(f"{c}EmergTargetHi", pct(r["ontime_city_target_hi"]))
    for c in ("ghent", "berlin"):          # still met with the emergency hospitals only
        assert float(by(emg, city=c, delay_min=DL)["ontime_city_target_lo"]) > frac[c], c
    assert float(by(emg, city="amsterdam", delay_min=DL)["ontime_city_target_hi"]) < frac["amsterdam"]
    # no network from the uniform origin
    for cf, k in (("M100-L", "Ml"), ("M100-S", "Ms"), ("M300", "Mthree")):
        for sc, sk in (("1.0", "Full"), ("0.6", "Six")):
            r = [by(non, city=c, config=cf, soc0=sc, temperature="jan") for c in CITIES]
            put(f"nonet{k}{sk}Inf", rng_pct([float(x["frac_infeasible_nonet"]) for x in r]))
            put(f"nonet{k}{sk}InfNet", rng_pct([float(x["frac_infeasible_network"]) for x in r]))
            put(f"nonet{k}{sk}InfMax", pct(max(float(x["frac_infeasible_nonet"]) for x in r), 0))
    # table: on-time within 10 and 15 min, all with the reference dispatch and take-off delay
    lines = []
    for c in CITIES:
        cells = []
        u11 = by(spd, city=c, origin="uniform", speed_mps="11", delay_min=DL)
        u20 = by(spd, city=c, origin="uniform", speed_mps="20", delay_min=DL)
        h3 = by(dsp, city=c, config="M300", soc0="1.0", temperature="jan", delay_min=DL)
        hl = by(dsp, city=c, config="M100-L", soc0="1.0", temperature="jan", delay_min=DL)
        for r in (u11, u20, h3, hl):
            cells += [pct(r["ontime_10"], 0), pct(r["ontime_15"], 0)]
        lines.append(f"{NAME[c]} & " + " & ".join(cells) + " \\\\")
    (OUT / "tab_pos.tex").write_text("\n".join(lines) + "\n\\bottomrule\n")


if __name__ == "__main__":
    main()
