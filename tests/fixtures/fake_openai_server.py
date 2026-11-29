"""Loopback fake OpenAI-compatible server for offline integration tests.

Only binds to 127.0.0.1; never contacts a real provider. Configurable scenarios
 mimic DeepSeek's reasoning_content rule, cache-hit usage fields, 429/500/slow
 replies and malformed JSON, with counters for all requests.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@dataclass
class FakeState:
    scenario: str = "healthy"
    submissions: bool = True
    usage: bool = True
    requests: int = 0
    errors_400: int = 0
    errors_429: int = 0
    errors_500: int = 0
    conversations: dict[str, int] = field(default_factory=dict)
    seen_reasoning: bool = True


class FakeOpenAIServer:
    def __init__(self, scenario: str = "healthy", submissions: bool = True, usage: bool = True):
        self.state = FakeState(scenario=scenario, submissions=submissions, usage=usage)
        handler = _make_handler(self.state)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


def _make_handler(state: FakeState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            state.requests += 1
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            msgs, tools = body.get("messages", []), body.get("tools")
            assistants = [m for m in msgs if m.get("role") == "assistant"]
            if tools and any("reasoning_content" not in m for m in assistants):
                state.seen_reasoning = False
                state.errors_400 += 1
                return self._send(400, {"error": {"message": "reasoning_content required"}})
            if state.scenario == "429":
                state.errors_429 += 1
                self.send_response(429)
                self.send_header("Retry-After", "0")
                self.end_headers()
                return
            if state.scenario == "500" and state.requests % 2 == 0:
                state.errors_500 += 1
                return self._send(500, {"error": {"message": "oops"}})
            if state.scenario == "slow":
                time.sleep(1.2)
            if state.scenario == "malformed":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"not json{")
                return

            step = len(assistants)
            pt = sum(len(json.dumps(m)) for m in msgs) // 4
            usage = None
            if state.usage:
                usage = {
                    "prompt_tokens": pt,
                    "completion_tokens": 400,
                    "total_tokens": pt + 400,
                    "prompt_cache_hit_tokens": pt // 2,
                    "prompt_cache_miss_tokens": pt - pt // 2,
                }
            msg: dict = {
                "role": "assistant",
                "content": None,
                "reasoning_content": f"thinking {step}",
            }
            if step == 0 and tools:
                msg["tool_calls"] = [
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": '{"path":"solution.py"}'},
                    }
                ]
            elif step == 1 and tools and state.submissions:
                msg["tool_calls"] = [
                    {
                        "id": "call_2",
                        "type": "function",
                        "function": {"name": "submit", "arguments": "{}"},
                    }
                ]
            else:
                msg["content"] = "I have fixed the bug in solution.py."
            resp = {
                "id": "fake",
                "object": "chat.completion",
                "model": "fake",
                "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            }
            if usage is not None:
                resp["usage"] = usage
            self._send(200, resp)

        def _send(self, code: int, payload) -> None:
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler
