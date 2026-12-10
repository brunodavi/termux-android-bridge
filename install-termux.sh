#!/data/data/com.termux/files/usr/bin/bash
# One-command Termux installer for checksum-verified release wheels.
# Override TERMUX_ANDROID_BRIDGE_REPO to install from a fork.
set -euo pipefail

REPO="${TERMUX_ANDROID_BRIDGE_REPO:-brunodavi/termux-android-bridge}"
BASE="https://github.com/${REPO}"
API="https://api.github.com/repos/${REPO}/releases/latest"

for tool in python3 curl; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "install-termux.sh: '$tool' is missing. Run: pkg install python curl" >&2
        exit 1
    fi
done

TMP_BASE="${TMPDIR:-${PREFIX:-/data/data/com.termux/files/usr}/tmp}"
mkdir -p "$TMP_BASE"
WORK="$(mktemp -d "${TMP_BASE}/termux-bridge-install.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

echo "install-termux.sh: looking up the latest release of ${REPO}"
curl -fsSL "$API" -o "${WORK}/release.json"

python3 - "${WORK}/release.json" > "${WORK}/asset.txt" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    release = json.load(handle)
tag = release.get("tag_name", "")
wheels = [asset["name"] for asset in release.get("assets", [])
          if asset["name"].endswith(".whl")]
if not tag or not wheels:
    raise SystemExit("install-termux.sh: release has no tag or wheel asset")
print(tag)
print(wheels[0])
PY

TAG="$(sed -n '1p' "${WORK}/asset.txt")"
WHEEL="$(sed -n '2p' "${WORK}/asset.txt")"
if [ -z "$TAG" ] || [ -z "$WHEEL" ]; then
    echo "install-termux.sh: could not identify a release wheel" >&2
    exit 1
fi

DOWNLOAD="${BASE}/releases/download/${TAG}"
echo "install-termux.sh: downloading ${WHEEL} (${TAG})"
curl -fsSL "${DOWNLOAD}/${WHEEL}" -o "${WORK}/${WHEEL}"
curl -fsSL "${DOWNLOAD}/SHA256SUMS" -o "${WORK}/SHA256SUMS"

python3 - "${WORK}/SHA256SUMS" "${WORK}/${WHEEL}" <<'PY'
import hashlib
import sys

checksums, target = sys.argv[1], sys.argv[2]
name = target.rsplit("/", 1)[-1]
expected = {}
with open(checksums, encoding="utf-8") as handle:
    for line in handle:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, separator, filename = line.partition("  ")
        if not separator:
            digest, filename = line.split(None, 1)
        expected[filename.strip()] = digest.strip().lower()
if name not in expected:
    raise SystemExit("install-termux.sh: no checksum for " + name)
digest = hashlib.sha256()
with open(target, "rb") as handle:
    for chunk in iter(lambda: handle.read(65536), b""):
        digest.update(chunk)
if digest.hexdigest() != expected[name]:
    raise SystemExit("install-termux.sh: checksum mismatch for " + name)
print("install-termux.sh: SHA-256 verified")
PY

python3 -m pip install --upgrade --force-reinstall "${WORK}/${WHEEL}"
echo "install-termux.sh: installed. Try: python -m termux_android_bridge ping"
