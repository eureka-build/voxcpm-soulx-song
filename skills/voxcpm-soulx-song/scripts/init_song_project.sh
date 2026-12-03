#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

resolve_root() {
  if [ -n "${VOXCPM_SOULX_ROOT:-}" ]; then
    echo "$VOXCPM_SOULX_ROOT"
    return
  fi
  if [ -n "${ROOT:-}" ]; then
    echo "$ROOT"
    return
  fi
  local candidate
  candidate="$(cd "$SKILL_DIR/../.." && pwd)"
  if [ -d "$candidate/venvs" ] || [ -d "$candidate/voice_bank" ] || [ -d "$candidate/bin" ]; then
    echo "$candidate"
    return
  fi
  if [ -d "/Volumes/SSD/VoxCPM-SoulX-Song" ]; then
    echo "/Volumes/SSD/VoxCPM-SoulX-Song"
    return
  fi
  echo "$candidate"
}

ROOT="$(resolve_root)"
VOICE_BANK="$ROOT/voice_bank"
if [ -x "$ROOT/venvs/soulx/bin/python" ]; then
  PYTHON_BIN="$ROOT/venvs/soulx/bin/python"
else
  PYTHON_BIN="$(command -v python3 || true)"
fi

if [ -z "$PYTHON_BIN" ]; then
  echo "Error: neither $ROOT/venvs/soulx/bin/python nor python3 found in PATH." >&2
  exit 1
fi

if [ $# -lt 1 ] || [ "$1" = "--help" ] || [ "$1" = "-h" ]; then
  echo "Usage:"
  echo "  $0 --list-voices"
  echo "  $0 <song_slug> [--vocal-mode solo|same-harmony|duet] [--expression natural|intimate_breathy|chest_power|raw] [--lead-voice <voice_id>] [--harmony-voice <voice_id>] [--reuse-zh-voices]"
  exit 0
fi

if [ "$1" = "--list-voices" ]; then
  if [ ! -f "$VOICE_BANK/catalog.json" ]; then
    echo "Voice bank is empty ($VOICE_BANK/catalog.json not found). Register voices with scripts/register_voice.py."
    exit 0
  fi
  "$PYTHON_BIN" - "$VOICE_BANK/catalog.json" <<'PY'
import json, sys
from pathlib import Path
cat = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
voices = cat.get("voices", [])
if not voices:
    print("Voice bank is empty. Register voices with scripts/register_voice.py.")
    raise SystemExit(0)
for v in voices:
    print(f"{v['id']:36s} | {v['language']:8s} | {v['gender']:6s} | {v['f0_median_hz']:5.1f}Hz | {v['label_zh']} — {v['best_for']}")
PY
  exit 0
fi

SONG_SLUG="$1"
shift
SONG_DIR="$ROOT/songs/$SONG_SLUG"
SRC_ZH_DIR="$ROOT/songs/xiaocheng_yu_nimen"
REUSE_ZH=0
LEAD_VOICE=""
HARMONY_VOICE=""
VOCAL_MODE="solo"
VOCAL_MODE_EXPLICIT=0
EXPRESSION="natural"

require_arg() {
  if [ "$#" -lt 2 ]; then
    echo "Missing value for option: $1" >&2
    exit 1
  fi
}

while [ $# -gt 0 ]; do
  case "$1" in
    --reuse-zh-voices) REUSE_ZH=1; shift ;;
    --lead-voice) require_arg "$@"; LEAD_VOICE="$2"; shift 2 ;;
    --harmony-voice) require_arg "$@"; HARMONY_VOICE="$2"; shift 2 ;;
    --vocal-mode) require_arg "$@"; VOCAL_MODE="$2"; VOCAL_MODE_EXPLICIT=1; shift 2 ;;
    --expression) require_arg "$@"; EXPRESSION="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

case "$VOCAL_MODE" in
  solo|same-harmony|duet) ;;
  *) echo "Invalid --vocal-mode '$VOCAL_MODE' (expected: solo, same-harmony, duet)" >&2; exit 1 ;;
esac

case "$EXPRESSION" in
  natural|intimate_breathy|chest_power|raw) ;;
  *) echo "Invalid --expression '$EXPRESSION' (expected: natural, intimate_breathy, chest_power, raw)" >&2; exit 1 ;;
esac

if [ "$REUSE_ZH" -eq 1 ] && [ "$VOCAL_MODE_EXPLICIT" -eq 0 ]; then
  VOCAL_MODE="duet"
fi

if [ "$REUSE_ZH" -eq 1 ] && [ ! -f "$SRC_ZH_DIR/outputs/01_zh_male_aligned.wav" ]; then
  echo "Reference voices not found at $SRC_ZH_DIR/outputs/. Use --lead-voice / --harmony-voice from voice_bank (run $0 --list-voices) instead." >&2
  exit 1
fi

mkdir -p "$SONG_DIR"/{scripts,outputs/stems,garageband_pack} "$ROOT/cache/tmp"

if [ "$REUSE_ZH" -eq 1 ]; then
  for f in 01_zh_male_aligned.wav 01_zh_male_metadata.json 01_zh_female_aligned.wav 01_zh_female_metadata.json; do
    cp -f "$SRC_ZH_DIR/outputs/$f" "$SONG_DIR/outputs/"
  done
  echo "[init] Copied verified Mandarin male/female voice prompts -> $SONG_DIR/outputs/"
fi

copy_voice_from_bank() {
  local VID="$1"
  local PREFIX="$2"
  local VDIR="$VOICE_BANK/$VID"
  if [ ! -f "$VDIR/voice_aligned.wav" ] || [ ! -f "$VDIR/voice_metadata.json" ]; then
    echo "Voice not found in voice_bank: $VID (run $0 --list-voices)" >&2
    exit 1
  fi
  cp -f "$VDIR/voice_aligned.wav" "$SONG_DIR/outputs/${PREFIX}_aligned.wav"
  cp -f "$VDIR/voice_metadata.json" "$SONG_DIR/outputs/${PREFIX}_metadata.json"
  echo "[init] Mounted voice '$VID' -> ${PREFIX}_{aligned.wav,metadata.json}"
  if [ -d "$VDIR/breaths" ] && ls "$VDIR/breaths"/*.wav >/dev/null 2>&1; then
    mkdir -p "$SONG_DIR/outputs/${PREFIX}_breaths"
    cp -f "$VDIR/breaths"/*.wav "$SONG_DIR/outputs/${PREFIX}_breaths/"
    local B_CNT
    B_CNT=$(ls -1 "$SONG_DIR/outputs/${PREFIX}_breaths"/*.wav | wc -l | tr -d ' ')
    echo "[init] Mounted $B_CNT real breath samples -> ${PREFIX}_breaths/"
  fi
}

if [ -n "$LEAD_VOICE" ]; then
  copy_voice_from_bank "$LEAD_VOICE" "01_lead"
fi

EFFECTIVE_HARMONY="$HARMONY_VOICE"
if [ "$VOCAL_MODE" = "solo" ]; then
  if [ -n "$HARMONY_VOICE" ]; then
    echo "[init] Note: --vocal-mode=solo ignores --harmony-voice '$HARMONY_VOICE' (use --vocal-mode duet to enable harmony)." >&2
    EFFECTIVE_HARMONY=""
  fi
  rm -f "$SONG_DIR/outputs/01_harmony_aligned.wav" "$SONG_DIR/outputs/01_harmony_metadata.json"
elif [ "$VOCAL_MODE" = "same-harmony" ]; then
  if [ -z "$EFFECTIVE_HARMONY" ] && [ -n "$LEAD_VOICE" ]; then
    EFFECTIVE_HARMONY="$LEAD_VOICE"
  fi
  if [ -n "$EFFECTIVE_HARMONY" ]; then
    copy_voice_from_bank "$EFFECTIVE_HARMONY" "01_harmony"
  fi
else
  # duet mode
  if [ -n "$EFFECTIVE_HARMONY" ]; then
    copy_voice_from_bank "$EFFECTIVE_HARMONY" "01_harmony"
  fi
fi

"$PYTHON_BIN" - "$SONG_DIR/outputs/00_vocal_config.json" "$SONG_SLUG" "$VOCAL_MODE" "$EXPRESSION" "$LEAD_VOICE" "$EFFECTIVE_HARMONY" <<'PY'
import json, sys
from pathlib import Path
out_p, slug, vmode, expr, lead_v, harm_v = sys.argv[1:7]
cfg = {
    "song_slug": slug,
    "vocal_mode": vmode,
    "expression_profile": expr,
    "lead_voice_id": lead_v or None,
    "harmony_voice_id": harm_v or None,
}
Path(out_p).write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"[init] Wrote vocal config -> {out_p} (mode={vmode}, expression={expr})")
PY

cat <<EOF
[init] Project ready at: $SONG_DIR
Export these environment variables before running any stage:

export ROOT="$ROOT"
export SONG_DIR="$SONG_DIR"
export HF_HOME="$ROOT/cache/hf"
export HUGGINGFACE_HUB_CACHE="$ROOT/cache/hf/hub"
export MODELSCOPE_CACHE="$ROOT/cache/modelscope"
export TORCH_HOME="$ROOT/cache/torch"
export NLTK_DATA="$ROOT/cache/nltk_data"
export TMPDIR="$ROOT/cache/tmp"
export PYTORCH_ENABLE_MPS_FALLBACK=1
EOF
