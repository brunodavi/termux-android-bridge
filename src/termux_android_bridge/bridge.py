"""Python client for the persistent Java DEX reflection server."""

from __future__ import annotations

import os
from importlib.resources import files
from pathlib import Path
from typing import Any

from .backend import SubprocessBackend
from .exceptions import (
    AmbiguousOverloadError,
    BridgeClosedError,
    BridgeProcessError,
    JavaArgumentException,
    JavaClassNotFoundError,
    JavaError,
    JavaReferenceError,
    NoMatchingMethodError,
)
from .protocol import decode_response, encode_request, from_wire, to_wire
from .proxy import JavaClass, JavaObject, JavaProxy

DEFAULT_APP_PROCESS = "/system/bin/app_process"
DEFAULT_TIMEOUT = 10.0
DEFAULT_MAIN_CLASS = "Repl"

_ERROR_TYPES = {
    "class_not_found": JavaClassNotFoundError,
    "invalid_ref": JavaReferenceError,
    "no_such_field": JavaReferenceError,
    "argument_type": JavaArgumentException,
    "no_matching_overload": NoMatchingMethodError,
    "ambiguous_overload": AmbiguousOverloadError,
}


def default_dex_path() -> Path:
    """Locate the packaged DEX relative to the installed Python package."""
    return Path(str(files("termux_android_bridge") / "runtime" / "repl.dex"))


class AndroidBridge:
    """Start, communicate with, and stop the Java reflection process.

    ``backend`` may be supplied in tests; in normal use the bridge creates a
    :class:`SubprocessBackend` running app_process with the packaged DEX.
    """

    def __init__(self, dex_path=None, timeout: float = DEFAULT_TIMEOUT,
                 app_process: str = DEFAULT_APP_PROCESS, backend=None):
        self._request_id = 0
        self._proxies: dict[int, JavaProxy] = {}
        self._classes: dict[str, JavaClass] = {}
        self._closed = False
        self._owns_backend = backend is None

        if backend is not None:
            self._backend = backend
            return

        app_process = str(app_process)
        if not os.path.exists(app_process):
            raise BridgeProcessError(
                "%s is unavailable; AndroidBridge requires Android/Termux" % app_process
            )
        dex = Path(str(dex_path)) if dex_path is not None else default_dex_path()
        if not dex.is_file() or dex.stat().st_size == 0:
            raise BridgeProcessError(
                "Packaged DEX is missing or empty: %s. Regenerate it with ./build.sh" % dex
            )
        self._backend = SubprocessBackend(
            [app_process, "-Xnoimage-dex2oat", "/", DEFAULT_MAIN_CLASS],
            str(dex),
            timeout=timeout,
        )
        try:
            self._backend.start()
        except Exception:
            self._backend.close()
            raise

    def __enter__(self) -> "AndroidBridge":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self.close()
        return False

    def close(self) -> None:
        """Gracefully shut down the Java process and release local proxies."""
        if self._closed:
            return
        try:
            if self._backend is not None and self._backend.is_alive():
                try:
                    self._request("shutdown")
                except Exception:
                    # Shutdown is best-effort; the backend still terminates the process.
                    pass
        finally:
            self._closed = True
            self._classes.clear()
            self._proxies.clear()
            if self._backend is not None:
                self._backend.close()

    def ping(self) -> bool:
        """Check that the Java runtime answers requests."""
        result = self._request("ping")
        return bool(result.get("pong")) if isinstance(result, dict) else bool(result)

    def cls(self, class_name: str) -> JavaClass:
        """Return a cached proxy for a Java class loaded with Class.forName."""
        self._check_open()
        if not isinstance(class_name, str) or not class_name:
            raise ValueError("class_name must be a non-empty string")
        if class_name in self._classes:
            return self._classes[class_name]
        result = self._request("class", name=class_name)
        proxy = JavaClass(self, int(result["ref"]), result.get("class", class_name))
        self._cache(proxy)
        self._classes[class_name] = proxy
        return proxy

    def info(self) -> dict[str, Any]:
        """Return local process and DEX information without extra protocol calls."""
        dex = default_dex_path()
        return {
            "dex": str(dex),
            "dex_exists": dex.is_file(),
            "app_process": DEFAULT_APP_PROCESS,
            "app_process_exists": os.path.exists(DEFAULT_APP_PROCESS),
            "pid": getattr(self._backend, "pid", None),
        }

    def _check_open(self) -> None:
        if self._closed:
            raise BridgeClosedError("AndroidBridge is closed")

    def _request(self, op: str, **params: Any) -> dict[str, Any]:
        self._check_open()
        self._request_id += 1
        request_id = self._request_id
        wire_params = {
            key: to_wire(value, self._encode_ref) for key, value in params.items()
        }
        line = encode_request(request_id, op, **wire_params)
        raw = self._backend.request(line)
        response = decode_response(raw, expected_id=request_id)
        if not response["ok"]:
            self._raise_java_error(response["error"])
        return response.get("result")

    def _raise_java_error(self, error: dict[str, Any]) -> None:
        java_type = str(error.get("type", "java_exception"))
        message = str(error.get("message", java_type))
        exception_class = _ERROR_TYPES.get(java_type, JavaError)
        raise exception_class(
            message,
            java_type=java_type,
            java_class=str(error.get("java_class", "")),
            details=error,
        )

    def _encode_ref(self, value: Any) -> dict[str, Any]:
        if isinstance(value, JavaProxy):
            self._check_open()
            return {"type": "class" if isinstance(value, JavaClass) else "object",
                    "ref": value.ref, "class": value.class_name}
        raise TypeError("Unsupported argument type: %s" % type(value).__name__)

    def _resolve_ref(self, descriptor: dict[str, Any]) -> JavaProxy:
        ref = int(descriptor["ref"])
        cached = self._proxies.get(ref)
        if cached is not None:
            return cached
        class_name = str(descriptor.get("class", ""))
        if descriptor.get("type") == "class":
            proxy = JavaClass(self, ref, class_name)
            self._classes.setdefault(class_name, proxy)
        else:
            proxy = JavaObject(self, ref, class_name)
        self._cache(proxy)
        return proxy

    def _cache(self, proxy: JavaProxy) -> None:
        self._proxies[proxy.ref] = proxy

    def _register_proxy(self, proxy: JavaProxy) -> None:
        self._proxies[proxy.ref] = proxy

    def _unregister_proxy(self, proxy: JavaProxy) -> None:
        if self._proxies.get(proxy.ref) is proxy:
            del self._proxies[proxy.ref]
        if isinstance(proxy, JavaClass) and self._classes.get(proxy.name) is proxy:
            del self._classes[proxy.name]
