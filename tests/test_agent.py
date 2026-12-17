import json
from types import SimpleNamespace as NS

import pytest
from conftest import at

from surplus_match.agent import MAX_CALLS, MatchSession, stated_refrigeration
from surplus_match.rules import RuleError


def use(name, i=1, **args):
    return NS(type="tool_use", id=f"t{i}", name=name, input=args)


class Scripted:
    """Plays back a fixed list of model answers."""

    def __init__(self, *steps):
        self.steps, self.messages, self.seen = list(steps), self, []

    def create(self, **kw):
        self.seen.append([dict(m) for m in kw["messages"]])
        step = self.steps.pop(0) if self.steps else [NS(type="text", text="ok")]
        if isinstance(step, Exception):
            raise step
        return NS(content=step, stop_reason="end_turn")


FACTS = dict(food="salads", pounds=40, neighborhood="Coney Island-Sea Gate", deadline="20:00",
             needs_refrigeration=True)
TEXT = "40 lbs of salads in Coney Island-Sea Gate, needs refrigeration, by 8pm"


def session(world, *steps, **kw):
    return MatchSession(world, Scripted(*steps), at("17:00"), log_path=kw.get("log"))


def result(ses, n=-1):
    """The last tool result given to the model."""
    last = [m for m in ses.messages if m["role"] == "user" and isinstance(m["content"], list)][n]
    return json.loads(last["content"][-1]["content"])


def test_main_demo_decline_then_accept(run):
    s = run("main")
    assert s.status == "needs_approval" and s.pending["site_id"] == "FB5139" and not s.offers
    s.approve(s.pending["message"])
    assert s.offers[0]["reply"] == "decline" and s.status == "needs_approval"
    assert s.pending["site_id"] not in ("FB5139", "FB5140")
    s.approve(s.pending["message"] + " Edited.")
    assert s.outcome == "matched" and s.logged and s.offers[1]["message"].endswith("Edited.")
    assert len(json.loads(s.log_path.read_text())) == 1


def test_other_samples(run):
    s = run("missing")
    assert s.status == "needs_reply" and not s.donation
    s.say("yes")
    assert s.status == "needs_approval" and s.donation.needs_refrigeration
    s = run("large")
    assert s.outcome == "leads" and s.leads and not s.offers
    s = run("easy")
    s.approve(s.pending["message"])
    assert s.outcome == "matched" and len(s.offers) == 1
    s = run("market")
    assert s.donation.place == "Union Square Greenmarket" and s.status == "needs_approval"
    s = run("tight")
    assert s.search["rejected"].get("can't arrive before the deadline")


def test_skip_moves_on(run):
    s = run("main")
    s.skip()
    assert s.status == "needs_approval" and s.pending["site_id"] != "FB5139" and not s.offers


def test_nothing_is_sent_without_approval(world):
    s = session(world, [use("find_pantries", **FACTS)], [use("send_offer", 2, site_id="FB5139", message="Hi")])
    s.say(TEXT)
    assert s.status == "needs_approval" and s.offers == []
    with pytest.raises(RuleError):
        s._deliver("FB5139", "Hi")
    s._approved.add(("FB5139", "Hi"))
    with pytest.raises(RuleError):
        s._deliver("FB5139", "Something else")


def test_no_repeat_and_no_leads_as_offers(world):
    s = session(world, [use("find_pantries", **FACTS)], [use("send_offer", 2, site_id="FB5139", message="Hi")],
                [use("send_offer", 3, site_id="FB5139", message="Again")],
                [use("send_offer", 4, site_id=world.cfc[0]["cfc_id"], message="Hi")])
    s.say(TEXT)
    s.approve("Hi")
    errors = [json.loads(m["content"][0]["content"]).get("error", "") for m in s.messages
              if m["role"] == "user" and isinstance(m["content"], list)]
    assert any("already been asked" in e for e in errors)
    assert any("only go to confirmed sites" in e for e in errors)
    assert len(s.offers) == 1


def test_leads_blocked_while_a_site_remains(world):
    s = session(world, [use("find_pantries", **FACTS)], [use("find_backup_leads", 2)])
    s.say(TEXT)
    assert "no confirmed site is left" in result(s)["error"] and s.leads == []


def test_five_offer_limit(world):
    s = session(world, [use("find_pantries", **FACTS)])
    s.say(TEXT)
    s.offers = [{"site_id": f"x{i}"} for i in range(5)]
    with pytest.raises(RuleError, match="limit of 5"):
        s._check_offer("FB5139")
    assert s._find_leads()["leads"]


def test_refrigeration_is_never_guessed(world):
    s = session(world, [use("find_pantries", **FACTS)])
    s.say("40 lbs of salads in Coney Island-Sea Gate by 8pm")
    assert "Ask them" in result(s)["error"]
    s = session(world, [use("find_pantries", **{**FACTS, "needs_refrigeration": False})])
    s.say(TEXT)
    assert "conflicts" in result(s)["error"]


@pytest.mark.parametrize("turns,want", [
    ([("user", "They need refrigeration")], True),
    ([("user", "They don't need refrigeration")], False),
    ([("user", "They don’t need to be refrigerated")], False),
    ([("user", "Shelf-stable cans")], False),
    ([("user", "Keep them cold please")], True),
    ([("user", "40 lbs of rice")], None),
    ([("user", "rice"), ("assistant", "Does it need refrigeration?"), ("user", "no")], False),
    ([("user", "iced cold buns"), ("assistant", "Does it need refrigeration?"), ("user", "No, it doesn't")], False),
    ([("user", "rice"), ("assistant", "How many pounds?"), ("user", "yes")], None),
])
def test_stated_refrigeration(turns, want):
    assert stated_refrigeration(turns) is want


def test_details_locked_after_an_offer(world):
    s = session(world, [use("find_pantries", **FACTS)], [use("send_offer", 2, site_id="FB5139", message="Hi")],
                [use("find_pantries", 3, **{**FACTS, "pounds": 5})])
    s.say(TEXT)
    s.approve("Hi")
    assert "can't change" in result(s)["error"] and s.donation.pounds == 40


def test_call_cap_and_api_errors(world):
    s = session(world, *[[use("get_need", i, nta_code="BK1302")] for i in range(30)])
    s.say(TEXT)
    assert s.status == "error" and s.calls == MAX_CALLS
    s = session(world, ConnectionError("x"), [NS(type="text", text="Where is it?")])
    s.say(TEXT)
    assert s.status == "error" and "internet" in s.events[-1]["text"]
    s.retry()
    assert s.status == "needs_reply"


def test_every_tool_call_gets_one_answer(world):
    """The Claude API rejects a conversation where a tool call has no result."""
    s = session(world, [use("find_pantries", 1, **FACTS), use("get_need", 2, nta_code="BK1302")],
                [use("get_need", 3, nta_code="BK1302"), use("send_offer", 4, site_id="FB5139", message="A"),
                 use("send_offer", 5, site_id="FB5148", message="B")])
    s.say(TEXT)
    s.approve("A")
    for i, m in enumerate(s.messages):
        if m["role"] == "assistant":
            ids = {b.id for b in m["content"] if b.type == "tool_use"}
            if ids:
                assert ids == {r["tool_use_id"] for r in s.messages[i + 1]["content"]}
    assert [m["role"] for m in s.messages] == ["user", "assistant"] * (len(s.messages) // 2)


def test_reason_is_shown_before_approval(world):
    s = session(world, [use("find_pantries", **FACTS)],
                [use("send_offer", 2, site_id="FB5139", reason="Closest, with the highest need.", message="Hi")])
    s.say(TEXT)
    assert s.status == "needs_approval" and not s.offers
    assert s.events[-1] == {"kind": "agent", "text": "Closest, with the highest need."}
