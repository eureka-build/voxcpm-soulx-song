#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_ROOT="${VOXCPM_SOULX_ROOT:-${ROOT:-$REPO_ROOT}}"

SRC_SWIFT="$REPO_ROOT/skills/voxcpm-soulx-song/scripts/gb_render.swift"
OUT_BIN="${1:-$TARGET_ROOT/bin/gb_render}"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "Error: gb_render requires macOS (AVFoundation / AudioToolbox)." >&2
  exit 1
fi

if ! command -v swiftc >/dev/null 2>&1; then
  echo "Error: swiftc not found. Install Xcode Command Line Tools (xcode-select --install)." >&2
  exit 1
fi

mkdir -p "$(dirname "$OUT_BIN")"
echo "[build] Compiling $SRC_SWIFT -> $OUT_BIN"
swiftc -O "$SRC_SWIFT" \
  -framework Foundation -framework AVFoundation -framework AudioToolbox \
  -o "$OUT_BIN"
chmod +x "$OUT_BIN"
"$OUT_BIN" --help
echo "[build] Done: $OUT_BIN"
