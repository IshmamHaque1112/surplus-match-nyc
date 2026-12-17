"""Sample donations, and a scripted stand-in for Claude used in offline mode.

The stand-in goes through the same loop, rules and approvals as the real model. Only its
wording and reading of the donation are scripted, so it works with the samples only.
"""
from __future__ import annotations

import json
import re
from types import SimpleNamespace as NS

SAMPLES = [
    {"id": "main", "label": "Main demo: first pantry says no", "time": "17:00",
     "text": "We have 40 lbs of packaged vegetable salads in Coney Island-Sea Gate. They need "
             "refrigeration and must be delivered by 8pm.",
     "facts": {"food": "packaged vegetable salads", "pounds": 40, "neighborhood": "Coney Island-Sea Gate",
               "deadline": "20:00", "needs_refrigeration": True}},
    {"id": "missing", "label": "Missing detail", "time": "16:00",
     "text": "We have 60 lbs of wrapped sandwiches in Washington Heights (South). They have to arrive by 8pm.",
     "facts": {"food": "wrapped sandwiches", "pounds": 60, "neighborhood": "Washington Heights (South)",
               "deadline": "20:00", "needs_refrigeration": None}},
    {"id": "large", "label": "Too large: needs phone calls", "time": "14:00",
     "text": "We have 900 lbs of canned vegetables in Jackson Heights. They are shelf-stable and must be "
             "delivered by 8pm.",
     "facts": {"food": "canned vegetables", "pounds": 900, "neighborhood": "Jackson Heights",
               "deadline": "20:00", "needs_refrigeration": False}},
    {"id": "tight", "label": "Tight deadline", "time": "16:10",
     "text": "We have 25 lbs of bagels in Harlem (North). They don't need refrigeration but must arrive by 4:45pm.",
     "facts": {"food": "bagels", "pounds": 25, "neighborhood": "Harlem (North)",
               "deadline": "16:45", "needs_refrigeration": False}},
    {"id": "easy", "label": "Accepted first time", "time": "15:00",
     "text": "We have 30 lbs of yogurt cups in Washington Heights (South). They need refrigeration and must "
             "be delivered by 7pm.",
     "facts": {"food": "yogurt cups", "pounds": 30, "neighborhood": "Washington Heights (South)",
               "deadline": "19:00", "needs_refrigeration": True}},
    {"id": "market", "label": "Farmers market produce", "time": "15:30", "market": "Union Square Greenmarket",
     "text": "We have 80 lbs of apples and squash left at the market. They don't need refrigeration and must "
             "be delivered by 7pm. (Simulated surplus.)",
     "facts": {"food": "apples and squash", "pounds": 80, "neighborhood": "the market",
               "deadline": "19:00", "needs_refrigeration": False}},
]


class DemoBrain:
    """Looks like the Anthropic client, but follows a script."""

    def __init__(self, sample: dict):
        self.facts = dict(sample["facts"])
        self.messages = self
        self._n = 0

    def _use(self, name, **args):
        self._n += 1
        return NS(type="tool_use", id=f"demo_{self._n}", name=name, input=args)

    @staticmethod
    def _say(text):
        return NS(type="text", text=text)

    def create(self, messages, **_):
        return NS(content=self._next(messages), stop_reason="end_turn")

    def _offer(self, site, lead_in):
        f = self.facts
        hh, mm = map(int, f["deadline"].split(":"))
        due = f"{hh % 12 or 12}:{mm:02d} {'PM' if hh >= 12 else 'AM'}"
        cold = "It needs refrigeration" if f["needs_refrigeration"] else "It doesn't need refrigeration"
        msg = (f"Hello! We have {f['pounds']} lbs of {f['food']} to donate today. {cold}, and it has to be "
               f"delivered by {due}. Could you take it? Thank you!")
        why = (f"{lead_in}{site['name']} is {site['distance_miles']:.1f} miles away, and its neighborhood has a "
               f"need score of {site['need_score']:.1f} out of 10.")
        return [self._say(why), self._use("send_offer", site_id=site["site_id"], message=msg)]

    def _next(self, messages):
        last = messages[-1]["content"]
        if isinstance(last, str):  # the user just wrote something
            if self.facts["needs_refrigeration"] is None:
                said = re.search(r"<donation_text>(.*?)</donation_text>", last, re.S)[1].strip().lower()
                if len(messages) == 1 or not re.match(r"(yes|yeah|yep|no|nope)\b", said):
                    return [self._say(f"Do the {self.facts['food']} need refrigeration? Please answer yes or no.")]
                self.facts["needs_refrigeration"] = said.startswith("y")
            return [self._use("find_pantries", **self.facts)]
        r = json.loads(last[-1]["content"])
        if "error" in r:
            return [self._say("I can't continue with this donation: " + r["error"])]
        if "total_qualifying" in r:
            return self._offer(r["sites"][0], "") if r["sites"] else [self._use("find_backup_leads")]
        if r.get("status") == "declined":
            if r["remaining_options"]:
                return self._offer(r["remaining_options"][0], f"They said: \"{r['reason']}.\" I'll try the next site. ")
            return [self._use("find_pantries", **self.facts)]
        if r.get("status") == "skipped":
            return [self._use("find_pantries", **self.facts)]
        if r.get("status") == "accepted":
            return [self._use("log_result", site_id=r["site_id"])]
        if r.get("status") == "saved":
            return [self._say(f"Done. The {self.facts['pounds']} lbs of {self.facts['food']} have a home, "
                              "and the result is saved.")]
        if "leads" in r:
            if not r["leads"]:
                return [self._say("No confirmed site or backup lead is available within 6 miles.")]
            return [self._say(
                "No confirmed site can take this donation, so here are places to call. They are unconfirmed: I don't know "
                "whether they accept donations, have refrigeration or have enough space.\n\n"
                f"You could say: \"Hi, we have {self.facts['pounds']} lbs of {self.facts['food']} to donate today. Do you "
                "accept food donations, and could you take all or part of it?\"")]
        return [self._say("I'm not sure how to continue.")]
