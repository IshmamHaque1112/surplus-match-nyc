"""Creates SIMULATED refrigeration, capacity, cutoff times and replies for the demo.

None of this is real information about any pantry.
Run:  python scripts/make_simulated.py
"""
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from surplus_match.data import confirmed_sites, load_epa  # noqa: E402

REASONS = ["Our fridge is full tonight", "We are short on volunteers today",
           "We already have plenty of this item", "Our storage room is full"]
# Fixed values so the main demo always tells the same story.
FRIDGE_NO = {"has_refrigeration": True, "capacity_lbs": 150, "accepts_until": "20:00",
             "reply": "decline", "decline_reason": "Our fridge is full tonight"}
YES = {"has_refrigeration": True, "capacity_lbs": 120, "accepts_until": "20:00",
       "reply": "accept", "decline_reason": ""}
DEMO = {"FB5139": FRIDGE_NO, "FB5114": YES, "FB5148": YES,
        "FB5511": YES}  # Community League of the Heights accepts first time


def main():
    rng, out = random.Random(2026), {}
    for sid in sorted(confirmed_sites(load_epa(), {})):
        reply = "accept" if rng.random() < 0.6 else "decline"
        out[sid] = {"has_refrigeration": rng.random() < 0.65,
                    "capacity_lbs": rng.choice([50, 80, 100, 150, 200, 300, 500]),
                    "accepts_until": rng.choice(["17:00", "18:00", "19:00", "20:00", "21:00"]),
                    "reply": reply,
                    "decline_reason": rng.choice(REASONS[1:]) if reply == "decline" else ""}
    for sid, v in DEMO.items():
        assert sid in out, sid
        out[sid] = v
    p = ROOT / "data" / "generated" / "simulated_pantries.json"
    p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(len(out), "sites written")


if __name__ == "__main__":
    main()
