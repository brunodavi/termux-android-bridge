"""Exception types used by the Python client."""


class BridgeError(Exception):
    """Base class for all errors raised by this package."""


class BridgeProcessError(BridgeError):
    """The Java process could not be started, died, or produced invalid output."""


class BridgeTimeoutError(BridgeError):
    """A request did not receive a response within the configured timeout."""


class BridgeClosedError(BridgeError):
    """A request was attempted on a closed bridge."""


class ProtocolError(BridgeError):
    """A JSON Lines message was malformed or did not match its request."""


class JavaError(BridgeError):
    """A Java-side error reported by the DEX runtime.

    ``java_type`` is the protocol error type and ``java_class`` is the class
    name of the original Java exception when available.
    """

    def __init__(self, message: str, java_type: str = "java_exception",
                 java_class: str = "", details=None):
        super().__init__(message)
        self.java_type = java_type
        self.java_class = java_class
        self.details = details or {}


class JavaClassNotFoundError(JavaError):
    """Class.forName failed in the Java runtime."""


class JavaReferenceError(JavaError):
    """An object reference was invalid or already released."""


class JavaArgumentException(JavaError):
    """An argument could not be converted to the target Java type."""


class NoMatchingMethodError(JavaError):
    """No method or constructor matched the supplied arguments."""


class AmbiguousOverloadError(JavaError):
    """More than one overload matched with equal priority."""
