"""Loads every dataset and turns it into simple Python objects the app can use.

Source files in data/ are never changed. Generated files live in data/generated/.
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from statistics import median

from .geo import address_key, borough_from_zip, in_nyc, miles

DATA = Path(__file__).resolve().parents[1] / "data"
FOOD_STORE_TYPES = ["Supermarket", "Super Store", "Grocery Store", "Farmers and Markets"]


@dataclass
class World:
    """Everything the app knows, loaded once."""
    need: dict = field(default_factory=dict)       # NTA code -> neighborhood info
    sites: dict = field(default_factory=dict)      # confirmed EPA sites that get offers
    epa_all: list = field(default_factory=list)    # every EPA pantry row
    cfc: list = field(default_factory=list)        # city pantry list
    feed: list = field(default_factory=list)       # Feed America, duplicates removed
    markets: list = field(default_factory=list)
    ebt: list = field(default_factory=list)
    donors: list = field(default_factory=list)     # EPA restaurants and food stores
    notes: list = field(default_factory=list)      # data warnings shown in the app
    stats: dict = field(default_factory=dict)


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Nearby:
    """Grid index, so checking 'is anything within X miles' stays fast."""

    def __init__(self, items, cell=0.005):
        self.cell, self.grid = cell, defaultdict(list)
        for it in items:
            self.grid[self._key(it["lat"], it["lon"])].append(it)

    def _key(self, lat, lon):
        return round(lat / self.cell), round(lon / self.cell)

    def within(self, lat, lon, dist):
        a, b = self._key(lat, lon)
        return [it for i in (-1, 0, 1) for j in (-1, 0, 1)
                for it in self.grid.get((a + i, b + j), [])
                if miles(lat, lon, it["lat"], it["lon"]) <= dist]


NAME_NOISE = {"INC", "FOOD", "PANTRY", "SOUP", "KITCHEN", "THE", "OF", "AND", "FP", "SK", "NYC",
              "CHURCH", "PROGRAM", "CORP", "CORPORATION", "COMMUNITY", "SERVICES"}


def name_key(name: str) -> frozenset:
    words = re.sub(r"[^A-Z0-9 ]", "", name.upper().replace("&", " ").replace("-", " ").replace("/", " "))
    return frozenset(w for w in words.split() if w not in NAME_NOISE)


def _similar(a: str, b: str) -> bool:
    """Same organization? Compares the distinctive words, then the spelling."""
    ka, kb = name_key(a), name_key(b)
    if ka and kb and len(ka & kb) / min(len(ka), len(kb)) >= 0.6:
        return True
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.75


def load_need() -> dict:
    out = {}
    for r in read_csv(DATA / "nyc_need_by_neighborhood.csv"):
        out[r["NTA Code"]] = {
            "nta": r["NTA Code"], "name": r["Neighborhood"], "borough": r["Borough"],
            "score": float(r["Need Score 2025 (1-10)"]),
            "rank": int(r["Need Rank 2025 (1 = highest need)"]),
            "gap_lbs": int(r["Supply Gap 2025 (lbs)"]),
            "lat": float(r["Latitude (inside neighborhood)"]),
            "lon": float(r["Longitude (inside neighborhood)"])}
    return out


def load_epa() -> list[dict]:
    out = []
    for r in read_csv(DATA / "epa_pantries_soup_kitchens_nyc.csv"):
        ok = r["Location Check"] == "OK" and in_nyc(r["Latitude"], r["Longitude"])
        out.append({
            "epa_id": r["Unique Identifier"], "name": r["Name"], "type": r["Type"],
            "address": r["Address"], "zip": r["Zip Code"], "borough": r["Borough"],
            "accepts": r["Accepts Food Donations?"], "location_ok": ok,
            "lat": float(r["Latitude"] or 0), "lon": float(r["Longitude"] or 0),
            "nta": r["NTA Code"], "neighborhood": r["Neighborhood"],
            "need": float(r["2025 Need Score (1-10)"] or 0),
            "need_rank": r["2025 Need Rank"], "key": address_key(r["Address"], r["Zip Code"])})
    return out


def confirmed_sites(epa: list[dict], simulated: dict) -> dict:
    """Confirmed donation sites. Rows at one address become one site."""
    sites = {}
    for r in epa:
        if r["accepts"] != "Yes" or not r["location_ok"] or not r["need_rank"]:
            continue
        s = sites.setdefault(r["key"], {
            **{k: r[k] for k in ("address", "zip", "borough", "lat", "lon", "nta",
                                 "neighborhood", "need", "need_rank", "key")},
            "site_id": r["epa_id"], "epa_ids": [], "names": [], "types": [],
            "phone": "", "programs": []})
        s["epa_ids"].append(r["epa_id"])
        s["names"].append(r["name"])
        if r["type"] not in s["types"]:
            s["types"].append(r["type"])
    for s in sites.values():
        s["name"] = min(s["names"], key=len)
        s["simulated"] = simulated.get(s["site_id"])
    return {s["site_id"]: s for s in sites.values()}


def load_geocodes() -> dict:
    p = DATA / "generated" / "geocodes.csv"
    if not p.exists():
        return {}
    return {r["key"]: (float(r["lat"]), float(r["lon"]), r["matched_zip"]) for r in read_csv(p)}


def load_cfc(epa: list[dict], ebt: list[dict], geo: dict) -> list[dict]:
    p = DATA / "generated" / "cfc_programs.csv"
    if not p.exists():
        return []
    by_key = defaultdict(list)
    for r in epa:
        by_key[r["key"]].append(r)
    near = Nearby([r for r in epa if r["location_ok"]])
    zips = defaultdict(list)
    for e in ebt:
        zips[e["zip"]].append(e)
    out = []
    for r in read_csv(p):
        c = {**r, "schedule": json.loads(r["schedule_json"]),
             "key": address_key(r["address"], r["zip"]), "lat": None, "lon": None,
             "location": "unknown"}
        matches = list(by_key.get(c["key"], []))
        g = geo.get("cfc:" + r["cfc_id"])
        if g and borough_from_zip(g[2]) == r["borough"]:
            c["lat"], c["lon"], c["location"] = g[0], g[1], "address"
            if not matches:  # same building written differently: needs place AND name to agree
                matches = [e for e in near.within(g[0], g[1], 0.05) if _similar(e["name"], r["name"])]
        placed = next((m for m in matches if m["location_ok"]), None)
        if placed:
            c["lat"], c["lon"], c["location"] = placed["lat"], placed["lon"], "address"
        elif c["lat"] is None and zips.get(r["zip"]):
            c["lat"] = median(z["lat"] for z in zips[r["zip"]])
            c["lon"] = median(z["lon"] for z in zips[r["zip"]])
            c["location"] = "approximate, by ZIP code"
        c["epa_ids"] = [m["epa_id"] for m in matches]
        c["epa_accepts"] = sorted({m["accepts"] or "Unknown" for m in matches})
        out.append(c)
    return out


def attach_cfc(sites: dict, cfc: list[dict]) -> None:
    """Adds the city's phone numbers and public hours to confirmed sites."""
    owner = {i: s for s in sites.values() for i in s["epa_ids"]}
    for c in cfc:
        hit = next((owner[i] for i in c["epa_ids"] if i in owner), None)
        c["site_id"] = hit["site_id"] if hit else None
        if hit:
            hit["programs"].append({k: c[k] for k in (
                "name", "type", "phone", "days_text", "hours_text", "schedule", "list_date")})
            # Two groups can share a building, so only use the phone if the names agree.
            if not hit["phone"] and any(_similar(c["name"], n) for n in hit["names"]):
                hit["phone"] = c["phone"]


def load_feed(epa: list[dict], cfc: list[dict]) -> tuple[list[dict], dict]:
    epa_near = Nearby([r for r in epa if r["location_ok"]])
    cfc_near = Nearby([c for c in cfc if c["location"] == "address"])
    cfc_keys = {c["key"] for c in cfc}
    cfc_phones = {c["phone"][:12] for c in cfc if c["phone"]}
    known = defaultdict(list)  # same name within 2 miles is treated as the same place
    for x in epa + cfc:
        if x["lat"] and name_key(x["name"]):
            known[name_key(x["name"])].append(x)
    merged, coords, keys = [], {}, {}
    n = {"bad_location": 0, "near_epa": 0, "in_cfc": 0, "same_name": 0, "repeats": 0}
    for r in read_csv(DATA / "feed_america_food_sites_nyc.csv"):
        if not in_nyc(r["lat"], r["lng"]):
            n["bad_location"] += 1
            continue
        lat, lon = float(r["lat"]), float(r["lng"])
        key = address_key(r["address"], r["zip"])
        digits = "".join(ch for ch in r["phone"] if ch.isdigit())[-10:]
        phone = f"{digits[:3]}-{digits[3:6]}-{digits[6:]}" if len(digits) == 10 else ""
        if epa_near.within(lat, lon, 0.05):
            n["near_epa"] += 1
            continue
        if key in cfc_keys or (phone and phone in cfc_phones) or cfc_near.within(lat, lon, 0.05):
            n["in_cfc"] += 1
            continue
        if any(miles(lat, lon, k["lat"], k["lon"]) <= 2 for k in known.get(name_key(r["name"]), [])):
            n["same_name"] += 1
            continue
        dup = coords.get((lat, lon)) or (keys.get(key) if r["address"] else None)
        if dup:
            n["repeats"] += 1
            dup["phone"] = dup["phone"] or phone
            continue
        item = {"feed_id": r["id"], "name": r["name"], "address": r["address"], "zip": r["zip"],
                "borough": r["Borough"], "lat": lat, "lon": lon, "phone": phone,
                "website": r["website"], "type": r["resource_type"].replace("_", " ").title(),
                "verified": r["last_verified_date"], "key": key}
        merged.append(item)
        coords[(lat, lon)] = item
        if r["address"]:
            keys[key] = item
    n["kept"] = len(merged)
    return merged, n


def load_markets() -> list[dict]:
    return [{"name": r["Market Name"], "address": r["Street Address"], "borough": r["Borough"],
             "lat": float(r["Latitude"]), "lon": float(r["Longitude"]),
             "days": r["Days of Operation"], "hours": r["Hours of Operations"],
             "ebt": r["Accepts EBT"].strip().lower().startswith("yes"),
             "year_round": r["Open Year-Round"].strip().lower().startswith("yes")}
            for r in read_csv(DATA / "nyc_farmers_markets_2026.csv")
            if in_nyc(r["Latitude"], r["Longitude"])]


def load_ebt() -> list[dict]:
    return [{"name": r["Store_Name"], "address": r["Store_Street_Address"], "zip": r["Zip_Code"][:5],
             "borough": r["Borough"], "type": r["Store_Type"],
             "lat": float(r["Latitude"]), "lon": float(r["Longitude"])}
            for r in read_csv(DATA / "snap_ebt_retailers_nyc.csv")
            if in_nyc(r["Latitude"], r["Longitude"])]


def load_donors(geo: dict) -> list[dict]:
    out = []
    for fname in ("epa_restaurants_nyc.csv", "epa_food_stores_wholesale_nyc.csv"):
        for r in read_csv(DATA / fname):
            g = geo.get("epa:" + (r.get("UniqueID") or r.get("Unique Identifier")))
            if not g or borough_from_zip(g[2]) != r["Borough"]:
                continue
            def num(k):
                v = next((r[c] for c in r if c.strip().startswith(k)), "")
                return float(v) if v else None
            out.append({"name": r["Name"], "address": r["Address"], "zip": r["Zip Code"],
                        "borough": r["Borough"], "lat": g[0], "lon": g[1],
                        "kind": r.get("Naics Code Description") or r.get("NAICS Code Description"),
                        "low_tons": num("Excess Food Estimate, Low"),
                        "high_tons": num("Excess Food Estimate, High")})
    return out


def load_world() -> World:
    w = World(need=load_need(), epa_all=load_epa(), ebt=load_ebt(), markets=load_markets())
    sim_path = DATA / "generated" / "simulated_pantries.json"
    simulated = json.loads(sim_path.read_text(encoding="utf-8")) if sim_path.exists() else {}
    geo = load_geocodes()
    w.sites = confirmed_sites(w.epa_all, simulated)
    rows = sum(len(s["epa_ids"]) for s in w.sites.values())
    if rows != 91:
        w.notes.append(f"Expected 91 confirmed EPA rows but found {rows}.")
    w.cfc = load_cfc(w.epa_all, w.ebt, geo)
    if not w.cfc:
        w.notes.append("The city pantry list is missing, so phone numbers and public hours are not shown.")
    attach_cfc(w.sites, w.cfc)
    w.feed, feed_stats = load_feed(w.epa_all, w.cfc)
    w.donors = load_donors(geo)
    w.stats = {"epa_rows": rows, "sites": len(w.sites), "cfc": len(w.cfc),
               "cfc_matched_epa": sum(bool(c["epa_ids"]) for c in w.cfc),
               "sites_with_city_info": sum(bool(s["programs"]) for s in w.sites.values()),
               "feed": feed_stats, "donors": len(w.donors),
               "markets": len(w.markets), "ebt": len(w.ebt)}
    return w
