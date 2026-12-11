#!/usr/bin/env python3
"""Check the files listed in protocol/freeze.sha256 against the hashes frozen on 5 December 2026.

Files changed after the freeze (protocol Section 11) are checked through their frozen copies:
protocol/experiment_protocol_frozen_2026-12-05.md for the protocol and
protocol/frozen_2026-12-05/<path> for the inputs updated on 9 December 2026. Entries under
OCM_DIR/ (Open Charge Map, not redistributed) are checked only if --ocm-dir is given.
Usage: python3 scripts/check_freeze.py [--ocm-dir DIR]   (exit status 1 if any file fails)
"""
import argparse, hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "protocol" / "frozen_2026-12-05"
ap = argparse.ArgumentParser()
ap.add_argument("--ocm-dir")
a = ap.parse_args()

ok = changed = failed = skipped = 0
for line in open(ROOT / "protocol" / "freeze.sha256"):
    if not line.strip() or line.startswith("#"):
        continue
    digest, rel = line.split(maxsplit=1)
    rel = rel.strip()
    if rel.startswith("OCM_DIR/"):
        if not a.ocm_dir:
            skipped += 1
            continue
        path = Path(a.ocm_dir) / rel[len("OCM_DIR/"):]
    elif rel == "protocol/experiment_protocol.md":
        path = ROOT / "protocol" / "experiment_protocol_frozen_2026-12-05.md"
    elif (FROZEN / rel).exists():
        path = FROZEN / rel
    else:
        path = ROOT / rel
    if not path.exists():
        print(f"MISSING {rel}")
        failed += 1
        continue
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        print(f"FAILED  {rel}")
        failed += 1
        continue
    ok += 1
    if path.is_relative_to(ROOT / "protocol") and rel.startswith(("charging/", "f3/", "protocol/")):
        changed += path != ROOT / rel
print(f"{ok} files match the freeze ({changed} of them through their frozen copy), "
      f"{failed} failed, {skipped} Open Charge Map entries not checked")
sys.exit(1 if failed else 0)
