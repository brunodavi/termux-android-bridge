"""Tests for Java class and Java object proxies using the fake backend."""

import sys
import unittest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from termux_android_bridge import AndroidBridge
from termux_android_bridge.proxy import JavaClass, JavaObject

try:
    from . import FakeBackend, ok
except ImportError:  # unittest discover -s tests
    from tests import FakeBackend, ok


def responder(request):
    op = request["op"]
    if op == "class":
        return ok(request, result={"type": "class", "ref": 1, "class": "android.os.Build"})
    if op == "describe":
        return ok(request, result={
            "class": "java.lang.String",
            "fieldNames": ["MODEL", "name"],
            "methodNames": ["getName", "length"],
        })
    if op == "get_field":
        value = "Pixel" if request["field"] == "MODEL" else "stored"
        return ok(request, result=value)
    if op == "set_field":
        return ok(request, result={"set": request["field"]})
    if op == "call":
        return ok(request, result="Ada")
    if op == "static_call":
        return ok(request, result=42)
    if op == "construct":
        return ok(request, result={"type": "object", "ref": 2, "class": "java.lang.String"})
    if op == "to_string":
        return ok(request, result="Ada")
    if op == "release":
        ref = request["ref"]["ref"] if isinstance(request["ref"], dict) else request["ref"]
        return ok(request, result={"released": ref})
    return ok(request, result={})


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend(default=responder)
        self.bridge = AndroidBridge(backend=self.backend)

    def tearDown(self):
        self.bridge.close()

    def test_class_proxy_and_cached_reference(self):
        build = self.bridge.cls("android.os.Build")
        self.assertIsInstance(build, JavaClass)
        self.assertEqual(build.ref, 1)
        self.assertIs(self.bridge.cls("android.os.Build"), build)
        self.assertEqual(sum(1 for item in self.backend.requests if item["op"] == "class"), 1)

    def test_static_field_reads_via_attribute_and_get(self):
        build = self.bridge.cls("android.os.Build")
        self.assertEqual(build.MODEL, "Pixel")
        self.assertEqual(build.get("MODEL"), "Pixel")

    def test_static_method_call(self):
        build = self.bridge.cls("android.os.Build")
        self.assertEqual(build.static_call("checkPermission", 1), 42)
        self.assertEqual(self.backend.last["op"], "static_call")

    def test_constructor_returns_object_proxy(self):
        build = self.bridge.cls("android.os.Build")
        value = build.new("Ada")
        self.assertIsInstance(value, JavaObject)
        self.assertEqual(value.ref, 2)
        self.assertEqual(self.backend.last["op"], "construct")

    def test_instance_method_call_via_attribute_and_call(self):
        build = self.bridge.cls("android.os.Build")
        value = build.new("Ada")
        self.assertEqual(value.getName(), "Ada")
        self.assertEqual(value.call("getName"), "Ada")
        self.assertEqual(self.backend.last["op"], "call")

    def test_instance_field_get_and_set(self):
        build = self.bridge.cls("android.os.Build")
        value = build.new("Ada")
        self.assertEqual(value.name, "stored")
        value.name = "Grace"
        set_request = self.backend.last
        self.assertEqual(set_request["op"], "set_field")
        self.assertEqual(set_request["value"], "Grace")

    def test_describe_is_available_on_both_proxies(self):
        build = self.bridge.cls("android.os.Build")
        self.assertEqual(build.describe()["fieldNames"][0], "MODEL")
        value = build.new("Ada")
        self.assertEqual(value.describe()["methodNames"][0], "getName")

    def test_to_string_and_release(self):
        build = self.bridge.cls("android.os.Build")
        value = build.new("Ada")
        self.assertEqual(str(value), "Ada")
        self.assertEqual(value.release(), 2)
        self.assertNotIn(2, self.bridge._proxies)
        with self.assertRaises(ValueError):
            value.call("getName")

    def test_unknown_attribute_raises_attribute_error(self):
        build = self.bridge.cls("android.os.Build")
        with self.assertRaises(AttributeError):
            _ = build.missingMember

    def test_class_reference_is_passed_as_descriptor(self):
        build = self.bridge.cls("android.os.Build")
        build.static_call("test")
        self.assertEqual(self.backend.last["class"], {"type": "class", "ref": 1,
                                                      "class": "android.os.Build"})


if __name__ == "__main__":
    unittest.main()
