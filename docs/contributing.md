# Contributing

## Local setup

```sh
git clone https://github.com/brunodavi/termux-android-bridge.git
cd termux-android-bridge
python -m unittest discover -s tests -v
```

Unit tests use `tests.FakeBackend` and need no Android device. To regenerate the
DEX or build a wheel:

```sh
pkg install -y openjdk-21 d8   # inside Termux
./build.sh
./build-wheel.sh
```

On non-Termux Linux, provide `ANDROID_JAR` and `D8` explicitly. See
[build-and-release.md](build-and-release.md).

## Rules for changes

- Keep the project, code comments and documentation in English.
- Use only the Python standard library at runtime.
- Keep Android interaction generic: no device-specific convenience APIs, no
  import hooks, no stubs and no Java callbacks in this version.
- Add or update unit tests for Python behavior. Integration tests may rely on a
  device but must skip cleanly elsewhere.
- If `Repl.java` changes, regenerate `repl.dex` with `./build.sh` and commit
  both files. CI rebuilds with a pinned D8 version and fails if the committed
  DEX is stale.
- Update `README.md` for user-facing behavior and `docs/` for design decisions.
- Add a `CHANGELOG.md` entry for user-visible changes.

## CI expectations

A pull request must pass build, lint, tests and security jobs. There is no
automated LLM review; a maintainer reviews every change before merging.

## Commit pattern

Use small, focused commits with imperative messages, for example:

```text
Add timeout handling to the subprocess backend
Document checksum verification for release wheels
```

Tag releases only from `main` after CI is green.
