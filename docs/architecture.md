# Architecture

## Problem

Termux runs a native Python interpreter, but Android framework classes live in
the Android runtime. The bridge lets ordinary Python scripts inspect and call
those classes without root, an APK, PRoot, or an embedded Python runtime.

## Components

- **Python client** (`src/termux_android_bridge/`): starts and stops the Java
  process, assigns request IDs, encodes/decodes JSON Lines, converts protocol
  errors into Python exceptions, and exposes `JavaClass`/`JavaObject` proxies.
- **Java runtime** (`Repl.java`): a persistent reflection server. It reads
  requests from stdin and writes responses to stdout. Java objects are kept in
  `Map<Integer, Object>` and exposed to Python as integer references.

The Java process is launched as:

```text
/system/bin/app_process -Xnoimage-dex2oat / Repl
```

with `CLASSPATH` pointing at the packaged `runtime/repl.dex`.

## Design decisions

1. **One persistent process.** Starting `app_process` per call would be slow
   and would lose object references. A long-lived process keeps the registry
   and the main looper alive.
2. **References, not serialization.** Arbitrary Java objects are never encoded
   into JSON. Only scalars, arrays/lists and reference descriptors cross the
   boundary.
3. **stdout is a protocol channel.** Diagnostics and stack traces go to stderr.
   A dedicated thread drains stderr so a verbose Java process cannot deadlock
   the client.
4. **Generic reflection only.** There are no sensor, Wi-Fi or Bluetooth helper
   APIs. Overload resolution is intentionally small; ambiguity is reported
   with candidate signatures instead of guessed.
5. **Experimental context.** `Looper.prepareMainLooper()` and
   `ActivityThread.systemMain()`/`getSystemContext()` are attempted through
   reflection. This is not a normal Android application context and may be
   restricted by the platform.
6. **Committed runtime binary.** `repl.dex` is tracked in Git so a plain
   `pip install git+...` works without Java or D8. CI rebuilds it with a pinned
   D8 version and fails if the committed file is stale. Releases package the
   committed DEX.

## Lifecycle

`AndroidBridge.__enter__` starts the backend; `close()` sends `shutdown`,
closes stdin, waits briefly for exit, then terminates the process if needed.
`atexit` provides cleanup on normal interpreter exit. `SIGKILL` cannot be
handled by any user-space process.
