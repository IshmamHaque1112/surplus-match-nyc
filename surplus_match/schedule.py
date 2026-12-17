"""Reads the DAYS and HOURS text in the city's pantry list.

Rule: never guess. A part that is unclear is left unparsed, and the original text is
always kept so people can read it themselves.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

DAY = {
    "M": 0, "MON": 0, "TU": 1, "TUE": 1, "TUES": 1, "W": 2, "WED": 2,
    "TH": 3, "THU": 3, "THUR": 3, "THURS": 3, "F": 4, "FRI": 4,
    "SAT": 5, "SUN": 6,
}
ALL_WEEKS = [1, 2, 3, 4, 5]


def _split(text: str, sep: str) -> list[str]:
    """Split on sep, ignoring anything inside parentheses."""
    out, depth, cur = [], 0, ""
    for ch in text:
        depth += (ch == "(") - (ch == ")")
        if ch == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [p.strip() for p in out + [cur]]


def _weeks(text: str) -> list | None:
    """'(1,3)' -> [1, 3]. Returns None if unclear."""
    t = text.upper().replace("ONLY", "").strip()
    if re.fullmatch(r"CLOSED 5TH \w+", t):
        return [1, 2, 3, 4]
    weeks = []
    for part in t.split(","):
        part = part.strip()
        if part == "LAST":
            weeks.append("last")
            continue
        m = re.fullmatch(r"([1-5])(ST|ND|RD|TH)?", part)
        if not m:
            return None
        weeks.append(int(m.group(1)))
    return weeks


def _day_group(text: str) -> list[dict] | None:
    """'TUE,THUR' or 'SAT (1,3)' or 'MON-THUR' -> list of {day, weeks}."""
    rules = []
    for part in _split(text.upper(), ","):
        m = re.fullmatch(r"([1-5])(?:ST|ND|RD|TH)\s+([A-Z]+)", part)
        if m and m.group(2) in DAY:
            rules.append({"day": DAY[m.group(2)], "weeks": [int(m.group(1))]})
            continue
        m = re.fullmatch(r"([A-Z]+)(?:\s*-\s*([A-Z]+))?\s*(?:\(([^()]*)\))?", part)
        if not m or m.group(1) not in DAY or (m.group(2) and m.group(2) not in DAY):
            return None
        weeks = ALL_WEEKS if m.group(3) is None else _weeks(m.group(3))
        if weeks is None:
            return None
        start = DAY[m.group(1)]
        end = DAY[m.group(2)] if m.group(2) else start
        if end < start:
            return None
        rules += [{"day": d, "weeks": weeks} for d in range(start, end + 1)]
    return rules or None


def _clock(hour: int, minute: int, mer: str) -> int:
    return (hour % 12 + (12 if mer == "P" else 0)) * 60 + minute


def _hours_group(text: str) -> list[list[str]] | None:
    """'9-11:30AM & 1-2PM' -> [['09:00','11:30'], ['13:00','14:00']]."""
    out = []
    for slot in text.upper().split("&"):
        m = re.fullmatch(
            r"(\d{1,2})(?::(\d{2}))?\s*([AP])?M?\s*-\s*(\d{1,2})(?::(\d{2}))?\s*([AP])M?",
            slot.strip())
        if not m:
            return None
        h1, m1, a1, h2, m2, a2 = m.groups()
        h1, h2, m1, m2 = int(h1), int(h2), int(m1 or 0), int(m2 or 0)
        if not (1 <= h1 <= 12 and 1 <= h2 <= 12 and m1 < 60 and m2 < 60):
            return None
        end = _clock(h2, m2, a2)
        start = _clock(h1, m1, a1 or a2)
        if a1 is None and start >= end:  # '9-12PM' means 9AM to 12PM
            start = _clock(h1, m1, "A" if a2 == "P" else "P")
        if start >= end:
            return None
        out.append([f"{start // 60:02d}:{start % 60:02d}", f"{end // 60:02d}:{end % 60:02d}"])
    return out


def parse_schedule(days: str, hours: str) -> dict:
    """Returns {rules, complete, appointment}.

    rules: [{day 0-6, weeks, hours or None}]. complete is False when any day text
    could not be read. hours is None when the time text could not be read.
    """
    day_parts = _split(days, "/")
    hour_parts = _split(hours, "/")
    if len(hour_parts) == 1:
        hour_parts = hour_parts * len(day_parts)
    if len(hour_parts) != len(day_parts):
        hour_parts = [""] * len(day_parts)
    rules, complete, appointment = [], True, False
    for d, h in zip(day_parts, hour_parts):
        by_appt = "APPT" in h.upper()
        appointment = appointment or by_appt
        group = _day_group(d)
        if group is None:
            complete = False
            continue
        slots = _hours_group(h)
        rules += [{**r, "hours": slots, "appointment": by_appt} for r in group]
    return {"rules": rules, "complete": complete, "appointment": appointment}


def status_on(schedule: dict, when: date) -> str:
    """'Scheduled today', 'Not scheduled today', 'By appointment' or 'Check schedule'."""
    week = (when.day - 1) // 7 + 1
    is_last = (when + timedelta(days=7)).month != when.month
    hits = [r for r in schedule["rules"]
            if r["day"] == when.weekday()
            and (week in r["weeks"] or (is_last and "last" in r["weeks"]))]
    if any(not r.get("appointment") for r in hits):
        return "Scheduled today"
    if hits:
        return "By appointment"
    return "Not scheduled today" if schedule["complete"] else "Check schedule"
