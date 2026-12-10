# Installation

## One command in Termux

```sh
pkg install python && pip install git+https://github.com/brunodavi/termux-android-bridge.git
```

The repository tracks `src/termux_android_bridge/runtime/repl.dex`, so pip gets a
working package directly from Git. Use Termux's native Python, not PRoot or a
Linux distribution.

## Checksum-verified install from a release

```sh
pkg install -y python curl && curl -fsSL https://raw.githubusercontent.com/brunodavi/termux-android-bridge/main/install-termux.sh | bash
```

The installer resolves the latest GitHub release, downloads its wheel, verifies
the SHA-256 entry in `SHA256SUMS`, and installs the wheel with native Termux
Python. Set `TERMUX_ANDROID_BRIDGE_REPO=owner/repo` to install from a fork.

Piping a script into a shell executes remote code. Read
[`install-termux.sh`](../install-termux.sh) first if that matters to you.

Manual verification:

```sh
pkg install -y python curl
cd "$HOME"
curl -fsSL -O https://github.com/brunodavi/termux-android-bridge/releases/latest/download/SHA256SUMS
curl -fsSL -O https://github.com/brunodavi/termux-android-bridge/releases/latest/download/termux_android_bridge-0.1.0-py3-none-any.whl
grep 'termux_android_bridge-0.1.0-py3-none-any.whl' SHA256SUMS
sha256sum termux_android_bridge-0.1.0-py3-none-any.whl
python -m pip install --upgrade --force-reinstall termux_android_bridge-0.1.0-py3-none-any.whl
python -m termux_android_bridge ping
```

Replace `0.1.0` with the version you want. The wheel file name must keep its
original value; `SHA256SUMS` is keyed by that name.

## From a local checkout

```sh
git clone https://github.com/brunodavi/termux-android-bridge.git
cd termux-android-bridge
python -m pip install .
```

No build tools are needed because the DEX is already present. If you change
`Repl.java`, regenerate it first:

```sh
pkg install -y openjdk-21 d8   # inside Termux
./build.sh
./build-wheel.sh
```

See [build-and-release.md](build-and-release.md) for tool discovery and
overrides.

## Verifying the installation

```sh
python -m termux_android_bridge info
python -m termux_android_bridge ping
```

`info` prints the packaged DEX path without starting Java. `ping` starts
`app_process` and checks that it answers.
