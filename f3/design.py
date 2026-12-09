"""Every solve of protocol Section 5 for one city, as a list of jobs.
A job is (job_id, variant, mission index, subset, kwargs of run.mission_record)."""

CONFIGS = ("M300", "M100-S", "M100-L")
SOC0 = (1.0, 0.6, 0.3)
TEMPS = ("ref", "jan")
RANGES_KM = (2, 3, 4, 6, 8, 12, 16, 24)
FRACTIONS = (0.10, 0.25, 0.50, 0.75)
BASE = dict(config="M100-L", soc0=0.6, temperature="jan")      # sensitivity base cell (5.4)
M300_BASE = dict(config="M300", soc0=0.6, temperature="jan")   # payload and mass exponent
SENSITIVITIES = (
    [("reserve", v, BASE, dict(reserve=v)) for v in (0.10, 0.30)]
    + [("stop_s", v, BASE, dict(stop_s=v)) for v in (60, 180, 300)]
    + [("pickup_s", v, BASE, dict(pickup_s=v)) for v in (60, 180, 300)]
    + [("grid", 0.01, BASE, dict(grid_step=0.01))]
    + [("register", "osm+ocm", BASE, {})]
    + [("hospitals", "emergency", BASE, {})]
    + [("population", "ghs", BASE, {})]
    + [("warming_s", v, BASE, dict(warming_s=v)) for v in (300, 600)]
    + [("payload_kg", v, M300_BASE, dict(payload_kg=v)) for v in (0.5, 2.0)]
    + [("mass_exponent", v, M300_BASE, dict(mass_exponent=v)) for v in (1.46, 1.65)])


def jobs(n_missions, m_missions, n_subsets):
    out = []
    for i in range(n_missions):
        for c in CONFIGS:
            for s in SOC0:
                for t in TEMPS:
                    kw = dict(config=c, soc0=s, temperature=t)
                    out.append((f"main|{c}|{s}|{t}|{i}", "base", i, None, kw))
                    out.append((f"full_charge_only|{c}|{s}|{t}|{i}", "base", i, None, dict(kw, full_charge_only=True)))
            out.append((f"unlimited|{c}|{i}", "base", i, None, dict(config=c, soc0=1.0, temperature="ref", unlimited=True)))
        for r in RANGES_KM:
            out.append((f"range|{r}|{i}", "base", i, None, dict(config="M300", soc0=1.0, temperature="ref", range_km=r)))
        for name, v, cell, extra in SENSITIVITIES:
            variant = {"register": "ocm", "hospitals": "emergency", "population": "ghs"}.get(name, "base")
            out.append((f"sens|{name}|{v}|{i}", variant, i, None, dict(cell, **extra)))
    for k in range(n_subsets):
        for f in FRACTIONS:
            for c in ("M300", "M100-L"):
                for i in range(m_missions):
                    out.append((f"thin|{f}|{k}|{c}|{i}", "base", i, (f, k), dict(config=c, soc0=0.6, temperature="ref")))
    return out
