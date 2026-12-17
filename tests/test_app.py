"""Runs the real screens without a browser."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("DEMO_PASSCODE", "")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return at


def click(at, label):
    next(b for b in at.button if b.label == label).click()
    at.run()
    assert not at.exception


def text(at):
    return " ".join(str(x.value) for kind in ("markdown", "caption", "info", "warning", "success", "error")
                    for x in getattr(at, kind))


def test_main_demo_on_screen(app):
    assert "Offline demo" in text(app)
    app.selectbox(key="sample").select("Main demo: first pantry says no").run()
    click(app, "Find a pantry")
    click(app, "Approve and send")
    assert "said no" in text(app)
    click(app, "Approve and send")
    assert "said yes" in text(app)


def test_market_and_leads_samples(app):
    app.selectbox(key="sample").select("Farmers market produce").run()
    click(app, "Find a pantry")
    assert "Approve this offer" in text(app)
    app.selectbox(key="sample").select("Too large: needs phone calls").run()
    click(app, "Find a pantry")
    assert "Places to call first" in text(app)


def test_seasonal_markets_hidden_by_default(app):
    app.radio(key="donor_kind").set_value("A farmers market").run()
    assert len(app.selectbox(key="market_pick").options) == 29
    app.checkbox(key="seasonal").check().run()
    assert not app.exception and len(app.selectbox(key="market_pick").options) > 90


def test_business_donor_and_food_filters(app):
    app.radio(key="donor_kind").set_value("A restaurant or store").run()
    next(t for t in app.text_input if t.label == "Business name").input("bakery").run()
    assert not app.exception and "EPA estimate" in text(app)
    next(c for c in app.checkbox if c.label.startswith("Only pantries")).check().run()
    assert not app.exception


def test_passcode_protects_the_api_key(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("DEMO_PASSCODE", "pear-tree")
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert "Scripted demo" in text(at) and "AI model" not in text(at)
    box = lambda: next(t for t in at.text_input if t.label == "Team passcode")
    box().input("wrong")
    click(at, "Unlock")
    assert "isn't right" in text(at)
    box().input("pear-tree")
    click(at, "Unlock")
    assert "Scripted demo" not in text(at) and "AI model" in text(at)
