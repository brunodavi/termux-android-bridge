"""JSON Lines protocol helpers and value conversion for the Python client."""

from __future__ import annotations

import json
from typing import Any, Callable

from .exceptions import ProtocolError


def encode_request(request_id: int, op: str, **params: Any) -> str:
    """Serialize one request into a single JSON line."""
    payload: dict[str, Any] = {"id": request_id, "op": op}
    payload.update(params)
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def decode_request(line: str) -> dict[str, Any]:
    """Parse and validate one request line."""
    payload = _parse_object(line, "request")
    if "id" not in payload or "op" not in payload:
        raise ProtocolError("Request must contain 'id' and 'op'")
    if not isinstance(payload["op"], str):
        raise ProtocolError("Request 'op' must be a string")
    return payload


def encode_response(response_id: Any, ok: bool, result: Any = None,
                    error: Any = None) -> str:
    """Serialize one response into a single JSON line (used by tests)."""
    payload: dict[str, Any] = {"id": response_id, "ok": bool(ok)}
    if result is not None:
        payload["result"] = result
    if error is not None:
        payload["error"] = error
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def decode_response(line: str, expected_id: int | None = None) -> dict[str, Any]:
    """Parse and validate one response line, optionally matching a request id."""
    payload = _parse_object(line, "response")
    if "id" not in payload:
        raise ProtocolError("Response must contain 'id'")
    if not isinstance(payload.get("ok"), bool):
        raise ProtocolError("Response 'ok' must be a boolean")
    if expected_id is not None and payload["id"] != expected_id:
        raise ProtocolError(
            "Response id mismatch: expected %r, received %r" % (expected_id, payload["id"])
        )
    if not payload["ok"] and not isinstance(payload.get("error"), dict):
        raise ProtocolError("Failed response must contain an 'error' object")
    return payload


def _parse_object(line: str, label: str) -> dict[str, Any]:
    try:
        payload = json.loads(line)
    except (TypeError, ValueError) as exc:
        raise ProtocolError("Invalid JSON %s: %s" % (label, exc)) from exc
    if not isinstance(payload, dict):
        raise ProtocolError("JSON %s must be an object" % label)
    return payload


def to_wire(value: Any, encode_ref: Callable[[Any], dict[str, Any]]) -> Any:
    """Convert Python values into JSON-safe values.

    Java proxies are converted by ``encode_ref`` into reference descriptors;
    they are never serialized themselves.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        return [to_wire(item, encode_ref) for item in value]
    if isinstance(value, dict):
        return {str(key): to_wire(item, encode_ref) for key, item in value.items()}
    return encode_ref(value)


def from_wire(value: Any, resolve_ref: Callable[[dict[str, Any]], Any]) -> Any:
    """Convert JSON values into Python values, resolving object references."""
    if isinstance(value, dict):
        if "ref" in value and isinstance(value["ref"], (int, float)):
            return resolve_ref(value)
        return {key: from_wire(item, resolve_ref) for key, item in value.items()}
    if isinstance(value, list):
        return [from_wire(item, resolve_ref) for item in value]
    return value
