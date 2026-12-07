"""Lake Naivasha water level from satellite altimetry (NASA/USDA G-REALM via NASA Global Water
Monitor, lake id 91): TOPEX/Poseidon, Jason-1/2/3 and Sentinel-6A, 10-day series, 1992 onward.

Column 15 of the product is the water elevation on mean sea level (WGS84 / EGM2008), which is
the same vertical datum as Copernicus GLO-30, so levels compare directly with the DEM.
Rows with 9999.99 (no valid pass) are dropped.
Source page: https://earth.gsfc.nasa.gov/gwm/lake/91
Output: data/processed/level_10day.csv, data/processed/level_by_year.csv (mean, min, max, n)
"""
import csv
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import requests

from common import PROC, RAW

URL = "https://earth.gsfc.nasa.gov/gwm/timeseries/lake000091.10d.2.txt"
# Satellite missions in the record; other lines are headers
MISSIONS = {"TOPEX", "POSDN", "JASN1", "JASN2", "JASN3", "SEN6A"}

def main():
    raw = RAW / "altimetry" / "lake000091.10d.2.txt"
    raw.parent.mkdir(parents=True, exist_ok=True)
    if not raw.exists():
        r = requests.get(URL, timeout=30)
        r.raise_for_status()
        raw.write_bytes(r.content)
    rows = []
    for line in raw.read_text().splitlines():
        p = line.split()
        # Column 15 (index 14) is the level in m above EGM2008; 9999.99 = no valid pass
        if len(p) < 16 or p[0] not in MISSIONS or p[14] == "9999.99":
            continue
        # Date as YYYYMMDD
        d = p[2]
        rows.append({"date": date(int(d[:4]), int(d[4:6]), int(d[6:])).isoformat(), "mission": p[0],
                     "level_m": float(p[14])})
    with open(PROC / "level_10day.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "mission", "level_m"])
        w.writeheader(); w.writerows(rows)
    # Yearly mean, min, max and number of passes
    by_year = {}
    for r in rows:
        by_year.setdefault(int(r["date"][:4]), []).append(r["level_m"])
    out = [{"year": y, "mean_m": round(statistics.mean(v), 2), "min_m": round(min(v), 2),
            "max_m": round(max(v), 2), "n": len(v)} for y, v in sorted(by_year.items())]
    with open(PROC / "level_by_year.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader(); w.writerows(out)
    print(f"{len(rows)} valid passes {rows[0]['date']} .. {rows[-1]['date']}")
    for o in out:
        print(o)

if __name__ == "__main__":
    main()
