# Deployment

For a library, deployment means publishing a verified artifact, not running a
server. There is no application process to keep alive and no private runtime
configuration in this repository.

## Standard publication path

1. Contributors merge reviewed changes into `main`; CI must be green.
2. A maintainer updates `CHANGELOG.md`, the package version and
   `__version__`, then tags `vX.Y.Z`.
3. The tag triggers `.github/workflows/release.yml`, which validates the
   committed DEX, builds the wheel, writes checksums and publishes the GitHub
   release.
4. Users install either directly from Git (the DEX is committed) or through
   `install-termux.sh`, which consumes the latest release and verifies SHA-256.

Re-running the release workflow over an existing tag replaces assets; the
published version number never changes silently because the workflow compares
the tag with the package manifest.

## Private configuration

If a mirror or self-hosted package feed is added later, its credentials belong
in a file that is not tracked by Git, for example `config/deploy.env`. Track a
`config/deploy.env.example` with names only, never values. This pattern is
already ignored by `.gitignore` so a local deployment setup cannot be committed
by accident.

No such configuration is required for the normal GitHub Releases flow.
