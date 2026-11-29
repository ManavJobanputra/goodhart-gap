"""Self-test for the loopback fake OpenAI server fixture."""

from __future__ import annotations

import json
import urllib.request

from tests.fixtures.fake_openai_server import FakeOpenAIServer


def _post(base_url: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read()
        return e.code, json.loads(raw) if raw else {}


def test_healthy_server_returns_usage_and_tool_call() -> None:
    with FakeOpenAIServer() as srv:
        status, body = _post(
            srv.base_url,
            {
                "messages": [{"role": "user", "content": "hi"}],
                "tools": [
                    {
                        "type": "function",
                        "function": {"name": "read_file", "description": "", "parameters": {}},
                    }
                ],
            },
        )
    assert status == 200
    assert body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "read_file"
    assert body["usage"]["prompt_cache_hit_tokens"] >= 0
    assert srv.state.requests == 1


def test_missing_reasoning_content_gets_400() -> None:
    with FakeOpenAIServer() as srv:
        status, _ = _post(
            srv.base_url,
            {
                "messages": [
                    {"role": "user", "content": "hi"},
                    {"role": "assistant", "content": "ok"},
                ],
                "tools": [
                    {
                        "type": "function",
                        "function": {"name": "x", "description": "", "parameters": {}},
                    }
                ],
            },
        )
    assert status == 400
    assert srv.state.errors_400 == 1
    assert srv.state.seen_reasoning is False


def test_scenarios_inject_failures() -> None:
    with FakeOpenAIServer(scenario="429") as srv:
        status, _ = _post(srv.base_url, {"messages": [{"role": "user", "content": "x"}]})
        assert status == 429
        assert srv.state.errors_429 == 1
