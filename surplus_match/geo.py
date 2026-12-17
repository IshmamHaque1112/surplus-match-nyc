"""Small location helpers: distance, ZIP to borough, and address matching."""
from __future__ import annotations

import math
import re

ZIP3 = {"100": "Manhattan", "101": "Manhattan", "102": "Manhattan", "103": "Staten Island",
        "104": "Bronx", "111": "Queens", "112": "Brooklyn", "113": "Queens",
        "114": "Queens", "116": "Queens"}
WORDS = {"STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "PLACE": "PL", "ROAD": "RD",
         "BOULEVARD": "BLVD", "PARKWAY": "PKWY", "DRIVE": "DR", "LANE": "LN",
         "COURT": "CT", "TERRACE": "TER", "EXPRESSWAY": "EXPY", "HIGHWAY": "HWY",
         "SQUARE": "SQ", "EAST": "E", "WEST": "W", "NORTH": "N", "SOUTH": "S",
         "SAINT": "ST", "FIRST": "1", "SECOND": "2", "THIRD": "3", "FOURTH": "4",
         "FIFTH": "5", "SIXTH": "6", "SEVENTH": "7", "EIGHTH": "8", "NINTH": "9",
         "TENTH": "10"}


def borough_from_zip(z: str) -> str | None:
    return "Queens" if z in ("11004", "11005") else ZIP3.get(str(z)[:3])


def in_nyc(lat, lon) -> bool:
    try:
        return 40.4 <= float(lat) <= 41.0 and -74.3 <= float(lon) <= -73.6
    except (TypeError, ValueError):
        return False


def miles(lat1, lon1, lat2, lon2) -> float:
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def clean_address(addr: str) -> str:
    """Street part only: drops notes in brackets, floors, suites and cross streets."""
    s = str(addr).upper()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.split(r"\s@|\sNEAR\s|\sNR\.?\s|,|\sSUITE\b|\sSTE\b|\sAPT\b|\s#|\s-\s*\d*(?:ST|ND|RD|TH)?\s*FL|"
                 r"\s\d+(?:ST|ND|RD|TH)\s+FL(?:OOR)?\b|\s-\s", s)[0]
    return " ".join(s.split())


def address_key(addr: str, zip_code: str) -> str:
    """Same key for '2866 West 17th Street' and '2866 W 17 St'."""
    s = clean_address(addr)
    s = re.sub(r"(\d)(?:ST|ND|RD|TH)\b", r"\1", s)
    s = re.sub(r"[.'’]", "", s)
    s = re.sub(r"[^A-Z0-9-]", " ", s)
    return " ".join(WORDS.get(w, w) for w in s.split()) + "|" + str(zip_code)[:5]
