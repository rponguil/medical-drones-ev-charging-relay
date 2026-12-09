// C++ implementation of labels.solve (same algorithm, same queue order, same
// arithmetic): exact minimum-time label-setting search for one drone mission
// O -> any pickup point -> D with partial charging at stations. See labels.py for
// the description; this file mirrors it line by line and is checked against it
// and against brute_force.py by test_labels_core.py.
//
// Build: g++ -O3 -std=c++17 -shared -fPIC labels_core.cc -o liblabels_core.so
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <limits>
#include <queue>
#include <tuple>
#include <vector>

namespace {

struct Label {
  double t, s;
  int node, ph, kind, pred, gi;
};

// T(s): linear interpolation of the charging table, as ChargingFunction.__call__
double charge_time(double soc, const double *ts, const double *tt, int nt) {
  if (soc <= ts[0]) return tt[0];
  if (soc >= ts[nt - 1]) return tt[nt - 1];
  int k = int(std::upper_bound(ts, ts + nt, soc) - ts);   // bisect_right
  double s0 = ts[k - 1], s1 = ts[k], t0 = tt[k - 1], t1 = tt[k];
  return t0 + (t1 - t0) * (soc - s0) / (s1 - s0);
}

}  // namespace

extern "C" int solve_c(int n, const double *x, const double *y, const unsigned char *is_st,
                       const unsigned char *is_q, int o, int d, double soc0, double speed,
                       double wh0, double wh1, double pack, double reserve, double stop_s,
                       double pickup_s, const double *grid, int ngrid, const double *ts,
                       const double *tt, int nt, double deadline_s, double *out_time,
                       int *out_len, int *out_nodes, int *out_kinds, double *out_soc,
                       int max_len) {
  using clock = std::chrono::steady_clock;
  const auto t_start = clock::now();
  const double eps = 1e-9;
  const double inf = std::numeric_limits<double>::infinity();
  const double reach = 1.0 - reserve;
  std::vector<double> D(size_t(n) * n);
  for (int i = 0; i < n; ++i)
    for (int j = 0; j < n; ++j) {
      double dx = x[i] - x[j], dy = y[i] - y[j];
      D[size_t(i) * n + j] = std::sqrt(dx * dx + dy * dy);
    }
  const double wh[2] = {wh0, wh1};
  std::vector<int> qs;
  for (int i = 0; i < n; ++i)
    if (is_q[i]) qs.push_back(i);
  // lower bounds
  std::vector<double> h[2] = {std::vector<double>(n), std::vector<double>(n)};
  for (int i = 0; i < n; ++i) {
    double m = inf;
    for (int q : qs) {
      double val = D[size_t(i) * n + q] / speed + pickup_s + D[size_t(q) * n + d] / speed;
      if (val < m) m = val;
    }
    h[0][i] = m;
    h[1][i] = D[size_t(i) * n + d] / speed;
  }
  std::vector<unsigned char> allowed[2] = {std::vector<unsigned char>(n, 1),
                                           std::vector<unsigned char>(n, 1)};
  allowed[0][o] = allowed[1][o] = 0;
  allowed[0][d] = 0;
  for (int q : qs) allowed[1][q] = 0;
  // sorted neighbour lists per phase
  std::vector<std::vector<int>> nbr[2];
  std::vector<std::vector<double>> nds[2], ntt[2];
  for (int ph = 0; ph < 2; ++ph) {
    nbr[ph].resize(n); nds[ph].resize(n); ntt[ph].resize(n);
    for (int i = 0; i < n; ++i) {
      std::vector<int> c;
      for (int j = 0; j < n; ++j) {
        double ds = D[size_t(i) * n + j] * wh[ph] / pack;
        if (ds <= reach + 1e-12 && j != i && allowed[ph][j]) c.push_back(j);
      }
      std::vector<double> key(n);
      for (int j : c) key[j] = D[size_t(i) * n + j] / speed + h[ph][j];
      std::stable_sort(c.begin(), c.end(), [&](int a, int b) { return key[a] < key[b]; });
      nbr[ph][i] = c;
      for (int j : c) {
        nds[ph][i].push_back(D[size_t(i) * n + j] * wh[ph] / pack);
        ntt[ph][i].push_back(D[size_t(i) * n + j] / speed);
      }
    }
  }
  std::vector<double> Tgrid(ngrid);
  for (int g = 0; g < ngrid; ++g) Tgrid[g] = charge_time(grid[g], ts, tt, nt);
  std::vector<double> best(size_t(4) * n, -inf);      // [kind][ph][node]
  auto B = [&](int kind, int ph, int node) -> double & { return best[(size_t(kind) * 2 + ph) * n + node]; };
  std::vector<Label> L;
  L.reserve(1 << 16);
  typedef std::tuple<double, double, long> Key;
  std::priority_queue<Key, std::vector<Key>, std::greater<Key>> heap;
  double ub = inf;

  auto push = [&](double t, double s, int node, int ph, int kind, int pred, int gi) -> bool {
    double f = t + h[ph][node];
    if (f >= ub - 1e-9) return false;
    if (kind == 0 && node == d && ph == 1) ub = t;
    L.push_back({t, s, node, ph, kind, pred, gi});
    heap.emplace(f, -s, long(L.size()) - 1);
    return true;
  };
  auto push_next_neighbour = [&](int dep_k, int j) {
    const Label lb = L[dep_k];
    const auto &c = nbr[lb.ph][lb.node];
    const auto &ds = nds[lb.ph][lb.node];
    const auto &tv = ntt[lb.ph][lb.node];
    while (j < int(c.size())) {
      int w = c[j];
      double sa = lb.s - ds[j];
      if (sa >= reserve - 1e-12 && sa > B(0, lb.ph, w) + eps) {
        double f = lb.t + tv[j] + h[lb.ph][w];
        if (f >= ub - 1e-9) return;
        push(lb.t + tv[j], sa, w, lb.ph, 0, dep_k, j);
        return;
      }
      ++j;
    }
  };
  auto push_level = [&](int arr_k, int j) {
    if (j < ngrid) {
      const Label lb = L[arr_k];
      push(lb.t + stop_s + Tgrid[j] - charge_time(lb.s, ts, tt, nt), grid[j], lb.node, lb.ph, 1,
           arr_k, j);
    }
  };
  auto first_level_above = [&](double v) {   // searchsorted(grid, v, side="right")
    return int(std::upper_bound(grid, grid + ngrid, v) - grid);
  };

  push(0.0, soc0, o, 0, 1, -1, -1);
  long pops = 0;
  while (!heap.empty()) {
    ++pops;
    if (deadline_s > 0 && pops % 2000 == 0 &&
        std::chrono::duration<double>(clock::now() - t_start).count() > deadline_s)
      return 2;
    long k = std::get<2>(heap.top());
    heap.pop();
    const Label lb = L[k];
    if (lb.kind == 0 && lb.pred >= 0) push_next_neighbour(lb.pred, lb.gi + 1);
    if (lb.kind == 1 && lb.gi >= 0) {
      double floor = std::max(lb.s, B(1, lb.ph, lb.node));
      push_level(lb.pred, first_level_above(floor + eps));
    }
    if (lb.s <= B(lb.kind, lb.ph, lb.node) + eps) continue;
    B(lb.kind, lb.ph, lb.node) = lb.s;
    if (lb.kind == 0) {
      if (lb.node == d && lb.ph == 1) {
        *out_time = lb.t;
        std::vector<long> chain;
        for (long q = k; q != -1; q = L[q].pred) chain.push_back(q);
        int m = int(chain.size());
        if (m > max_len) m = max_len;
        *out_len = m;
        for (int i = 0; i < m; ++i) {
          const Label &c = L[chain[chain.size() - 1 - i]];
          out_nodes[i] = c.node; out_kinds[i] = c.kind; out_soc[i] = c.s;
        }
        return 0;
      }
      if (is_q[lb.node] && lb.ph == 0) {
        if (lb.s > B(1, 1, lb.node) + eps) push(lb.t + pickup_s, lb.s, lb.node, 1, 1, int(k), -1);
      } else if (is_st[lb.node]) {
        double bdep = B(1, lb.ph, lb.node);
        if (lb.s > bdep + eps) push(lb.t, lb.s, lb.node, lb.ph, 1, int(k), -1);
        push_level(int(k), first_level_above(std::max(lb.s, bdep) + eps));
      }
      continue;
    }
    push_next_neighbour(int(k), 0);
  }
  return 1;
}
