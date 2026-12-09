#!/usr/bin/env python3
"""Summary of the blind dry run (protocol Section 9): solve times, memory and
decision-rule counts per cell family, from results/dry_run_CITY.jsonl written by
  python3 f3/experiment.py CITY 20 20 1 --dry
No metric of Section 6 is stored or printed.
Usage: python3 f3/dry_run.py CITY"""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

city = sys.argv[1] if len(sys.argv) > 1 else "berlin"
recs = [json.loads(line) for line in open(Path(__file__).resolve().parents[1] / "results" / f"dry_run_{city}.jsonl")]
fam = defaultdict(list)
for r in recs:
    parts = r["job"].split("|")
    key = parts[0] if parts[0] in ("unlimited", "thin") else "|".join(parts[:2])
    if parts[0] == "thin":
        key = f"thin|{parts[1]}|{parts[3]}"
    if parts[0] in ("main", "full_charge_only"):
        key = f"{parts[0]}|{parts[1]}"
    fam[key].append(r)
print(f"{city}: {len(recs)} solves; status {dict(Counter(r['status'] for r in recs))}; "
      f"total solve time {sum(r['solve_s'] for r in recs) / 3600:.2f} CPU-h; peak worker memory {max(r['rss_mb'] for r in recs)} MB")
print(f"{'family':32s} {'n':>5s} {'mean s':>8s} {'p95 s':>8s} {'max s':>8s}  status")
for k in sorted(fam):
    s = np.array([r["solve_s"] for r in fam[k]])
    print(f"{k:32s} {len(s):5d} {s.mean():8.2f} {np.percentile(s, 95):8.2f} {s.max():8.2f}  "
          f"{dict(Counter(r['status'] for r in fam[k]))}")
