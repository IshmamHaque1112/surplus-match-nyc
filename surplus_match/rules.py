"""The hard rules. These run in plain Python so the AI model cannot override them."""
from __future__ import annotations

import json
import re
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .data import World
from .geo import miles
from .schedule import status_on

NYC = ZoneInfo("America/New_York")
RADIUS, WIDE_RADIUS = 3.0, 6.0
MAX_OFFERS = 5
PICKUP_MIN, MIN_PER_MILE = 30, 5
LOG_FILE = Path(__file__).resolve().parents[1] / "data" / "generated" / "match_log.json"


class RuleError(Exception):
    """A rule said no. The message is safe to show to the user and the model."""


@dataclass(frozen=True)
class Donation:
    food: str
    pounds: float
    lat: float
    lon: float
    place: str
    deadline: datetime
    needs_refrigeration: bool


def find_place(world: World, text: str) -> dict:
    """Neighborhood name -> its record. Raises RuleError if unclear."""
    q = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    q = " ".join(w for w in q.split() if w not in
                 {"brooklyn", "queens", "bronx", "manhattan", "nyc", "the", "in", "new", "york"}) or q.strip()
    names = {n["nta"]: " ".join(re.sub(r"[^a-z0-9 ]", " ", n["name"].lower()).split())
             for n in world.need.values()}
    full = " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())
    exact = [k for k, v in names.items() if v == full]
    hits = exact or [k for k, v in names.items() if q and f" {q} " in f" {v} "]
    if len(hits) == 1:
        return world.need[hits[0]]
    if not hits:
        raise RuleError(f"'{text}' is not an NYC neighborhood I recognize. Ask the user which "
                        "neighborhood the food is in.")
    options = ", ".join(world.need[h]["name"] for h in hits[:6])
    raise RuleError(f"'{text}' could mean several neighborhoods: {options}. Ask the user which one.")


def parse_deadline(text: str, now: datetime) -> datetime:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise RuleError("deadline must be a 24-hour time such as 20:00.")
    return now.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)


def delivery_time(now: datetime, distance: float) -> datetime:
    return now + timedelta(minutes=PICKUP_MIN + MIN_PER_MILE * distance)


def score_site(need: float, distance: float, radius: float) -> dict:
    need_part = 0.5 * need / 10
    near_part = 0.5 * (1 - distance / radius)
    return {"score": round(need_part + near_part, 3),
            "need_part": round(need_part, 3), "near_part": round(near_part, 3)}


def check_site(d: Donation, site: dict, now: datetime, distance: float) -> str | None:
    """Returns the first rule this site fails, or None if it qualifies."""
    sim = site["simulated"]
    if not sim:
        return "no details"
    if d.needs_refrigeration and not sim["has_refrigeration"]:
        return "no refrigeration"
    if d.pounds > sim["capacity_lbs"]:
        return "not enough space"
    arrive = delivery_time(now, distance)
    if arrive > d.deadline:
        return "can't arrive before the deadline"
    if arrive > parse_deadline(sim["accepts_until"], now):
        return "closed for drop-offs by then"
    return None


def qualifying(world: World, d: Donation, now: datetime, offered: set) -> dict:
    """Ranked confirmed sites that pass every rule. Widens the search once if none do."""
    for radius in (RADIUS, WIDE_RADIUS):
        good, rejected = [], {}
        for s in world.sites.values():
            dist = miles(d.lat, d.lon, s["lat"], s["lon"])
            if dist > radius:
                continue
            why = "already asked" if s["site_id"] in offered else check_site(d, s, now, dist)
            if why:
                rejected[why] = rejected.get(why, 0) + 1
                continue
            good.append({"site_id": s["site_id"], "name": s["name"], "neighborhood": s["neighborhood"],
                         "address": s["address"], "distance_miles": round(dist, 2),
                         "need_score": s["need"], **score_site(s["need"], dist, radius),
                         "arrives_by": delivery_time(now, dist).strftime("%H:%M"),
                         "phone": s["phone"], "lat": s["lat"], "lon": s["lon"],
                         "public_hours": [f"{p['name']} ({p['type']}): {p['days_text']} {p['hours_text']}"
                                          for p in s["programs"]],
                         "nta": s["nta"], "simulated": {k: s["simulated"][k] for k in
                                        ("has_refrigeration", "capacity_lbs", "accepts_until")}})
        good.sort(key=lambda x: -x["score"])
        if good:
            break
    return {"radius_miles": radius, "sites": good, "rejected": rejected}


def backup_leads(world: World, d: Donation, now: datetime, limit: int = 5) -> list[dict]:
    """Unconfirmed places to phone: city programs first, then Feed America.

    Keeps up to two spots for Feed America so both lists are represented.
    """
    def build(items, source):
        out, seen = [], set()
        for x in items:
            if x["lat"] is None or x["key"] in seen:
                continue
            dist = miles(d.lat, d.lon, x["lat"], x["lon"])
            if dist > WIDE_RADIUS:
                continue
            seen.add(x["key"])
            out.append({"name": x["name"], "address": x["address"], "borough": x["borough"],
                        "phone": x["phone"], "distance_miles": round(dist, 2),
                        "lat": x["lat"], "lon": x["lon"], "source": source, "status": "Unconfirmed: call first",
                        "distance_note": x.get("location", "address"),
                        "public_hours": f"{x['days_text']} {x['hours_text']}" if "days_text" in x else "",
                        "today": status_on(x["schedule"], now.date()) if "schedule" in x else "",
                        "unknown": ["accepts donations", "refrigeration", "capacity"]})
        out.sort(key=lambda x: (not x["phone"], x["distance_miles"]))
        return out

    city = build([c for c in world.cfc if not c.get("site_id") and "No" not in c["epa_accepts"]], "NYC CFC")
    feed = build(world.feed, "Feed America")
    n_feed = min(2, len(feed))
    picked = city[:limit - n_feed]
    return picked + feed[:limit - len(picked)]


def write_log(entry: dict, path: Path = None) -> None:
    path = path or LOG_FILE
    try:
        rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    except json.JSONDecodeError:
        rows = []
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rows + [entry], indent=2), encoding="utf-8")
    except OSError:  # online hosts such as Vercel don't allow saving files next to the app
        tmp = Path(tempfile.gettempdir()) / "match_log.json"
        if path != tmp:
            write_log(entry, tmp)
