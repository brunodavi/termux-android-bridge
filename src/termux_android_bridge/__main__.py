"""Minimal command line interface: ping, info and build."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .bridge import AndroidBridge, DEFAULT_APP_PROCESS, default_dex_path


def _repository_root():
    installed_root = Path(__file__).resolve().parents[2]
    if (installed_root / "build.sh").is_file():
        return installed_root
    current = Path.cwd()
    if (current / "build.sh").is_file():
        return current
    return None


def command_ping() -> int:
    with AndroidBridge() as android:
        print("pong" if android.ping() else "no response")
    return 0


def command_info() -> int:
    dex = default_dex_path()
    print("package: termux-android-bridge")
    print("python package: %s" % Path(__file__).resolve().parent)
    print("dex: %s" % dex)
    print("dex available: %s" % dex.is_file())
    print("app_process: %s" % DEFAULT_APP_PROCESS)
    print("app_process available: %s" % Path(DEFAULT_APP_PROCESS).exists())
    return 0


def command_build() -> int:
    root = _repository_root()
    if root is None:
        print("build.sh not found: run this command from a source checkout", file=sys.stderr)
        return 1
    script = root / "build.sh"
    return subprocess.call(["bash", str(script)], cwd=str(root))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="termux-android-bridge",
        description="Termux Android Bridge command line interface",
    )
    subcommands = parser.add_subparsers(dest="command")
    subcommands.add_parser("ping", help="start the DEX and check that it responds")
    subcommands.add_parser("info", help="show the packaged DEX and app_process paths")
    subcommands.add_parser("build", help="regenerate repl.dex from Repl.java (source checkout)")
    args = parser.parse_args(argv)
    if args.command == "ping":
        return command_ping()
    if args.command == "info":
        return command_info()
    if args.command == "build":
        return command_build()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
