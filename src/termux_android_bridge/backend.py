"""Subprocess backend for the persistent Java DEX process."""

from __future__ import annotations

import atexit
import os
import select
import subprocess
import threading
import time
from collections import deque
from typing import Deque, Optional

from .exceptions import BridgeClosedError, BridgeProcessError, BridgeTimeoutError


class SubprocessBackend:
    """Run ``app_process`` with the packaged DEX on CLASSPATH.

    stderr is drained by a daemon thread so a verbose Java process can never
    block while the client is waiting for a response on stdout.
    """

    def __init__(self, command, classpath: str, timeout: float = 10.0,
                 stderr_lines: int = 50):
        self.command = list(command)
        self.classpath = str(classpath)
        self.timeout = float(timeout)
        self._process: Optional[subprocess.Popen] = None
        self._stderr: Deque[str] = deque(maxlen=stderr_lines)
        self._stderr_thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self._closed = False
        atexit.register(self.close)

    @property
    def pid(self):
        return self._process.pid if self._process is not None else None

    def is_alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self) -> None:
        with self._lock:
            if self._process is not None:
                return
            environment = os.environ.copy()
            environment["CLASSPATH"] = self.classpath
            try:
                self._process = subprocess.Popen(
                    self.command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    bufsize=1,
                    env=environment,
                )
            except OSError as exc:
                raise BridgeProcessError(
                    "Could not start %s: %s" % (" ".join(self.command), exc)
                ) from exc
            self._stderr_thread = threading.Thread(
                target=self._drain_stderr, name="termux-android-bridge-stderr", daemon=True
            )
            self._stderr_thread.start()
            if self._process.poll() is not None:
                raise BridgeProcessError("Java process exited immediately: " + self.stderr_tail())

    def request(self, line: str) -> str:
        """Write one request line and return one response line."""
        with self._lock:
            if self._closed or self._process is None:
                raise BridgeClosedError("Backend is closed")
            self._ensure_alive()
            deadline = time.monotonic() + self.timeout
            try:
                if not line.endswith("\n"):
                    line += "\n"
                self._process.stdin.write(line)
                self._process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise BridgeProcessError(
                    "Failed to write to Java process: %s; stderr: %s"
                    % (exc, self.stderr_tail())
                ) from exc

            remaining = max(0.0, deadline - time.monotonic())
            try:
                ready, _, _ = select.select([self._process.stdout], [], [], remaining)
            except (OSError, ValueError) as exc:
                raise BridgeProcessError("Could not wait for Java process: " + str(exc)) from exc
            if not ready:
                raise BridgeTimeoutError(
                    "No response within %.1f seconds; stderr: %s"
                    % (self.timeout, self.stderr_tail())
                )
            response = self._process.stdout.readline()
            if response == "":
                raise BridgeProcessError(
                    "Java process closed stdout; stderr: " + self.stderr_tail()
                )
            return response

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            process = self._process
            self._process = None
            if process is None:
                return
            try:
                if process.stdin is not None and not process.stdin.closed:
                    process.stdin.close()
            except OSError:
                # stdin was already closed by the process exiting.
                pass
            if process.poll() is None:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        # The pipe was already closed.
                        pass
            if self._stderr_thread is not None:
                self._stderr_thread.join(timeout=1)
                self._stderr_thread = None

    def stderr_tail(self) -> str:
        """Return recent stderr lines for diagnostics."""
        if not self._stderr:
            return "(no stderr output)"
        return " | ".join(line.strip() for line in self._stderr if line.strip()) or "(empty)"

    def _ensure_alive(self) -> None:
        if self._process is None or self._process.poll() is not None:
            raise BridgeProcessError(
                "Java process is not running; stderr: " + self.stderr_tail()
            )

    def _drain_stderr(self) -> None:
        process = self._process
        if process is None or process.stderr is None:
            return
        try:
            for line in process.stderr:
                self._stderr.append(line)
        except (OSError, ValueError):
            # The pipe closes during shutdown; nothing left to drain.
            pass
