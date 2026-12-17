"""Uses the real Anthropic SDK against a small local server, so no key or credit is needed."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest
from conftest import at

from surplus_match.agent import MatchSession

FACTS = dict(food="salads", pounds=40, neighborhood="Coney Island-Sea Gate", deadline="20:00",
             needs_refrigeration=True)


@pytest.fixture
def fake_claude():
    servers = []

    def start(answers, status=200):
        sent = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                sent.append(body)
                out = {"type": "error", "error": {"type": "authentication_error", "message": "no"}}
                if status == 200:
                    out = {"id": "m", "type": "message", "role": "assistant", "model": body["model"],
                           "content": answers[len(sent) - 1], "stop_reason": "tool_use", "stop_sequence": None,
                           "usage": {"input_tokens": 1, "output_tokens": 1}}
                data = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        srv = HTTPServer(("127.0.0.1", 0), Handler)
        servers.append(srv)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}"
        return anthropic.Anthropic(api_key="test", base_url=url, max_retries=0), sent
    yield start
    for s in servers:
        s.shutdown()


def offer(i, sid):
    return [{"type": "text", "text": "Best fit."},
            {"type": "tool_use", "id": f"o{i}", "name": "send_offer",
             "input": {"site_id": sid, "message": "Can you take 40 lbs of salads?"}}]


def test_sdk_round_trip(world, tmp_path, fake_claude):
    client, sent = fake_claude([
        [{"type": "tool_use", "id": "a", "name": "find_pantries", "input": FACTS}],
        offer(1, "FB5139"), offer(2, "FB5148"),
        [{"type": "tool_use", "id": "l", "name": "log_result", "input": {"site_id": "FB5148"}}],
        [{"type": "text", "text": "Done."}]])
    s = MatchSession(world, client, at("17:00"), model="claude-test", log_path=tmp_path / "log.json")
    s.say("40 lbs of salads in Coney Island-Sea Gate, needs refrigeration, by 8pm")
    s.approve(s.pending["message"])
    s.approve(s.pending["message"])
    assert s.outcome == "matched" and len(sent) == 5
    assert sent[0]["model"] == "claude-test" and len(sent[0]["tools"]) == 5
    assert sent[-1]["messages"][1]["content"][0]["type"] == "tool_use"


def test_bad_key_message(world, fake_claude):
    client, _ = fake_claude([], status=401)
    s = MatchSession(world, client, at("17:00"))
    s.say("hello")
    assert s.status == "error" and "API key" in s.events[-1]["text"]
