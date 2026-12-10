# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0]

### Added

- Persistent Java DEX reflection server with JSON Lines protocol over stdin/stdout.
- Python client with request IDs, timeouts, process health checks, graceful
  shutdown and `JavaClass`/`JavaObject` proxies.
- CLI commands `ping`, `info` and `build`.
- Build scripts for Java 8 bytecode and D8 DEX generation.
- Unit tests with a fake backend and Android integration tests that skip
  automatically off-device.
- GitHub Actions CI (build, lint, tests, security) and a tag-triggered
  release workflow that generates the DEX, builds the wheel and publishes
  SHA-256 checksums.
- One-command Termux installer that verifies the released wheel checksum.
- Quick-start README and detailed contributor documentation under `docs/`.

### Notes

- The generated `repl.dex` is committed under
  `src/termux_android_bridge/runtime/` so source installs work without build
  tools. CI verifies that it matches `Repl.java` and releases ship it inside
  the wheel.
