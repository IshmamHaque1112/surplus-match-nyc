"""Turns data/CFC_ACTIVE.pdf into data/generated/cfc_programs.csv.

Run from the project folder:  python scripts/parse_cfc.py
"""
import csv
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surplus_match.geo import borough_from_zip  # noqa: E402
from surplus_match.schedule import parse_schedule  # noqa: E402

PDF = ROOT / "data" / "CFC_ACTIVE.pdf"
OUT = ROOT / "data" / "generated"
# Left edge of each column, in PDF points.
COLS = {"id": 80.2, "type": 110.8, "program": 140.4, "phone": 391.6, "address": 462.6,
        "boro": 677.8, "zip": 699.8, "days": 729.7, "hours": 819.5}


def page_rows(page):
    """Each cell is drawn as one run of characters that starts at a column's left edge.
    Following the drawing order keeps long names apart from the phone beside them."""
    rows, cur, prev = {}, None, None
    tops = sorted({c["top"] for c in page.chars if abs(c["x0"] - COLS["id"]) < 3 and c["text"].isdigit()})
    for ch in page.chars:
        top = min(tops, key=lambda t: abs(t - ch["top"]))
        if abs(top - ch["top"]) > 5:
            continue
        jump = prev is None or abs(ch["x0"] - prev["x1"]) > 1.5 or abs(prev["top"] - ch["top"]) > 5
        if jump:
            col = next((c for c, x in COLS.items() if abs(x - ch["x0"]) < 3), None)
            if col:
                cur = (top, col)
        if cur and cur[0] == top:
            rows.setdefault(top, {}).setdefault(cur[1], "")
            rows[top][cur[1]] += ch["text"]
        prev = ch
    return [{c: " ".join(r.get(c, "").split()) for c in COLS}
            for _, r in sorted(rows.items()) if re.fullmatch(r"\d{5}", r.get("id", "").strip())]


def main():
    rows = []
    with pdfplumber.open(PDF) as pdf:
        text = pdf.pages[0].extract_text()
        for page in pdf.pages:
            rows += page_rows(page)
    as_of = re.search(r"\b(\d{1,2}/\d{1,2}/\d{4})\b", text).group(1)
    expected = {"FP": int(re.search(r"FP=\s*(\d+)", text).group(1)),
                "SK": int(re.search(r"SK=\s*(\d+)", text).group(1))}
    got = Counter(r["type"][:2] for r in rows)
    print(f"List date {as_of}. PDF says {expected}; parsed {dict(got)}; total {len(rows)}")
    total = sum(expected.values())
    if abs(len(rows) - total) / total > 0.02:
        sys.exit("STOP: the parsed count is more than 2% off the PDF's own total.")

    out = []
    for r in rows:
        # A few long cells touch the next one in the PDF, so split them here.
        if not r["phone"] and (m := re.search(r"\(?\d{3}\)?[\s-]*\d{3}-\d{4}$", r["program"])):
            r["program"], r["phone"] = r["program"][:m.start()].strip(), m[0]
        if not r["address"] and (m := re.match(r"(.*?\d{4}(?:\s*\(\w+\))?)\s*(\d+ .*)", r["phone"])):
            r["phone"], r["address"] = m[1], m[2]
        r["address"] = re.sub(r"(?<=[A-Z)])(?<!\s)(BK|BX|QN|SI|NY)$", "", r["address"])
        missing = [c for c in ("program", "address", "zip", "days", "hours") if not r[c]]
        if missing or not re.fullmatch(r"\d{5}", r["zip"]):
            print("CHECK ROW", r)
        m = re.search(r"\(?(\d{3})\)?[\s-]*(\d{3})[\s-]*(\d{4})", r["phone"])
        ext = re.search(r"\((EXT\.?|X)?\s*(\d+)\)$", r["phone"].upper())
        phone = f"{m[1]}-{m[2]}-{m[3]}" + (f" ext. {ext[2]}" if ext else "") if m else ""
        sched = parse_schedule(r["days"], r["hours"])
        out.append({
            "cfc_id": r["id"], "type_code": r["type"],
            "type": "Food Pantry" if r["type"].startswith("FP") else "Soup Kitchen",
            "name": r["program"], "phone": phone, "address": r["address"],
            "borough": borough_from_zip(r["zip"]) or "", "zip": r["zip"],
            "days_text": r["days"], "hours_text": r["hours"],
            "schedule_json": json.dumps(sched), "list_date": as_of})
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "cfc_programs.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, out[0].keys())
        w.writeheader()
        w.writerows(out)

    unread = [o for o in out if not json.loads(o["schedule_json"])["complete"]]
    no_time = [o for o in out if any(x["hours"] is None
               for x in json.loads(o["schedule_json"])["rules"])]
    print(f"No phone: {sum(not o['phone'] for o in out)}")
    print(f"Day text not fully read: {len(unread)}", [o["days_text"] for o in unread])
    print(f"Time text not fully read: {len(no_time)}", [o["hours_text"] for o in no_time])
    print("\n10 random rows to compare with the PDF:")
    for o in random.Random(1).sample(out, 10):
        print("  ", " | ".join(o[k] for k in
              ("cfc_id", "type_code", "name", "phone", "address", "zip", "days_text", "hours_text")))


if __name__ == "__main__":
    main()
