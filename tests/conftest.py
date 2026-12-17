import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from surplus_match.agent import MatchSession  # noqa: E402
from surplus_match.data import load_world  # noqa: E402
from surplus_match.demo import SAMPLES, DemoBrain  # noqa: E402
from surplus_match.rules import NYC  # noqa: E402


@pytest.fixture(scope="session")
def world():
    return load_world()


def at(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(2026, 12, 16, h, m, tzinfo=NYC)


@pytest.fixture
def run(world, tmp_path):
    """Starts a sample in offline mode."""
    def go(sample_id):
        s = next(x for x in SAMPLES if x["id"] == sample_id)
        origin = next((m for m in world.markets if m["name"] == s.get("market")), None)
        ses = MatchSession(world, DemoBrain(s), at(s["time"]), origin=origin, log_path=tmp_path / "log.json")
        ses.say(s["text"])
        return ses
    return go
