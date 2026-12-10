# Installation

## One command in Termux

```sh
pkg install python && pip install git+https://github.com/brunodavi/termux-android-bridge.git
```

The repository tracks `src/termux_android_bridge/runtime/repl.dex`, so pip gets a
working package directly from Git. Use Termux's native Python, not PRoot or a
Linux distribution.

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
