"""Tests for JSON Lines encoding, decoding and value conversion."""

import sys
import unittest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from termux_android_bridge.exceptions import ProtocolError
from termux_android_bridge.protocol import (
    decode_request,
    decode_response,
    encode_request,
    encode_response,
    from_wire,
    to_wire,
)


class FakeProxy:
    def __init__(self, ref):
        self.ref = ref


class ProtocolTests(unittest.TestCase):
    def test_request_serialization_preserves_id_and_op(self):
        line = encode_request(12, "class", name="android.os.Build")
        request = decode_request(line)
        self.assertEqual(request, {"id": 12, "op": "class", "name": "android.os.Build"})

    def test_request_with_empty_arguments(self):
        request = decode_request(encode_request(1, "ping"))
        self.assertEqual(request["id"], 1)
        self.assertEqual(request["op"], "ping")
        self.assertNotIn("args", request)

    def test_response_serialization_preserves_id(self):
        line = encode_response(7, True, result={"ref": 3, "class": "android.os.Build"})
        response = decode_response(line, expected_id=7)
        self.assertTrue(response["ok"])
        self.assertEqual(response["result"]["ref"], 3)

    def test_failed_response_requires_error_object(self):
        with self.assertRaises(ProtocolError):
            decode_response('{"id":1,"ok":false}')

    def test_invalid_json_is_rejected(self):
        with self.assertRaises(ProtocolError):
            decode_response("not json")
        with self.assertRaises(ProtocolError):
            decode_request("[1,2,3]")

    def test_missing_fields_are_rejected(self):
        with self.assertRaises(ProtocolError):
            decode_request('{"id":1}')
        with self.assertRaises(ProtocolError):
            decode_response('{"ok":true}')

    def test_response_id_mismatch_is_rejected(self):
        with self.assertRaises(ProtocolError):
            decode_response('{"id":2,"ok":true}', expected_id=1)

    def test_to_wire_converts_scalars_lists_and_references(self):
        proxy = FakeProxy(9)
        value = to_wire(
            [None, True, 5, 1.5, "text", proxy],
            lambda item: {"type": "object", "ref": item.ref, "class": "X"},
        )
        self.assertEqual(value[:5], [None, True, 5, 1.5, "text"])
        self.assertEqual(value[5]["ref"], 9)

    def test_to_wire_rejects_unknown_types(self):
        def reject(value):
            raise TypeError("unsupported")

        with self.assertRaises(TypeError):
            to_wire(object(), reject)

    def test_from_wire_resolves_references_and_nested_values(self):
        descriptor = {"type": "object", "ref": 4, "class": "java.lang.Object"}
        proxy = FakeProxy(4)
        resolved = from_wire(
            {"value": [1, descriptor]},
            lambda item: proxy if item["ref"] == 4 else None,
        )
        self.assertIs(resolved["value"][1], proxy)
        self.assertEqual(resolved["value"][0], 1)

    def test_from_wire_keeps_plain_objects(self):
        self.assertEqual(from_wire({"a": 1}, lambda item: None), {"a": 1})


if __name__ == "__main__":
    unittest.main()
