"""Termux Android Bridge: reflection access to Android classes from Termux Python."""

from .bridge import AndroidBridge, DEFAULT_APP_PROCESS, DEFAULT_TIMEOUT, default_dex_path
from .exceptions import (
    BridgeClosedError,
    BridgeError,
    BridgeProcessError,
    BridgeTimeoutError,
    JavaArgumentException,
    JavaClassNotFoundError,
    JavaError,
    JavaReferenceError,
    NoMatchingMethodError,
    AmbiguousOverloadError,
    ProtocolError,
)
from .proxy import JavaClass, JavaObject, JavaProxy

__all__ = [
    "AndroidBridge",
    "DEFAULT_APP_PROCESS",
    "DEFAULT_TIMEOUT",
    "default_dex_path",
    "JavaClass",
    "JavaObject",
    "JavaProxy",
    "BridgeError",
    "BridgeClosedError",
    "BridgeProcessError",
    "BridgeTimeoutError",
    "ProtocolError",
    "JavaError",
    "JavaClassNotFoundError",
    "JavaReferenceError",
    "JavaArgumentException",
    "NoMatchingMethodError",
    "AmbiguousOverloadError",
]

__version__ = "0.1.0"
