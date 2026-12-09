#!/usr/bin/env python3
"""
Download the Open Charge Map (OCM) snapshot read by the station-register sensitivity
(protocol Section 5.4, cells "register"; f3/experiment.py reads it from OCM_DIR).

OCM is not redistributed here: part of it comes from providers whose licences do not
allow redistribution. The SHA-256 of the five files used in the paper (snapshot of
4 December 2026) are recorded at the end of protocol/freeze.sha256. A fresh download
will differ from them, because OCM changes over time; the paper's numbers are those
computed from the recorded snapshot, in results/f3_CITY.jsonl.

The OCM API needs a free key (https://openchargemap.org/site/develop/api).
Usage:
    OCM_API_KEY=<key> python3 scripts/fetch_ocm_snapshot.py [OUT_DIR]
Writes OUT_DIR/<city>_ocm.json (default data/thirdparty/ocm), one per city, with the
same query centre and radius as the OpenStreetMap snapshot in data/raw/charging_stations/.
"""
import json, os, sys, time, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CITIES = ["ghent", "amsterdam", "barcelona", "berlin", "lisbon"]


def main():
    key = os.environ.get("OCM_API_KEY")
    if not key:
        sys.exit("set OCM_API_KEY (free key from https://openchargemap.org/site/develop/api)")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "thirdparty" / "ocm"
    out.mkdir(parents=True, exist_ok=True)
    for city in CITIES:
        d = json.load(open(ROOT / "data" / "raw" / "charging_stations" / f"{city}_stations.json"))
        url = ("https://api.openchargemap.io/v3/poi?output=json"
               f"&latitude={d['center_lat']}&longitude={d['center_lon']}"
               f"&distance={d['radius_m'] / 1000}&distanceunit=KM"
               "&maxresults=10000&compact=true&verbose=false")
        req = urllib.request.Request(url, headers={"X-API-Key": key, "User-Agent": "research-client"})
        pois = json.load(urllib.request.urlopen(req, timeout=120))
        json.dump({"city": d["city"], "source": "Open Charge Map API v3",
                   "retrieved": date.today().isoformat(), "center_lat": d["center_lat"],
                   "center_lon": d["center_lon"], "radius_m": d["radius_m"],
                   "count": len(pois), "pois": pois},
                  open(out / f"{city}_ocm.json", "w"))
        print(f"{d['city']:10s} {len(pois):5d} points -> {out / f'{city}_ocm.json'}")
        time.sleep(1)


if __name__ == "__main__":
    main()
