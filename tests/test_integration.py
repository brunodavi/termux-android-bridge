"""Android integration tests; skipped automatically off-device."""

import os
import sys
import unittest
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent.parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from termux_android_bridge import AndroidBridge, default_dex_path

ANDROID_AVAILABLE = (
    (sys.platform.startswith("android")
     or (sys.platform.startswith("linux") and os.path.exists("/system/bin/linker64")))
    and os.path.exists("/system/bin/app_process")
    and bool(os.environ.get("PREFIX"))
)
DEX_AVAILABLE = default_dex_path().is_file()


@unittest.skipUnless(ANDROID_AVAILABLE, "requires Android with /system/bin/app_process")
@unittest.skipUnless(DEX_AVAILABLE, "requires the packaged runtime/repl.dex")
class IntegrationTests(unittest.TestCase):
    def test_ping_and_static_fields(self):
        with AndroidBridge(timeout=20.0) as android:
            self.assertTrue(android.ping())
            build = android.cls("android.os.Build")
            self.assertIsInstance(build.MODEL, str)
            self.assertIsInstance(build.MANUFACTURER, str)
            version = android.cls("android.os.Build$VERSION")
            self.assertIsInstance(version.SDK_INT, int)

    def test_describe_to_string_and_release(self):
        with AndroidBridge(timeout=20.0) as android:
            build = android.cls("android.os.Build")
            description = build.describe()
            self.assertEqual(description["class"], "android.os.Build")
            self.assertIn("MODEL", description["fieldNames"])
            value = android.cls("java.lang.StringBuilder").new("bridge")
            self.assertEqual(value.to_string(), "bridge")
            self.assertEqual(value.release(), value.ref)

    def test_generic_reflection_method_call(self):
        with AndroidBridge(timeout=20.0) as android:
            text = android.cls("java.lang.StringBuilder").new("termux")
            self.assertEqual(text.call("length"), 6)


if __name__ == "__main__":
    unittest.main()
