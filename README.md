# Termux Android Bridge

Call Android framework APIs from Python scripts running directly in Termux —
no root, no APK, no PRoot, no embedded Python runtime.

Python talks JSON Lines to a small persistent Java process launched with
`/system/bin/app_process`. Java objects stay inside that process; Python receives
integer references and uses lightweight proxies.

## Install in Termux (one command)

```sh
pkg install -y python curl && curl -fsSL https://raw.githubusercontent.com/USERNAME/termux-android-bridge/main/install-termux.sh | bash
```

Replace `USERNAME` with the repository owner. The installer downloads the wheel
from the latest GitHub release, verifies its SHA-256 checksum, and installs it
with Termux's native Python. The release wheel already contains the generated
DEX, so Java, D8 and `android.jar` are **not** needed to install or use it.

Review any downloaded script before running it. A manual, checksum-verified
install is documented in [docs/installation.md](docs/installation.md).

## Quick example

```python
from termux_android_bridge import AndroidBridge

with AndroidBridge() as android:
    Build = android.cls("android.os.Build")

    print("Manufacturer:", Build.MANUFACTURER)
    print("Model:", Build.MODEL)
    print("Android API:", android.cls("android.os.Build$VERSION").SDK_INT)
```

Objects and static members are reached by ordinary reflection:

```python
builder = android.cls("java.lang.StringBuilder").new("hello")
print(builder.length())       # method call
print(builder.to_string())    # Java String.valueOf
builder.release()
```

Errors from Java become Python exceptions (`JavaError` subclasses). Timeouts
raise `BridgeTimeoutError`.

## Requirements

- Android 13 (API 33), ARM64; Termux without root
- Native Termux Python (`pkg install python`), standard library only
- `/system/bin/app_process`

The system context initialization through `ActivityThread.systemMain()` is
experimental. The bridge inherits Termux's UID and permissions; it grants no
additional Android permissions.

## Testing and contributing

```sh
python -m unittest discover -s tests -v
```

Unit tests run on ordinary Linux with a fake backend. Android integration tests
skip automatically outside Termux.

Contributors build the DEX locally with `./build.sh` and build a release wheel
with `./build-wheel.sh`. The generated `repl.dex` is intentionally **not**
committed: CI regenerates it and releases publish it. Details are in
[docs/](docs/README.md), including the protocol, release workflow and review
rules.

## License

MIT. See `LICENSE`.
