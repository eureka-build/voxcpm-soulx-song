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

install_skill_from_repo() {
  local repo_dir="$1"
  local plugin_subpath="$2"
  local skill_name="$3"
  local candidate=""

  for p in \
    "$repo_dir/$plugin_subpath/skills/$skill_name" \
    "$repo_dir/skills/$skill_name" \
    "$repo_dir/$skill_name"; do
    if [ -d "$p" ]; then
      candidate="$p"
      break
    fi
  done

  if [ -z "$candidate" ]; then
    echo "[companions] Warning: '$skill_name' not found in $repo_dir" >&2
    return 1
  fi

  rsync -a --exclude='.DS_Store' "$candidate/" "$SKILLS_DEST/$skill_name/"
  echo "[companions] Installed $skill_name -> $SKILLS_DEST/$skill_name"
}

for s in lw-workflow lw-mandarin lw-tone-check; do
  install_skill_from_repo "$REPOS_DIR/lyric-writing-skills" "plugins/lyric-writing" "$s"
done

for s in mc-workflow mc-arrangement-arch mc-render-compile mc-ai-tell-audit; do
  install_skill_from_repo "$REPOS_DIR/music-composition-skills" "plugins/music-composition" "$s"
done

echo "[companions] Companion skills installation complete."
