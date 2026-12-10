# Installation

## One command in Termux

```sh
pkg install -y python curl && curl -fsSL https://raw.githubusercontent.com/USERNAME/termux-android-bridge/main/install-termux.sh | bash
```

The installer resolves the latest GitHub release, downloads its wheel, verifies
the SHA-256 entry in `SHA256SUMS`, and installs the wheel with native Termux
Python. Replace `USERNAME` with the repository owner or set
`TERMUX_ANDROID_BRIDGE_REPO=owner/repo`.

Piping a script into a shell executes remote code. Read
[`install-termux.sh`](../install-termux.sh) first if that matters to you.

## Manual, checksum-verified install

```sh
pkg install -y python curl
cd "$HOME"
curl -fsSL -O https://github.com/USERNAME/termux-android-bridge/releases/latest/download/SHA256SUMS
curl -fsSL -O https://github.com/USERNAME/termux-android-bridge/releases/latest/download/termux_android_bridge-0.1.0-py3-none-any.whl
grep 'termux_android_bridge-0.1.0-py3-none-any.whl' SHA256SUMS
sha256sum termux_android_bridge-0.1.0-py3-none-any.whl
python -m pip install --upgrade --force-reinstall termux_android_bridge-0.1.0-py3-none-any.whl
python -m termux_android_bridge ping
```

Replace `0.1.0` with the version you want. The wheel file name must keep its
original value; `SHA256SUMS` is keyed by that name.

## From source

A plain source install does **not** contain the generated DEX:

```sh
pkg install -y python openjdk-21 d8
git clone https://github.com/USERNAME/termux-android-bridge.git
cd termux-android-bridge
./build.sh
python -m pip install .
```

`build.sh` needs `android.jar` and D8. See
[build-and-release.md](build-and-release.md) for discovery rules and overrides.
For a published release these tools are unnecessary because CI generated the
DEX before packaging the wheel.

## Verifying the installation

```sh
python -m termux_android_bridge info
python -m termux_android_bridge ping
```

`info` prints the packaged DEX path without starting Java. `ping` starts
`app_process` and checks that it answers.
