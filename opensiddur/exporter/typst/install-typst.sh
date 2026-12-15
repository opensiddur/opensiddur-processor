#!/bin/bash
# The Typst PDF engine (`print.engine: typst`): the typst command-line tool, at the version
# the engine is written for, and pdftotext (poppler), which checks the seams between the
# windows a long book is set in.
#
#   sudo bash opensiddur/exporter/typst/install-typst.sh [install directory, default /usr/local/bin]
#
# The version is pinned in typst-version.txt beside this script. $TYPST_VERSION overrides it:
# a version (0.16.0), or `latest` for Typst's newest release (the "Next Typst release" workflow).
set -euo pipefail

VERSION="${TYPST_VERSION:-$(tr -d '[:space:]' < "$(dirname "$0")/typst-version.txt")}"
if [ "$VERSION" = latest ]; then
  # GitHub redirects .../releases/latest to .../releases/tag/v<version>.
  VERSION="$(curl -fsSI https://github.com/typst/typst/releases/latest \
    | tr -d '\r' | sed -n 's|^[Ll]ocation: .*/tag/v\{0,1\}\(.*\)$|\1|p')"
  [ -n "$VERSION" ] || { echo "could not find Typst's latest release" >&2; exit 1; }
fi
DEST="${1:-/usr/local/bin}"
case "$(uname -m)" in
  x86_64) ARCH=x86_64 ;;
  aarch64 | arm64) ARCH=aarch64 ;;
  *) echo "no Typst build for $(uname -m)" >&2; exit 1 ;;
esac
NAME="typst-${ARCH}-unknown-linux-musl"

if command -v apt-get >/dev/null && ! command -v pdftotext >/dev/null; then
  apt-get update -y
  apt-get install -y poppler-utils
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL -o "$TMP/typst.tar.xz" \
  "https://github.com/typst/typst/releases/download/v${VERSION}/${NAME}.tar.xz"
tar -xJf "$TMP/typst.tar.xz" -C "$TMP"
install -m 0755 "$TMP/$NAME/typst" "$DEST/typst"
"$DEST/typst" --version
