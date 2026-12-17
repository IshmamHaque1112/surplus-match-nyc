"""Looks up map coordinates for address lists, using the free U.S. Census geocoder.

Only public business and pantry addresses are sent. Results are saved in
data/generated/geocodes.csv, so the app itself never needs this service.
Run:  python scripts/geocode.py      (already done; takes several minutes)
"""
import csv
import io
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surplus_match.geo import clean_address, in_nyc  # noqa: E402

URL = "https://geocoding.geo.census.gov/geocoder/locations/addressbatch"
CITY = {"Manhattan": "New York", "Brooklyn": "Brooklyn", "Bronx": "Bronx",
        "Staten Island": "Staten Island", "Queens": ""}
D, G = ROOT / "data", ROOT / "data" / "generated"


def read(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def batch(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    for attempt in range(5):
        try:
            r = requests.post(URL, files={"addressFile": ("a.csv", buf.getvalue(), "text/csv")},
                              data={"benchmark": "Public_AR_Current"}, timeout=150)
            r.raise_for_status()
            return list(csv.reader(io.StringIO(r.text)))
        except requests.RequestException as e:
            print("retry", attempt, type(e).__name__, flush=True)
    return []


def main():
    todo = []
    for r in read(G / "cfc_programs.csv"):
        todo.append(["cfc:" + r["cfc_id"], clean_address(r["address"]), CITY[r["borough"]], "NY", r["zip"]])
    for f in ("epa_restaurants_nyc.csv", "epa_food_stores_wholesale_nyc.csv"):
        for r in read(D / f):
            uid = r.get("UniqueID") or r.get("Unique Identifier")
            todo.append(["epa:" + uid, clean_address(r["Address"]), CITY[r["Borough"]], "NY", r["Zip Code"]])
    todo = [t for t in todo if t[1]]
    chunks = [todo[i:i + 1000] for i in range(0, len(todo), 1000)]
    print(len(todo), "addresses in", len(chunks), "batches", flush=True)
    out = G / "geocodes.csv"
    done = [list(r.values()) for r in read(out)] if out.exists() else []  # resume if interrupted
    have = {r[0] for r in done}
    chunks = [c for c in chunks if not any(t[0] in have for t in c)]
    with ThreadPoolExecutor(4) as ex:
        for i, res in enumerate(ex.map(batch, chunks)):
            for r in res:
                if len(r) > 5 and r[2] == "Match":
                    lon, lat = r[5].split(",")
                    if in_nyc(lat, lon):
                        done.append([r[0], round(float(lat), 6), round(float(lon), 6), r[3], r[4][-5:]])
            print(i + 1, len(done), flush=True)
            with open(out, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["key", "lat", "lon", "match", "matched_zip"])
                w.writerows(sorted(done))


if __name__ == "__main__":
    main()
