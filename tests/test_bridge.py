"""Tests for bridge requests, errors, timeouts and lifecycle."""

import sys
import unittest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from termux_android_bridge import (
    AmbiguousOverloadError,
    AndroidBridge,
    BridgeClosedError,
    JavaClass,
    JavaClassNotFoundError,
    JavaError,
)
from termux_android_bridge.backend import SubprocessBackend
from termux_android_bridge.exceptions import BridgeTimeoutError

try:
    from . import FakeBackend, failure, ok, timeout
except ImportError:  # unittest discover -s tests
    from tests import FakeBackend, failure, ok, timeout


class BridgeTests(unittest.TestCase):
    def test_ping_uses_request_id_one(self):
        backend = FakeBackend([lambda request: ok(request, result={"pong": True})])
        bridge = AndroidBridge(backend=backend)
        self.assertTrue(bridge.ping())
        self.assertEqual(backend.last, {"id": 1, "op": "ping"})
        bridge.close()

    def test_request_ids_increment(self):
        backend = FakeBackend(default=lambda request: ok(request, result={"pong": True}))
        with AndroidBridge(backend=backend) as bridge:
            bridge.ping()
            bridge.ping()
            bridge.ping()
        self.assertEqual([item["id"] for item in backend.requests[:3]], [1, 2, 3])

    def test_java_error_is_converted_to_exception(self):
        backend = FakeBackend([lambda request: failure(
            request, "java_exception", " boom ", java_class="java.lang.IllegalStateException"
        )])
        with AndroidBridge(backend=backend) as bridge:
            with self.assertRaises(JavaError) as caught:
                bridge.ping()
        self.assertEqual(caught.exception.java_class, "java.lang.IllegalStateException")
        self.assertEqual(caught.exception.java_type, "java_exception")

    def test_specific_error_types(self):
        backend = FakeBackend([
            lambda request: failure(request, "class_not_found", "no class"),
            lambda request: failure(request, "ambiguous_overload", "pick one"),
        ])
        with AndroidBridge(backend=backend) as bridge:
            with self.assertRaises(JavaClassNotFoundError):
                bridge.cls("missing.Class")
            with self.assertRaises(AmbiguousOverloadError):
                bridge.ping()
        self.assertEqual([item["op"] for item in backend.requests[:2]], ["class", "ping"])

    def test_timeout_is_propagated(self):
        backend = FakeBackend([timeout("timed out")])
        with AndroidBridge(backend=backend) as bridge:
            with self.assertRaises(BridgeTimeoutError):
                bridge.ping()

    def test_context_manager_sends_shutdown_and_closes_backend(self):
        backend = FakeBackend(default=lambda request: ok(request, result={"pong": True}))
        with AndroidBridge(backend=backend) as bridge:
            bridge.ping()
        self.assertEqual(backend.last["op"], "shutdown")
        self.assertTrue(backend.closed)
        with self.assertRaises(BridgeClosedError):
            bridge.ping()

    def test_close_is_idempotent(self):
        backend = FakeBackend()
        bridge = AndroidBridge(backend=backend)
        bridge.close()
        bridge.close()
        self.assertEqual(sum(1 for item in backend.requests if item["op"] == "shutdown"), 1)

    def test_cls_is_cached(self):
        backend = FakeBackend([
            lambda request: ok(request, result={"type": "class", "ref": 5,
                                                "class": "android.os.Build"}),
        ])
        with AndroidBridge(backend=backend) as bridge:
            first = bridge.cls("android.os.Build")
            second = bridge.cls("android.os.Build")
        self.assertIs(first, second)
        self.assertIsInstance(first, JavaClass)
        self.assertEqual(sum(1 for item in backend.requests if item["op"] == "class"), 1)

    def test_missing_dex_is_reported_before_starting(self):
        from pathlib import Path
        from termux_android_bridge.exceptions import BridgeProcessError
        missing = Path("/nonexistent/repl.dex")
        with self.assertRaises(BridgeProcessError):
            AndroidBridge(dex_path=missing, app_process="/nonexistent/app_process")

    def test_invalid_class_name_is_rejected(self):
        with AndroidBridge(backend=FakeBackend()) as bridge:
            with self.assertRaises(ValueError):
                bridge.cls("")

    def test_subprocess_backend_uses_expected_command(self):
        backend = SubprocessBackend(
            ["/system/bin/app_process", "-Xnoimage-dex2oat", "/", "Repl"],
            "/tmp/repl.dex",
        )
        self.assertEqual(backend.command[-1], "Repl")
        self.assertEqual(backend.classpath, "/tmp/repl.dex")
        self.assertFalse(backend.is_alive())
        backend.close()


if __name__ == "__main__":
    unittest.main()
