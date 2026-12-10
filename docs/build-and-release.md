# Build and release

## Local DEX build

`build.sh` performs these steps:

1. Locate `android.jar` (`ANDROID_JAR`, `$PREFIX/share/java/android.jar`, then
   Android SDK platforms).
2. Locate `javac` (`JAVAC`, then `PATH`) and `java` (`JAVA`).
3. Locate D8 (`D8`, `PATH`, `$PREFIX/share/java/d8.jar`, then SDK build-tools).
4. Compile `Repl.java` with `--release 8`.
5. Convert classes with D8 and copy `classes.dex` to
   `src/termux_android_bridge/runtime/repl.dex`.
6. Validate that the DEX exists, is non-empty and starts with the `dex` magic.

Every failure prints a clear message and exits nonzero. `./build-wheel.sh`
runs `build.sh` first and then `python -m build --wheel`, so the wheel always
carries a freshly generated DEX.

## Why the DEX is committed

`repl.dex` is tracked in `src/termux_android_bridge/runtime/` so a plain
`pip install git+https://github.com/brunodavi/termux-android-bridge.git` works
on Termux without Java, D8 or `android.jar`. When `Repl.java` changes,
contributors regenerate the DEX with `./build.sh` and commit both files.
CI rebuilds with a pinned D8 version and fails if the committed file is stale.

## CI checks

`.github/workflows/ci.yml` runs on pushes to `main` and pull requests:

- **build-dex**: installs platform 33 and build-tools 33.0.2, runs `build.sh`,
  and compares its output with the committed DEX using `cmp`.
- **lint**: `scripts/check_sources.py` (formatting, imports, syntax) and
  `compileall`.
- **tests**: `python -m unittest discover -s tests -v` on Linux (integration
  tests skip off-device).
- **security**: `scripts/security_check.py`, a standard-library AST scan for
  unsafe calls and modules. No lint or security packages are installed.
- **ci-pass**: single required status for branch protection.

Android integration tests must also be run manually on a device; the workflow
does not pretend to run them on a Linux runner.

## Tag-triggered release

```sh
git tag v0.1.0
git push origin v0.1.0
```

`.github/workflows/release.yml` also supports `workflow_dispatch` with an
existing tag. It:

1. Verifies that the tag is `vX.Y.Z`, matches `pyproject.toml`, and has a
   matching `## [X.Y.Z]` section in `CHANGELOG.md`.
2. Validates the committed DEX (non-empty and correct `dex` magic).
3. Builds the wheel and asserts that the archive contains
   `termux_android_bridge/runtime/repl.dex` with the same bytes as the
   committed file.
4. Writes `SHA256SUMS` for the wheel, the standalone DEX and the installer.
5. Extracts the current changelog section with `awk` for the release notes.
6. Creates or updates the GitHub release with the wheel, DEX, installer,
   checksum file and changelog excerpt.

The release job needs no Java or D8: it packages the DEX already reviewed and
committed in the repository.

Publishing uses `GITHUB_TOKEN` with `contents: write`. Re-running a release
upload overwrites assets with `--clobber`.

## Version updates

Keep these three values in sync before tagging:

- `version` in `pyproject.toml`
- `__version__` in `src/termux_android_bridge/__init__.py`
- the `## [X.Y.Z]` heading in `CHANGELOG.md`

The release workflow fails if the tag and the manifest disagree.
