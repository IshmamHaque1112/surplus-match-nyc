from dataclasses import replace

import pytest
from conftest import at

from surplus_match import rules
from surplus_match.data import load_world
from surplus_match.rules import Donation, RuleError


def coney(world, **kw):
    p = world.need["BK1302"]
    base = Donation("salads", 40, p["lat"], p["lon"], p["name"], at("20:00"), True)
    return replace(base, **kw)


def test_epa_filters_and_same_address_grouping(world):
    assert sum(len(s["epa_ids"]) for s in world.sites.values()) == 91
    assert len(world.sites) == 80
    assert set(world.sites["FB5139"]["epa_ids"]) == {"FB5139", "FB5140"}
    assert "FB5140" not in world.sites
    assert all(s["simulated"] for s in world.sites.values())


@pytest.mark.parametrize("change,sim,reason", [
    ({}, {"has_refrigeration": False}, "no refrigeration"),
    ({"pounds": 151}, {}, "not enough space"),
    ({"deadline": at("17:30")}, {}, "can't arrive before the deadline"),
    ({}, {"accepts_until": "17:20"}, "closed for drop-offs by then"),
    ({}, {}, None),
])
def test_each_rule(world, change, sim, reason):
    site = world.sites["FB5139"]
    site = {**site, "simulated": {**site["simulated"], **sim}}
    assert rules.check_site(coney(world, **change), site, at("17:00"), 0.2) == reason


def test_dry_food_does_not_need_a_fridge(world):
    site = world.sites["FB5139"]
    site = {**site, "simulated": {**site["simulated"], "has_refrigeration": False}}
    assert rules.check_site(coney(world, needs_refrigeration=False), site, at("17:00"), 0.2) is None


def test_ranking_formula():
    s = rules.score_site(need=8, distance=1.5, radius=3)
    assert s == {"score": 0.65, "need_part": 0.4, "near_part": 0.25}


def test_search_widens_only_when_nothing_is_left(world):
    d = coney(world)
    first = rules.qualifying(world, d, at("17:00"), set())
    assert first["radius_miles"] == 3 and first["sites"][0]["site_id"] == "FB5139"
    assert len(first["sites"]) >= 3
    tried = {s["site_id"] for s in first["sites"]}
    assert rules.qualifying(world, d, at("17:00"), tried)["radius_miles"] == 6


def test_unclear_neighborhood_asks(world):
    assert rules.find_place(world, "coney island")["nta"] == "BK1302"
    for text in ("Harlem", "Atlantis"):
        with pytest.raises(RuleError):
            rules.find_place(world, text)


def test_public_hours_never_affect_matching(world):
    d = Donation("x", 10, 40.8404, -73.9417, "WH", at("20:00"), False)
    before = rules.qualifying(world, d, at("17:00"), set())
    saved = {k: s["programs"] for k, s in world.sites.items()}
    try:
        for s in world.sites.values():
            s["programs"] = []
        after = rules.qualifying(world, d, at("17:00"), set())
    finally:
        for k, v in saved.items():
            world.sites[k]["programs"] = v
    assert [s["site_id"] for s in before["sites"]] == [s["site_id"] for s in after["sites"]]


def test_leads_order_and_exclusions(world):
    leads = rules.backup_leads(world, coney(world), at("17:00"))
    sources = [x["source"] for x in leads]
    assert 0 < len(leads) <= 5
    assert sources == sorted(sources, key=lambda s: s != "NYC CFC")
    assert {"NYC CFC", "Feed America"} == set(sources)
    assert all(x["distance_miles"] <= 6 and "call first" in x["status"] for x in leads)


def test_epa_no_is_never_a_lead(world):
    no = {c["key"] for c in world.cfc if "No" in c["epa_accepts"]}
    assert no
    for n in world.need.values():
        d = Donation("x", 10, n["lat"], n["lon"], "", at("20:00"), False)
        keys = {(x["name"], x["address"]) for x in rules.backup_leads(world, d, at("17:00")) if x["source"] == "NYC CFC"}
        bad = {(c["name"], c["address"]) for c in world.cfc if c["key"] in no and "No" in c["epa_accepts"]}
        assert not keys & bad


def test_feed_america_duplicates_removed(world):
    n = world.stats["feed"]
    assert n["near_epa"] > 0 and n["in_cfc"] > 0 and n["repeats"] > 0
    spots = [(f["lat"], f["lon"]) for f in world.feed]
    assert len(spots) == len(set(spots))


def test_city_list_is_complete(world):
    kinds = [c["type"] for c in world.cfc]
    assert (kinds.count("Food Pantry"), kinds.count("Soup Kitchen")) == (503, 77)


def test_runs_without_city_list(monkeypatch, tmp_path):
    import shutil

    from surplus_match import data
    for f in data.DATA.glob("*.csv"):
        shutil.copy(f, tmp_path)
    (tmp_path / "generated").mkdir()
    shutil.copy(data.DATA / "generated" / "simulated_pantries.json", tmp_path / "generated")
    monkeypatch.setattr(data, "DATA", tmp_path)
    w = load_world()
    assert w.cfc == [] and w.sites and any("city pantry list" in n for n in w.notes)


def test_log_works_where_the_app_folder_is_read_only(monkeypatch, tmp_path):
    monkeypatch.setattr(rules.tempfile, "gettempdir", lambda: str(tmp_path))
    blocked = tmp_path / "file"
    blocked.write_text("x")
    rules.write_log({"site": "A"}, blocked / "sub" / "log.json")
    assert "A" in (tmp_path / "match_log.json").read_text()
