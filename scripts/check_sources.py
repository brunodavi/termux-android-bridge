#!/usr/bin/env python3
"""Dependency-free source checks for the Python package and tests.

Checks syntax, formatting basics and that no third-party runtime imports are
used. Run with: python scripts/check_sources.py
"""

from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGETS = [ROOT / "src", ROOT / "tests"]
FIRST_PARTY = {"termux_android_bridge", "tests"}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {
    "__future__",
    "argparse",
    "ast",
    "atexit",
    "collections",
    "json",
    "os",
    "pathlib",
    "select",
    "subprocess",
    "sys",
    "threading",
    "time",
    "typing",
    "unittest",
}
ALLOWED = STDLIB | FIRST_PARTY
MAX_LINE_LENGTH = 100


def check_file(path: pathlib.Path) -> list[str]:
    problems: list[str] = []
    source = path.read_text(encoding="utf-8")
    if not source.endswith("\n"):
        problems.append("missing final newline")
    for number, line in enumerate(source.splitlines(), start=1):
        if line.rstrip() != line:
            problems.append(f"line {number}: trailing whitespace")
        if "\t" in line:
            problems.append(f"line {number}: tab character")
        if len(line) > MAX_LINE_LENGTH:
            problems.append(f"line {number}: longer than {MAX_LINE_LENGTH} characters")
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        problems.append(f"syntax error: {exc}")
        return problems
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top_level = alias.name.split(".", 1)[0]
                if top_level not in ALLOWED:
                    problems.append(f"line {node.lineno}: non-standard import {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                top_level = node.module.split(".", 1)[0]
                if top_level not in ALLOWED:
                    problems.append(f"line {node.lineno}: non-standard import {node.module}")
    return problems


def main() -> int:
    failed = False
    for target in TARGETS:
        for path in sorted(target.rglob("*.py")):
            problems = check_file(path)
            relative = path.relative_to(ROOT)
            if problems:
                failed = True
                for problem in problems:
                    print(f"{relative}: {problem}")
            else:
                print(f"{relative}: OK")
    if failed:
        print("Source checks failed.", file=sys.stderr)
        return 1
    print("Source checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
