"""Shared test helpers. No Android runtime is required for unit tests."""

import json
import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from termux_android_bridge.exceptions import BridgeTimeoutError


class FakeBackend:
    """Scripted in-memory replacement for the subprocess backend."""

    def __init__(self, responses=None, default=None):
        self.requests = []
        self.responses = list(responses or [])
        self.default = default or (lambda request: ok(request, result={}))
        self.closed = False
        self.alive = True

    def request(self, line):
        request = json.loads(line)
        self.requests.append(request)
        if self.responses:
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            if callable(response):
                return response(request)
            return response
        return self.default(request)

    def is_alive(self):
        return self.alive and not self.closed

    def close(self):
        self.closed = True
        self.alive = False

    @property
    def last(self):
        return self.requests[-1] if self.requests else None


def ok(request, result=None, **extra):
    """Build a successful response matching a request id."""
    payload = {"id": request["id"], "ok": True}
    if result is not None:
        payload["result"] = result
    payload.update(extra)
    return json.dumps(payload)


def failure(request, error_type="java_exception", message="test failure", **extra):
    """Build a failed response matching a request id."""
    error = {"type": error_type, "message": message, "java_class": "java.lang.Exception"}
    error.update(extra)
    return json.dumps({"id": request["id"], "ok": False, "error": error})


def timeout(message="simulated timeout"):
    return BridgeTimeoutError(message)
