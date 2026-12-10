#!/usr/bin/env python3
"""Dependency-free security checks for the Python package.

Detects calls that are inappropriate for a stdin/stdout JSON protocol client.
Run with: python scripts/security_check.py
"""

from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "termux_android_bridge"
FORBIDDEN_CALLS = {"eval", "exec", "system"}
FORBIDDEN_NAMES = {"pickle", "marshal", "yaml"}


def check_file(path: pathlib.Path) -> list[str]:
    problems: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] in FORBIDDEN_NAMES:
                    problems.append(f"line {node.lineno}: unsafe module {alias.name}")
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".", 1)[0] in FORBIDDEN_NAMES:
                problems.append(f"line {node.lineno}: unsafe module {node.module}")
        elif isinstance(node, ast.Call):
            function = node.func
            name = function.id if isinstance(function, ast.Name) else ""
            if isinstance(function, ast.Attribute):
                name = function.attr
            if name in FORBIDDEN_CALLS:
                problems.append(f"line {node.lineno}: forbidden call {name}()")
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant):
                    if keyword.value.value is True:
                        problems.append(f"line {node.lineno}: shell=True is forbidden")
    return problems


def main() -> int:
    failed = False
    for path in sorted(SOURCE.rglob("*.py")):
        problems = check_file(path)
        relative = path.relative_to(ROOT)
        if problems:
            failed = True
            for problem in problems:
                print(f"{relative}: {problem}")
        else:
            print(f"{relative}: OK")
    if failed:
        print("Security checks failed.", file=sys.stderr)
        return 1
    print("Security checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
