#!/usr/bin/env bash
# Build static/css/renten.css from assets/css/renten.css with the standalone
# Tailwind CLI (ADR-003; no Node needed). The pinned binary is downloaded once
# into .cache/ and checked against the release's published SHA-256 sums.
#
#   scripts/build_css.sh            # one build, minified
#   scripts/build_css.sh --watch    # rebuild on template changes
set -euo pipefail

VERSION="v4.3.5"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CACHE="$ROOT/.cache/tailwindcss"

case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) ASSET="tailwindcss-linux-x64" ;;
  Linux-aarch64 | Linux-arm64) ASSET="tailwindcss-linux-arm64" ;;
  Darwin-x86_64) ASSET="tailwindcss-macos-x64" ;;
  Darwin-arm64) ASSET="tailwindcss-macos-arm64" ;;
  *) echo "No Tailwind binary for $(uname -s)-$(uname -m)" >&2; exit 1 ;;
esac

BIN="$CACHE/$VERSION/$ASSET"
if [[ ! -x "$BIN" ]]; then
  mkdir -p "$CACHE/$VERSION"
  BASE="https://github.com/tailwindlabs/tailwindcss/releases/download/$VERSION"
  curl -fsSL -o "$BIN.download" "$BASE/$ASSET"
  EXPECTED="$(curl -fsSL "$BASE/sha256sums.txt" | awk -v a="./$ASSET" '$2 == a {print $1}')"
  ACTUAL="$( (sha256sum "$BIN.download" 2>/dev/null || shasum -a 256 "$BIN.download") | awk '{print $1}')"
  if [[ -z "$EXPECTED" || "$EXPECTED" != "$ACTUAL" ]]; then
    rm -f "$BIN.download"
    echo "Checksum mismatch for $ASSET $VERSION" >&2
    exit 1
  fi
  chmod +x "$BIN.download"
  mv "$BIN.download" "$BIN"
fi

cd "$ROOT"
if [[ "${1:-}" == "--watch" ]]; then
  exec "$BIN" -i assets/css/renten.css -o static/css/renten.css --watch
fi
exec "$BIN" -i assets/css/renten.css -o static/css/renten.css --minify
