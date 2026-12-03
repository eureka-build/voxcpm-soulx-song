#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_ROOT="${VOXCPM_SOULX_ROOT:-${ROOT:-$REPO_ROOT}}"
SKILLS_DEST="${SKILLS_DIR:-$REPO_ROOT/skills}"
REPOS_DIR="$TARGET_ROOT/repos"

mkdir -p "$REPOS_DIR" "$SKILLS_DEST"

sync_repo() {
  local url="$1"
  local dest="$2"
  if [ -d "$dest/.git" ]; then
    echo "[companions] Updating $dest"
    git -C "$dest" pull --ff-only || true
  else
    echo "[companions] Cloning $url -> $dest"
    git clone --depth 1 "$url" "$dest"
  fi
}

sync_repo "https://github.com/jtydhr88/lyric-writing-skills.git" "$REPOS_DIR/lyric-writing-skills"
sync_repo "https://github.com/jtydhr88/music-composition-skills.git" "$REPOS_DIR/music-composition-skills"

for s in lw-workflow lw-mandarin lw-tone-check; do
  if [ -d "$REPOS_DIR/lyric-writing-skills/skills/$s" ]; then
    rsync -a --exclude='.DS_Store' "$REPOS_DIR/lyric-writing-skills/skills/$s/" "$SKILLS_DEST/$s/"
    echo "[companions] Installed $s -> $SKILLS_DEST/$s"
  elif [ -d "$REPOS_DIR/lyric-writing-skills/$s" ]; then
    rsync -a --exclude='.DS_Store' "$REPOS_DIR/lyric-writing-skills/$s/" "$SKILLS_DEST/$s/"
    echo "[companions] Installed $s -> $SKILLS_DEST/$s"
  fi
done

for s in mc-workflow mc-arrangement-arch mc-render-compile mc-ai-tell-audit; do
  if [ -d "$REPOS_DIR/music-composition-skills/skills/$s" ]; then
    rsync -a --exclude='.DS_Store' "$REPOS_DIR/music-composition-skills/skills/$s/" "$SKILLS_DEST/$s/"
    echo "[companions] Installed $s -> $SKILLS_DEST/$s"
  elif [ -d "$REPOS_DIR/music-composition-skills/$s" ]; then
    rsync -a --exclude='.DS_Store' "$REPOS_DIR/music-composition-skills/$s/" "$SKILLS_DEST/$s/"
    echo "[companions] Installed $s -> $SKILLS_DEST/$s"
  fi
done

echo "[companions] Companion skills installation complete."
