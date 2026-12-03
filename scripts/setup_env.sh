#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
TARGET_ROOT="${VOXCPM_SOULX_ROOT:-${ROOT:-$REPO_ROOT}}"

echo "[setup] Initializing VoxCPM2 + SoulX-Singer workspace at: $TARGET_ROOT"
mkdir -p "$TARGET_ROOT"/{bin,cache/{hf/hub,modelscope,torch,nltk_data,tmp,uv,gb_samples},models/{VoxCPM2,soulx_pretrained,soundfonts},repos,songs,voice_bank,venvs}

export HF_HOME="$TARGET_ROOT/cache/hf"
export HUGGINGFACE_HUB_CACHE="$TARGET_ROOT/cache/hf/hub"
export MODELSCOPE_CACHE="$TARGET_ROOT/cache/modelscope"
export TORCH_HOME="$TARGET_ROOT/cache/torch"
export NLTK_DATA="$TARGET_ROOT/cache/nltk_data"
export TMPDIR="$TARGET_ROOT/cache/tmp"
export UV_CACHE_DIR="$TARGET_ROOT/cache/uv"
export PYTORCH_ENABLE_MPS_FALLBACK=1

clone_if_missing() {
  local url="$1"
  local dest="$2"
  if [ -d "$dest/.git" ]; then
    echo "[setup] Repo already exists: $dest"
  else
    echo "[setup] Cloning $url -> $dest"
    git clone --depth 1 "$url" "$dest"
  fi
}

clone_if_missing "https://github.com/OpenBMB/VoxCPM.git" "$TARGET_ROOT/repos/VoxCPM"
clone_if_missing "https://github.com/Soul-AILab/SoulX-Singer.git" "$TARGET_ROOT/repos/SoulX-Singer"

if [ "$(uname -s)" = "Darwin" ] && command -v swiftc >/dev/null 2>&1; then
  bash "$SCRIPT_DIR/build_gb_render.sh" "$TARGET_ROOT/bin/gb_render"
else
  echo "[setup] Skipping swiftc build (requires macOS + Xcode Command Line Tools)."
fi

if command -v uv >/dev/null 2>&1; then
  if [ ! -d "$TARGET_ROOT/venvs/voxcpm" ]; then
    echo "[setup] Creating Python 3.11 venv for VoxCPM2 -> $TARGET_ROOT/venvs/voxcpm"
    uv venv --python 3.11 "$TARGET_ROOT/venvs/voxcpm"
    uv pip install --python "$TARGET_ROOT/venvs/voxcpm/bin/python" -e "$TARGET_ROOT/repos/VoxCPM" scipy soundfile
  fi
  if [ ! -d "$TARGET_ROOT/venvs/soulx" ]; then
    echo "[setup] Creating Python 3.10 venv for SoulX-Singer -> $TARGET_ROOT/venvs/soulx"
    uv venv --python 3.10 "$TARGET_ROOT/venvs/soulx"
    uv pip install --python "$TARGET_ROOT/venvs/soulx/bin/python" -r "$TARGET_ROOT/repos/SoulX-Singer/requirements.txt" pyloudnorm pyworld librosa soundfile scipy
  fi
else
  echo "[setup] 'uv' not found; install uv (https://docs.astral.sh/uv/) and re-run to auto-create isolated Python 3.11/3.10 venvs."
fi

cat <<EOF

[setup] Workspace scaffold ready: $TARGET_ROOT
Next steps:
  1. Download VoxCPM2 weights into: $TARGET_ROOT/models/VoxCPM2
  2. Download SoulX-Singer & SoulX-Singer-Preprocess weights into: $TARGET_ROOT/models/soulx_pretrained/
     and symlink them to $TARGET_ROOT/repos/SoulX-Singer/pretrained_models
  3. (Optional) Install companion songwriting/composition skills:
     bash "$SCRIPT_DIR/install_companion_skills.sh"
  4. Export environment variables before running any stage:
     export VOXCPM_SOULX_ROOT="$TARGET_ROOT"
     export ROOT="\$VOXCPM_SOULX_ROOT"
     export HF_HOME="\$ROOT/cache/hf"
     export MODELSCOPE_CACHE="\$ROOT/cache/modelscope"
     export TORCH_HOME="\$ROOT/cache/torch"
     export NLTK_DATA="\$ROOT/cache/nltk_data"
     export TMPDIR="\$ROOT/cache/tmp"
     export PYTORCH_ENABLE_MPS_FALLBACK=1
EOF
