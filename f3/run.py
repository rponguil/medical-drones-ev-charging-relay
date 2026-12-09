"""Solve one mission of the five-city experiment and return a flat record."""
import json, sys, time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "routing"))
from labels import Params, ChargingFunction  # noqa: E402
from labels_fast import solve  # noqa: E402  (C++ core; labels.solve is the reference, see test_labels_core.py)
from cities import configuration, charging_table, city_jan_capacity  # noqa: E402

MP = json.load(open(ROOT / "routing" / "mission_params.json"))
DEADLINE_S = 300


def mission_record(city, o, d, config, soc0, temperature, sites=None, reserve=None, stop_s=None,
                   pickup_s=None, grid_step=0.005, payload_kg=1.0, mass_exponent=1.5, full_charge_only=False,
                   warming_s=0.0, range_km=None, unlimited=False):
    """temperature: 'ref' (25 C) or 'jan' (city January mean daily minimum).
    range_km: usable range at full charge (empty, down to the reserve), set by scaling the
    pack energy; charging times scale with it, so charging power is unchanged (protocol 5.2).
    unlimited: no energy constraint, minimum flight time via the best hospital (protocol 5.5)."""
    cfg = configuration(config, payload_kg, mass_exponent)
    if temperature == "ref":
        cap, charge_T = 1.0, 25.0
    else:
        cap, t_jan = city_jan_capacity(city.name)
        charge_T = max(t_jan, cfg["charge_threshold_C"])
    s, tt = charging_table(cfg["table"], charge_T)
    reserve = MP["reserve_soc"]["base"] if reserve is None else reserve
    pack = cfg["pack_wh"] * cap
    if range_km is not None:
        new_pack = range_km * 1000.0 * cfg["wh_per_m"] / (1.0 - reserve)
        tt = np.asarray(tt) * (new_pack / pack)
        pack = new_pack
    T = ChargingFunction(s, tt)
    grid = [round(grid_step * k, 4) for k in range(int(round(1 / grid_step)) + 1)]
    if full_charge_only:
        grid = [1.0]
    p = Params(speed_mps=cfg["speed_mps"], wh_per_m=cfg["wh_per_m"], wh_per_m_loaded=cfg["wh_per_m_loaded"],
               pack_wh=pack, reserve_soc=reserve,
               stop_overhead_s=(MP["stop_overhead_s"]["base"] if stop_s is None else stop_s) + warming_s,
               pickup_s=MP["pickup_s"]["base"] if pickup_s is None else pickup_s, soc_grid=grid)
    st = city.sites if sites is None else sites
    pts = {"O": tuple(o), "D": tuple(d)}
    hs = []
    for j, h in enumerate(city.hospitals):
        pts[f"H{j}"] = tuple(h); hs.append(f"H{j}")
    for j, x in enumerate(st):
        pts[f"S{j}"] = tuple(x)
    stations = {f"S{j}" for j in range(len(st))}
    t0 = time.time()
    if unlimited:
        H = np.asarray(city.hospitals, float)
        legs = np.hypot(*(H - np.asarray(o)).T) + np.hypot(*(H - np.asarray(d)).T)
        k = int(np.argmin(legs))
        return {"city": city.name, "config": config, "soc0": soc0, "temperature": temperature, "status": "ok",
                "solve_s": round(time.time() - t0, 3), "mission_s": round(legs[k] / p.speed_mps + p.pickup_s, 2),
                "n_stops": 0, "charge_s": 0.0, "hospital": f"H{k}"}
    try:
        r = solve(pts, stations, "O", hs, "D", soc0, p, T, deadline_s=DEADLINE_S)
        status = "ok" if r is not None else "infeasible"
    except TimeoutError:
        r, status = None, "timeout"
    rec = {"city": city.name, "config": config, "soc0": soc0, "temperature": temperature,
           "status": status, "solve_s": round(time.time() - t0, 3)}
    if r is not None:
        stops = [(n, si, so) for n, si, so in r[1] if so > si + 1e-9]
        rec.update({"mission_s": round(r[0], 2), "n_stops": len(stops),
                    "charge_s": round(sum(T(so) - T(si) for _, si, so in stops), 2),
                    "hospital": next(n for n, _, _ in r[1] if n.startswith("H"))})
    return rec
