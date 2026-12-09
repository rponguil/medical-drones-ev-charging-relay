"""
Exact minimum-time route of one drone mission O -> POI -> D over a network of
charging stations, with partial charging decisions and a mandatory pickup point.

States: arrival at a node, and departure from a station after a charging
decision. A label (time, state of charge) at a state is discarded if another
label at the same state and phase arrives no later with at least as much charge
(Pareto dominance). Phase 0 = before the pickup point, phase 1 = after it; the
destination is accepted only in phase 1. The pickup point has no charger: the
charge carried in is carried out, after a fixed pickup time. Energy per metre
may differ between the phases: empty before the pickup, loaded after it.

At a station the drone may leave with its arrival charge or charge to any level
of a fixed grid above it; a charging stop costs a fixed overhead plus
T(s_out) - T(s_in), where T is the pack's charging function (time from empty).

Search order is A*: time plus a lower bound on the remaining time (straight-line
flight to the pickup point and on to the destination, at cruise speed, with no
charging). The bound never overestimates, so the first destination label taken
from the queue is optimal. The bound is the same for every label at one state,
so labels of a state leave the queue in order of non-decreasing time; Pareto
dominance at that state then reduces to "no more charge than the best label
already taken there", a single comparison. As soon as a complete route to the
destination is generated, its time is an upper bound UB on the optimum; a label
whose time plus lower bound is at least UB cannot lead to a better route and is
not queued. Successors are generated lazily (partial expansion): the neighbours
of each node are sorted once by flight time plus lower bound, a departure label
queues only its next neighbour, and the following one is queued when that leaves
the queue. The order in which labels leave the queue, and so the optimum, is the
same as with full expansion. The search is exact for this model,
with charging targets restricted to the grid.
"""
import bisect, heapq, math, time
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Params:
    speed_mps: float               # cruise speed
    wh_per_m: float                # energy per metre of flight before the pickup point (empty)
    pack_wh: float                 # usable pack energy at state of charge 1
    reserve_soc: float             # minimum state of charge on arrival anywhere
    stop_overhead_s: float         # fixed time of a charging stop (land, connect, take off)
    pickup_s: float                # time at the pickup point
    soc_grid: list = field(default_factory=lambda: [round(0.005 * k, 3) for k in range(201)])
    wh_per_m_loaded: float = None  # after the pickup point, with the payload; None = same as wh_per_m

    def wh(self, phase):
        return self.wh_per_m if (phase == 0 or self.wh_per_m_loaded is None) else self.wh_per_m_loaded


class ChargingFunction:
    """T(s): time [s] to charge from 0 to s, linear between table points."""
    def __init__(self, socs, times):
        self.s, self.t = list(socs), list(times)

    def __call__(self, soc):
        if soc <= self.s[0]: return self.t[0]
        if soc >= self.s[-1]: return self.t[-1]
        k = bisect.bisect_right(self.s, soc)
        s0, s1, t0, t1 = self.s[k - 1], self.s[k], self.t[k - 1], self.t[k]
        return t0 + (t1 - t0) * (soc - s0) / (s1 - s0)


def solve(points, stations, origin, poi, dest, soc0, p, T, deadline_s=None):
    """points: {id: (x, y)} in metres; stations: ids with chargers; poi: the
    pickup point, or a collection of candidate pickup points (any one of them
    satisfies the mandatory visit).
    Returns (time_s, path) with path = [(node, soc_in, soc_out), ...], or None.
    deadline_s: wall-clock limit in seconds; TimeoutError is raised when exceeded."""
    t_start = time.time()
    ids = list(points)
    n = len(ids)
    idx = {k: i for i, k in enumerate(ids)}
    xy = np.array([points[k] for k in ids], dtype=float)
    D = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1))
    dsoc = [D * p.wh(0) / p.pack_wh, D * p.wh(1) / p.pack_wh]   # per phase
    reach = 1.0 - p.reserve_soc
    o, d = idx[origin], idx[dest]
    qs = [idx[poi]] if isinstance(poi, str) else [idx[x] for x in poi]
    is_q = np.zeros(n, bool); is_q[qs] = True
    is_st = np.zeros(n, bool); is_st[[idx[s] for s in stations]] = True
    v = p.speed_mps
    # lower bounds: phase 0 via the best pickup point, phase 1 straight to the destination
    h = [np.min(D[:, qs] / v + p.pickup_s + D[qs, d][None, :] / v, axis=1),
         D[:, d] / v]
    allowed = [np.ones(n, bool), np.ones(n, bool)]  # where a phase may fly to
    allowed[0][o] = allowed[1][o] = False
    allowed[0][d] = False
    allowed[1][is_q] = False
    nbr, nbr_ds, nbr_tt = [[], []], [[], []], [[], []]
    for ph in (0, 1):
        for i in range(n):
            c = np.nonzero((dsoc[ph][i] <= reach + 1e-12) & (np.arange(n) != i) & allowed[ph])[0]
            c = c[np.argsort(D[i, c] / v + h[ph][c], kind="stable")]     # by flight time + lower bound
            nbr[ph].append(c); nbr_ds[ph].append(dsoc[ph][i, c]); nbr_tt[ph].append(D[i, c] / v)
    grid = np.array(p.soc_grid, dtype=float)
    Tgrid = np.array([T(g) for g in grid])
    eps = 1e-9
    # best charge already taken from the queue, per (kind, phase, node)
    best = np.full((2, 2, n), -np.inf)
    L_t, L_s, L_node, L_ph, L_kind, L_pred, L_gi = [], [], [], [], [], [], []

    ub = [math.inf]                                # best complete route generated so far

    def push(t, s, node, ph, kind, pred, gi=-1):
        # gi: for a charging departure, index of its grid level; for an arrival,
        # its position in the parent's sorted neighbour list; -1 otherwise
        f = t + h[ph][node]
        if f >= ub[0] - 1e-9:
            return False                             # cannot beat the best route found
        if kind == 0 and node == d and ph == 1:
            ub[0] = t                                # a complete route: tighten the bound
        L_t.append(t); L_s.append(s); L_node.append(node); L_ph.append(ph)
        L_kind.append(kind); L_pred.append(pred); L_gi.append(gi)
        heapq.heappush(heap, (f, -s, len(L_t) - 1))
        return True

    def push_next_neighbour(dep_k, j):
        """Queue the first neighbour, from position j on, of departure label dep_k
        that is not dominated; stop at the bound (neighbours are sorted by f)."""
        t, s, u, ph = L_t[dep_k], L_s[dep_k], L_node[dep_k], L_ph[dep_k]
        c, ds, tt = nbr[ph][u], nbr_ds[ph][u], nbr_tt[ph][u]
        while j < len(c):
            w = int(c[j]); sa = s - ds[j]
            if sa >= p.reserve_soc - 1e-12 and sa > best[0, ph, w] + eps:
                f = t + tt[j] + h[ph][w]
                if f >= ub[0] - 1e-9:
                    return                           # all later neighbours have larger f
                push(float(t + tt[j]), float(sa), w, ph, 0, dep_k, j)
                return
            j += 1

    def push_level(arr_k, j):
        """Charging departure from arrival label arr_k to grid level j (if any).
        A level refused by the bound ends the chain: higher levels take longer."""
        if j < len(grid):
            ta, sa, u_, ph_ = L_t[arr_k], L_s[arr_k], L_node[arr_k], L_ph[arr_k]
            push(ta + p.stop_overhead_s + Tgrid[j] - T(sa), float(grid[j]), u_, ph_, 1, arr_k, j)

    heap = []
    push(0.0, soc0, o, 0, 1, -1)                     # depart the origin
    pops = 0
    while heap:
        pops += 1
        if deadline_s is not None and pops % 2000 == 0 and time.time() - t_start > deadline_s:
            raise TimeoutError(f"solve exceeded {deadline_s} s")
        _, _, k = heapq.heappop(heap)
        t, s, u, ph, kind = L_t[k], L_s[k], L_node[k], L_ph[k], L_kind[k]
        if kind == 0 and L_pred[k] >= 0:
            push_next_neighbour(L_pred[k], L_gi[k] + 1)   # sibling of this arrival
        if kind == 1 and L_gi[k] >= 0:
            # successor level of this charging stop: the first level above both
            # this one and the best departure charge already taken here
            floor = max(s, best[1, ph, u])
            push_level(L_pred[k], int(np.searchsorted(grid, floor + eps, side="right")))
        if s <= best[kind, ph, u] + eps:
            continue                                 # dominated
        best[kind, ph, u] = s
        if kind == 0:                                # arrival
            if u == d and ph == 1:
                return t, _path(k, L_s, L_node, L_kind, L_pred, ids)
            if is_q[u] and ph == 0:
                if s > best[1, 1, u] + eps:
                    push(t + p.pickup_s, s, u, 1, 1, k)
            elif is_st[u]:
                bdep = best[1, ph, u]
                if s > bdep + eps:
                    push(t, s, u, ph, 1, k)          # leave without charging
                push_level(k, int(np.searchsorted(grid, max(s, bdep) + eps, side="right")))
            continue
        # departure: queue its best neighbour; the rest follow lazily
        push_next_neighbour(k, 0)
    return None


def _path(k, L_s, L_node, L_kind, L_pred, ids):
    """Rebuild [(node, soc_in, soc_out)] from the destination arrival label k."""
    seq = []
    while k != -1:
        seq.append((L_node[k], L_kind[k], L_s[k]))
        k = L_pred[k]
    seq.reverse()
    out = []
    for node, kind, s in seq:
        if kind == 0:
            out.append([ids[node], s, s])
        else:
            if out and out[-1][0] == ids[node]:
                out[-1][2] = s
            else:
                out.append([ids[node], s, s])   # origin
    return [tuple(x) for x in out]
