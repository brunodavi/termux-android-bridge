"""Lightweight Python proxies for Java classes and objects."""

from __future__ import annotations

from typing import Any

from .protocol import from_wire


class JavaProxy:
    """Base class holding a reference to a Java object kept in the DEX process."""

    def __init__(self, bridge, ref: int, class_name: str = ""):
        object.__setattr__(self, "_bridge", bridge)
        object.__setattr__(self, "_ref", int(ref))
        object.__setattr__(self, "_class_name", class_name)
        object.__setattr__(self, "_metadata", None)
        object.__setattr__(self, "_released", False)
        bridge._register_proxy(self)

    @property
    def ref(self) -> int:
        """The integer reference used by the JSON Lines protocol."""
        return self._ref

    @property
    def class_name(self) -> str:
        return self._class_name

    def describe(self) -> dict[str, Any]:
        """Return class, field, method and constructor information."""
        return self._bridge._request("describe", ref=self)

    def to_string(self) -> str:
        """Return Java ``String.valueOf`` for the referenced object."""
        result = self._bridge._request("to_string", ref=self)
        return result if isinstance(result, str) else str(result)

    def release(self) -> int:
        """Release the Java reference. The proxy cannot be used afterwards."""
        if self._released:
            return self._ref
        result = self._bridge._request("release", ref=self)
        object.__setattr__(self, "_released", True)
        self._bridge._unregister_proxy(self)
        return int(result.get("released", self._ref))

    def _resolve(self, value):
        return from_wire(value, self._bridge._resolve_ref)

    def _ensure_metadata(self):
        metadata = self._metadata
        if metadata is None:
            description = self.describe()
            fields = description.get("fieldNames")
            methods = description.get("methodNames")
            if fields is None:
                fields = [_field_name(item) for item in description.get("fields", [])]
            if methods is None:
                methods = [_method_name(item) for item in description.get("methods", [])]
            metadata = (set(fields), set(methods))
            object.__setattr__(self, "_metadata", metadata)
        return metadata

    def _invoke(self, method_name: str, args):
        return self.call(method_name, *args)

    def _check_usable(self) -> None:
        if self._released:
            raise ValueError("Java reference %d has been released" % self._ref)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        fields, methods = self._ensure_metadata()
        if name in methods:
            return _MethodProxy(self, name)
        if name in fields:
            return self.get(name)
        raise AttributeError("%s has no Java field or method named %r" % (self._class_name, name))

    def __setattr__(self, name: str, value) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        fields, _ = self._ensure_metadata()
        if name not in fields:
            raise AttributeError("%s has no Java field named %r" % (self._class_name, name))
        self.set(name, value)

    def __str__(self) -> str:
        try:
            self._check_usable()
            return self.to_string()
        except Exception:
            return repr(self)

    def __repr__(self) -> str:
        return "<%s %s ref=%d>" % (type(self).__name__, self._class_name, self._ref)


class JavaObject(JavaProxy):
    """Proxy for an instance of a Java class."""

    def call(self, method_name: str, *args):
        """Invoke an instance method through reflection."""
        self._check_usable()
        result = self._bridge._request(
            "call", ref=self, method=method_name, args=list(args)
        )
        return self._resolve(result)

    def get(self, field_name: str):
        """Read a static or instance field through reflection."""
        self._check_usable()
        result = self._bridge._request("get_field", ref=self, field=field_name)
        return self._resolve(result)

    def set(self, field_name: str, value) -> None:
        """Write a static or instance field through reflection."""
        self._check_usable()
        self._bridge._request(
            "set_field", ref=self, field=field_name, value=value
        )


class JavaClass(JavaObject):
    """Proxy for a java.lang.Class reference, used for static members."""

    def __init__(self, bridge, ref: int, name: str):
        object.__setattr__(self, "_name", name)
        super().__init__(bridge, ref, name)

    def new(self, *args) -> JavaProxy:
        """Call a constructor and return a JavaObject proxy."""
        self._check_usable()
        result = self._bridge._request(
            "construct", **{"class": self}, **{"args": list(args)}
        )
        return self._resolve(result)

    def static_call(self, method_name: str, *args):
        """Invoke a static method through reflection."""
        self._check_usable()
        result = self._bridge._request(
            "static_call", **{"class": self}, method=method_name, args=list(args)
        )
        return self._resolve(result)

    def call(self, method_name: str, *args):
        """A class proxy's callable members are static methods."""
        return self.static_call(method_name, *args)

    def _invoke(self, method_name: str, args):
        return self.static_call(method_name, *args)

    @property
    def name(self) -> str:
        return self._name

    def __repr__(self) -> str:
        return "<JavaClass %s ref=%d>" % (self._name, self._ref)


class _MethodProxy:
    """Callable returned by attribute access on a Java proxy."""

    def __init__(self, owner: JavaProxy, name: str):
        self._owner = owner
        self._name = name

    def __call__(self, *args):
        self._owner._check_usable()
        return self._owner._invoke(self._name, list(args))

    def __repr__(self) -> str:
        return "<JavaMethod %s.%s>" % (self._owner.class_name, self._name)


def _field_name(description: str) -> str:
    text = description.strip()
    return text.split()[-1] if text else ""


def _method_name(description: str) -> str:
    text = description.strip()
    if "(" not in text:
        return text.split()[-1] if text else ""
    before_parenthesis = text[:text.index("(")].strip()
    return before_parenthesis.split()[-1] if before_parenthesis else ""
