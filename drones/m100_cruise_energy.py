"""Cruise energy per kilometre of the DJI Matrice 100 package-delivery flights
(Rodrigues et al., Sci. Data 8:155, 2021; data doi:10.1184/R1/12683453, CC BY 4.0).
Cruise samples: horizontal ground speed within 15 % of the programmed speed and
|vertical speed| < 0.5 m/s. Energy per metre = sum(V*I*dt) / sum(v_h*dt) per flight.
Usage: python3 drones/m100_cruise_energy.py flights.csv"""
import sys
import numpy as np, pandas as pd
df = pd.read_csv(sys.argv[1], usecols=["flight", "time", "battery_voltage", "battery_current",
                                       "velocity_x", "velocity_y", "velocity_z", "speed", "payload", "altitude"], low_memory=False)
rows = []
for fl, g in df.groupby("flight"):
    g = g.sort_values("time")
    dt = np.diff(g["time"].to_numpy(), prepend=np.nan)
    vh = np.hypot(g["velocity_x"], g["velocity_y"]).to_numpy()
    p = (g["battery_voltage"] * g["battery_current"]).to_numpy()
    s = g["speed"].iloc[0]
    m = (np.abs(vh - s) < 0.15 * s) & (np.abs(g["velocity_z"].to_numpy()) < 0.5) & (dt > 0) & (dt < 1.0)
    if m.sum() < 20: continue
    e = np.nansum(p[m] * dt[m]); dist = np.nansum(vh[m] * dt[m])
    rows.append({"flight": fl, "speed": s, "payload_g": g["payload"].iloc[0], "altitude": g["altitude"].iloc[0],
                 "cruise_s": dt[m].sum(), "mean_power_W": e / dt[m].sum(), "Wh_per_km": e / 3600 / (dist / 1000)})
r = pd.DataFrame(rows)
r.to_csv("m100_cruise_energy_by_flight.csv", index=False)
print(len(r), "flights with cruise segments")
t = r.groupby(["speed", "payload_g"]).agg(n=("Wh_per_km","count"), median_Wh_km=("Wh_per_km","median"), q25=("Wh_per_km",lambda x: x.quantile(0.25)), q75=("Wh_per_km",lambda x: x.quantile(0.75)), cruise_s_median=("cruise_s","median"))

print(t.round(2).to_string())
print(r.groupby("speed")["mean_power_W"].median().round(1).to_string())
