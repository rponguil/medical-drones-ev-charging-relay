"""
Independent check of labels.solve on small instances: enumerate every simple
sequence of stations before and after the pickup point (up to a length limit),
and for each fixed sequence find the best charging plan by dynamic programming
over the arrival charge, evaluating every grid target at every station.
Different code path from the label search: no dominance, no priority queue.
"""
import itertools, math


def best_on_path(seq, points, stations, soc0, p, T, k_poi=None):
    """Minimum time along a fixed node sequence; None if infeasible.
    k_poi: index of the pickup point in seq (default: the node named "POI")."""
    states = {round(soc0, 9): 0.0}          # arrival soc at seq[0] -> time
    k_poi = seq.index("POI") if k_poi is None else k_poi
    for i in range(len(seq) - 1):
        u, v = seq[i], seq[i + 1]
        wh = p.wh_per_m if (i < k_poi or p.wh_per_m_loaded is None) else p.wh_per_m_loaded
        d = math.dist(points[u], points[v]); ds = d * wh / p.pack_wh
        nxt = {}
        for s, t in states.items():
            if u == seq[0] or (u not in stations and u != seq[0]):
                deps = [(t + (p.pickup_s if i == k_poi else 0.0), s)]
            else:
                deps = [(t, s)] + [(t + p.stop_overhead_s + T(g) - T(s), g)
                                   for g in p.soc_grid if g > s + 1e-12]
            for td, sd in deps:
                sa = sd - ds
                if sa < p.reserve_soc - 1e-12: continue
                ta = td + d / p.speed_mps
                k = round(sa, 9)
                if k not in nxt or ta < nxt[k]: nxt[k] = ta
        states = nxt
        if not states: return None
    return min(states.values())


def solve_brute(points, stations, origin, poi, dest, soc0, p, T, max_each=None):
    st = sorted(stations)
    pois = [poi] if isinstance(poi, str) else list(poi)
    best = None
    max_each = len(st) if max_each is None else max_each
    for q in pois:
        for a in range(max_each + 1):
            for first in itertools.permutations(st, a):
                for b in range(max_each + 1):
                    for second in itertools.permutations(st, b):   # a station may be reused after the pickup
                        seq = [origin, *first, q, *second, dest]
                        r = best_on_path(seq, points, stations, soc0, p, T, k_poi=1 + a)
                        if r is not None and (best is None or r < best): best = r
    return best
