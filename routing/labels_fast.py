"""ctypes wrapper of labels_core.cc: same interface and result as labels.solve.
The shared library is built with g++ on first use (into _build/)."""
import ctypes, subprocess
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LIB = HERE / "_build" / "liblabels_core.so"


def _load():
    src = HERE / "labels_core.cc"
    if not LIB.exists() or LIB.stat().st_mtime < src.stat().st_mtime:
        LIB.parent.mkdir(exist_ok=True)
        subprocess.run(["g++", "-O3", "-std=c++17", "-shared", "-fPIC", str(src), "-o", str(LIB)], check=True)
    lib = ctypes.CDLL(str(LIB))
    D, I, U = ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ubyte)
    lib.solve_c.argtypes = [ctypes.c_int, D, D, U, U, ctypes.c_int, ctypes.c_int, ctypes.c_double,
                            ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                            ctypes.c_double, ctypes.c_double, D, ctypes.c_int, D, D, ctypes.c_int,
                            ctypes.c_double, D, I, I, I, D, ctypes.c_int]
    lib.solve_c.restype = ctypes.c_int
    return lib


_lib = None


def solve(points, stations, origin, poi, dest, soc0, p, T, deadline_s=None):
    """Same arguments and return value as labels.solve (T must be a ChargingFunction)."""
    global _lib
    if _lib is None:
        _lib = _load()
    ids = list(points)
    idx = {k: i for i, k in enumerate(ids)}
    n = len(ids)
    xy = np.array([points[k] for k in ids], dtype=float)
    x, y = np.ascontiguousarray(xy[:, 0]), np.ascontiguousarray(xy[:, 1])
    is_st = np.zeros(n, np.uint8); is_st[[idx[s] for s in stations]] = 1
    qs = [poi] if isinstance(poi, str) else list(poi)
    is_q = np.zeros(n, np.uint8); is_q[[idx[q] for q in qs]] = 1
    grid = np.ascontiguousarray(np.array(p.soc_grid, dtype=float))
    ts, tt = np.ascontiguousarray(np.array(T.s, float)), np.ascontiguousarray(np.array(T.t, float))
    max_len = 4 * n + 16
    out_t = ctypes.c_double(); out_len = ctypes.c_int()
    nodes = np.zeros(max_len, np.int32); kinds = np.zeros(max_len, np.int32); socs = np.zeros(max_len)
    P = lambda a, t: a.ctypes.data_as(ctypes.POINTER(t))
    rc = _lib.solve_c(n, P(x, ctypes.c_double), P(y, ctypes.c_double), P(is_st, ctypes.c_ubyte),
                      P(is_q, ctypes.c_ubyte), idx[origin], idx[dest], float(soc0), p.speed_mps, p.wh(0), p.wh(1),
                      p.pack_wh, p.reserve_soc, p.stop_overhead_s, p.pickup_s, P(grid, ctypes.c_double), len(grid),
                      P(ts, ctypes.c_double), P(tt, ctypes.c_double), len(ts),
                      float(deadline_s) if deadline_s else 0.0, ctypes.byref(out_t), ctypes.byref(out_len),
                      P(nodes, ctypes.c_int), P(kinds, ctypes.c_int), P(socs, ctypes.c_double), max_len)
    if rc == 2:
        raise TimeoutError(f"solve exceeded {deadline_s} s")
    if rc == 1:
        return None
    out = []
    for i in range(out_len.value):
        node, kind, s = ids[nodes[i]], int(kinds[i]), float(socs[i])
        if kind == 0:
            out.append([node, s, s])
        elif out and out[-1][0] == node:
            out[-1][2] = s
        else:
            out.append([node, s, s])
    return out_t.value, [tuple(v) for v in out]
