---
name: voxcpm-soulx-song
description: >-
  End-to-end AI song production workflow on macOS using VoxCPM2 (voice timbre
  generation), SoulX-Singer (MIDI score-controlled singing synthesis),
  humanized singing expression (long-note loudness arch, chest tension curve,
  targeted falsetto, organic breaths), 100% native GarageBand EXS/CAF/Alchemy +
  Apple Loops studio arrangement (with FluidR3_GM fallback), and car-ready
  stereo mastering. Use when the user asks to create, rearrange, re-style
  (e.g., Mandopop or Country), sing, mix, or export a song with GarageBand stems.
---

# VoxCPM2 + SoulX-Singer + GarageBand AI Song Production

Use this runbook to compose, arrange, synthesize, humanize, mix, master, and verify full-length songs (Mandarin or English) with **all workspaces, caches, stems, and masters kept strictly in your dedicated workspace** (`$VOXCPM_SOULX_ROOT`, e.g., `/Volumes/SSD/VoxCPM-SoulX-Song` on an external SSD).

## Core Architecture & Verified Workspace Paths

- **Workspace Root (`$VOXCPM_SOULX_ROOT` / `$ROOT`)**: Auto-detected by scripts (`VOXCPM_SOULX_ROOT` > `ROOT` > repo parent > `/Volumes/SSD/VoxCPM-SoulX-Song`).
- **VoxCPM2 (Timbre Only — TTS, NO singing parameter)**:
  - Python venv: `$ROOT/venvs/voxcpm/bin/python`
  - Weights: `$ROOT/models/VoxCPM2`
- **SoulX-Singer (SVS Singing Synthesis + Preprocessing)**:
  - Python venv: `$ROOT/venvs/soulx/bin/python`
  - Repo: `$ROOT/repos/SoulX-Singer`
  - Pretrained weights: `$ROOT/models/soulx_pretrained/{SoulX-Singer,SoulX-Singer-Preprocess}` (symlinked into `repos/SoulX-Singer/pretrained_models`)
- **Human Vocal Expression Engine**: [vocal_humanizer.py](./scripts/vocal_humanizer.py) & [human-vocal-expression.md](./references/human-vocal-expression.md)
- **Mandarin Tone (`倒字`) Checker**: [check_mandarin_tones.py](./scripts/check_mandarin_tones.py)
- **Mandopop Phrasing & Breath Gate**: [check_phrasing_gate.py](./scripts/check_phrasing_gate.py) & [mandopop-phrasing-rules.md](./references/mandopop-phrasing-rules.md)
- **Companion Songwriting, Arrangement & Audit Skills Ecosystem** (sibling skills when installed via `scripts/install_companion_skills.sh`, bridge guide: [songwriting-and-audit-bridge.md](./references/songwriting-and-audit-bridge.md)):
  - **Lyrics From Scratch**: `lw-workflow` (perspective, verse vs chorus role, `LYR-SPEC`) -> `lw-mandarin` (十三辙 rhymes, syllable cadence, singability) -> `lw-tone-check` (`倒字` inspection).
  - **Arrangement & Structure**: `mc-workflow` (`ARR-SPEC` speed/instruments/vocals) -> `mc-arrangement-arch` (energy arc, entry/exit layering, subtractive drops, ending fade).
  - **Handoff & Post-Audit**: `mc-render-compile` (structured spec compilation) & `mc-ai-tell-audit` (14-point human listening quality checklist).
- **100% Native GarageBand Studio Renderer (EXS + CAF/Alchemy + Apple AU FX + Apple Loops, FluidR3_GM Optional Fallback)**:
  - Compiled Swift renderer: `$ROOT/bin/gb_render` (source: [gb_render.swift](./scripts/gb_render.swift)) — supports 3 modes:
    1. `gb_render <spec.json>`: Offline EXS synthesis with `events`, optional `ccEvents` (`CC64` sustain, `CC11` expression, `CC7`, `CC1`), `pitchBendEvents`, and inline Apple AU `fx`.
    2. `gb_render --fx <fx_spec.json>`: Apply Apple native `AUReverb2` + `AUMultibandCompressor` + `AUPeakLimiter` chain to any WAV (with configurable `tailSec`).
    3. `gb_render --probe <exs_path> [notes_csv]`: Fast JSON audibility probe across MIDI notes.
  - Native CAF / Alchemy Sample Renderer: [gb_caf_sampler.py](./scripts/gb_caf_sampler.py) — directly reads macOS GarageBand / Logic `.exs` zone maps and `.caf` / `.wav` studio banks (`afconvert` + `44.1 -> 48 kHz` polyphase resampling) to render **Steinway D-274 Grand Piano**, **SoCal Live Studio Drum Kit** (with Hi-Hat choke & round-robin), **Rhodes EPiano Mrk II**, and patched **Studio Acoustic Guitar**, achieving **0% FluidR3 dependency**.
  - EXS Compatibility & Full Local Inventory: [garageband-exs-inventory.md](./references/garageband-exs-inventory.md) (`35` audible direct `.exs` out of `66` probed + 4 CAF/Alchemy studio instruments via `gb_caf_sampler.py`; refresh anytime via [probe_exs_inventory.py](./scripts/probe_exs_inventory.py)).
  - Optional GM Fallback SoundFont: `$ROOT/models/soundfonts/FluidR3_GM.sf2`
  - Apple Loops: `/Library/Audio/Apple Loops/Apple/Apple Loops for GarageBand/`
- **Verified Benchmark Reference Profiles**:
  - `songs/yu_ting_zai_jiu_lukou` — 90 BPM F-Major 100% Native GarageBand Solo Mandopop (`《雨停在旧路口》`)
  - `songs/feng_chui_guo_caochang_v2` — 88 BPM Campus Folk Solo (`《风吹过操场》`)
  - `songs/xiaocheng_yu_nimen_mandopop` — 94 BPM F-Major Mandopop (`Fmaj7 | C/E | Dm7 | Am7`)
  - `songs/xiaocheng_yu_nimen` — 108 BPM F-Major Highway Country/Folk
  - `songs/one_stoplight_town_v3` — English Highway Country + Swift EXS renderer

## Mandatory Environment Variables

Export these in every shell command and `run_all.sh` so 100% of caches/tmp remain inside `$VOXCPM_SOULX_ROOT` and `nltk` never hits proxy/SSRF fetch errors:

```bash
export VOXCPM_SOULX_ROOT="${VOXCPM_SOULX_ROOT:-/Volumes/SSD/VoxCPM-SoulX-Song}"
export ROOT="$VOXCPM_SOULX_ROOT"
export SONG_DIR="$ROOT/songs/<song_slug>"
export HF_HOME="$ROOT/cache/hf"
export HUGGINGFACE_HUB_CACHE="$ROOT/cache/hf/hub"
export MODELSCOPE_CACHE="$ROOT/cache/modelscope"
export TORCH_HOME="$ROOT/cache/torch"
export NLTK_DATA="$ROOT/cache/nltk_data"
export TMPDIR="$ROOT/cache/tmp"
export PYTORCH_ENABLE_MPS_FALLBACK=1
```

---

## Pre-Flight Interactive Gate (Ask Before Producing Any Song)

**Do NOT assume male+female duet by default.** Before scaffolding a new song (Stage 0), if the user has not already explicitly specified both choices in their prompt, ask the user (via `ask_question` or concise numbered options) to confirm:

1. **Vocal Arrangement (`--vocal-mode`)**:
   - **纯独唱 Solo (`solo`, Recommended Default)**: Single lead voice from start to finish, intimate and clean, no harmony track.
   - **同声部轻和声 (`same-harmony`)**: Lead singer gently doubles a 3rd-up backing harmony only in chorus/bridge/outro highlights.
   - **男女双声部合唱 (`duet`)**: Lead voice paired with a contrasting harmony singer (e.g., male lead + female bright folk 3rd-up harmony).
2. **Singing Expression Profile (`--expression`)**:
   - **自然抒情真人感 (`natural`, Recommended Default)**: Long-note loudness arch (soft attack -> mid swell -> tail taper), verse-to-chorus chest tension lift, targeted airy falsetto on delicate high notes, subtle pre-phrase breaths.
   - **私密轻柔气声 (`intimate_breathy`)**: Lower chest tension, softer dynamics, more frequent airy falsetto touches (great for quiet folk/indie ballads).
   - **饱满胸腔爆发 (`chest_power`)**: Stronger chorus/bridge chest projection and thicker mid-harmonic density, sparing falsetto.
   - **保留原始合成干声 (`raw`)**: Skip post-synthesis expression sculpting.

---

## 6-Stage Production Workflow

### Stage 0: Scaffold Project Folder & Select Voices
Run [init_song_project.sh](./scripts/init_song_project.sh), backed by the archived Voice Bank (`$ROOT/voice_bank/`, index: `$ROOT/voice_bank/catalog.json`):
```bash
# List all archived Mandarin & English voices with F0 and style tags
bash "$ROOT/skills/voxcpm-soulx-song/scripts/init_song_project.sh" --list-voices

# Solo song example (default: no harmony track mounted)
bash "$ROOT/skills/voxcpm-soulx-song/scripts/init_song_project.sh" <song_slug> \
  --vocal-mode solo \
  --expression natural \
  --lead-voice <voice_id>

# Same-voice harmony or male+female duet example
bash "$ROOT/skills/voxcpm-soulx-song/scripts/init_song_project.sh" <song_slug> \
  --vocal-mode duet \
  --expression natural \
  --lead-voice <lead_voice_id> \
  --harmony-voice <harmony_voice_id>
```
Creates `$SONG_DIR/{scripts,outputs/stems,garageband_pack}`, writes `outputs/00_vocal_config.json`, and copies selected voice prompts to `outputs/01_lead_{aligned.wav,metadata.json}` (and `01_harmony_*` only when `--vocal-mode` is `same-harmony` or `duet`).

### Stage 1: Voice Timbre Generation & Frame-Aligned Annotation
1. **Generate Reference Timbres (if new voices needed)** with `$ROOT/venvs/voxcpm/bin/python`:
   - Load `VoxCPM.from_pretrained(model_dir, load_denoiser=False, optimize=False, device=device)`.
   - Resample to `24000 Hz` using **`scipy.signal.resample_poly`** (never `librosa.resample` inside `venvs/voxcpm`), trim silence (`top_db=35.0, pad_sec=0.15`), normalize peak to `0.85`.
   - **Single Verified Prompt Rule**: Default to **one clean, consistent voice prompt across the entire song** (`--prompt-wav` only) and let [vocal_humanizer.py](./scripts/vocal_humanizer.py) drive Chorus chest push & Verse tenderness. Avoid feeding dramatic/breathy second prompts (`min(note_pitch) < 40` or low `80–200 Hz` energy share) via `--climax-prompt-wav`, as theatrical prompts can trigger SoulX-Singer CFM gender collapse on high chorus notes (`MIDI 62–65`).
2. **Preprocess & Align Prompts** with `$ROOT/venvs/soulx/bin/python` inside `$ROOT/repos/SoulX-Singer`:
   ```bash
   PYTHONPATH="$ROOT/repos/SoulX-Singer" "$ROOT/venvs/soulx/bin/python" -m preprocess.pipeline \
     --audio_path "$SONG_DIR/outputs/01_<tag>_timbre.wav" \
     --save_dir "$SONG_DIR/outputs/prep_<tag>" \
     --language Mandarin \
     --device cpu \
     --vocal_sep False \
     --max_merge_duration 30000 \
     --midi_transcribe True
   ```
   Copy `prep_<tag>/long_cut_wavs/<idx>.wav` -> `outputs/01_<tag>_aligned.wav` and `[meta[0]]` -> `outputs/01_<tag>_metadata.json` so prompt mel frames stay strictly aligned with `prompt_meta`.
3. **Mandatory Auto-Archive into Workspace Voice Bank** ([register_voice.py](./scripts/register_voice.py)):
   Immediately after aligning any newly generated voice, register and archive it into `$ROOT/voice_bank/` so it is renamed, indexed in `catalog.json`, and available to all future songs:
   ```bash
   "$ROOT/venvs/soulx/bin/python" "$ROOT/skills/voxcpm-soulx-song/scripts/register_voice.py" \
     --aligned-wav "$SONG_DIR/outputs/01_<tag>_aligned.wav" \
     --metadata-json "$SONG_DIR/outputs/01_<tag>_metadata.json" \
     --raw-wav "$SONG_DIR/outputs/01_<tag>_raw.wav" \
     --language Mandarin \
     --gender male \
     --style-slug <style_slug> \
     --label-zh "<中文音色名称>" \
     --prompt-style "<VoxCPM prompt>" \
     --best-for "<适用场景>" \
     --seed <seed> \
     --source-song "songs/<song_slug>"
   ```

### Stage 2: Lyrics Polish, Composition Arch, MIDI Score & Tone Gate (`02_build_*_score.py`)
- **If starting from a theme or rough draft**: run `lw-workflow` + `lw-mandarin` (`outputs/00_lyr_spec.md`) and `mc-workflow` + `mc-arrangement-arch` (`outputs/00_arr_spec.md`) BEFORE coding Stage 2 (see [songwriting-and-audit-bridge.md](./references/songwriting-and-audit-bridge.md)).
- Write `scripts/02_build_<name>_score.py` reading `outputs/00_vocal_config.json` (compiling `LYR-SPEC` + `ARR-SPEC` per `mc-render-compile`) and emit:
  - `outputs/02_lead_target_metadata.json`, `outputs/02_smoke_metadata.json` (`v1_a` + `ch1_a`), `outputs/02_arrangement.json`, `outputs/02_lyrics_chords.txt`.
  - **Only when `vocal_mode != "solo"`**, also emit `outputs/02_harmony_target_metadata.json` (`diatonic_3rd_up` in key).
- Enforce in code:
  1. Per-segment vocal beat sum == `bars * 4.0` and chord beat sum == `bars * 4.0`.
  2. Every note/rest duration `>= 0.13s`.
  3. Mandarin polyphonic context overrides (`POLY_PHRASE_OVERRIDES`) applied after `g2p_transform(..., "Mandarin")`.
  4. Validate `seg["phoneme"].split()` (whitespace-split tokens, never iterating string characters!) against `soulxsinger/utils/phoneme/phone_set.json` (`bad=[]`).
  5. Optional expressive per-note arrays aligned with `duration` (`"falsetto"`, `"tension"`, `"loudness_db"` — see [human-vocal-expression.md](./references/human-vocal-expression.md)).
  6. **Mandarin Tone Gate (`lw-tone-check`)**: run [check_mandarin_tones.py](./scripts/check_mandarin_tones.py) on `02_lead_target_metadata.json` before Stage 4 synthesis to catch high-risk `倒字` syllables early.
  7. **Section-Aware Phrasing & Breath Gate**: run [check_phrasing_gate.py](./scripts/check_phrasing_gate.py) (`--target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" --strict`) before Stage 4 synthesis to block rushed/suffocating runs (`< 0.13s`, `> 86%` duty, missing breath rests) and verify Verse/Chorus density contrast (`密主疏副` or `疏主阔副`) without over-sustaining every 4-bar phrase ([mandopop-phrasing-rules.md](./references/mandopop-phrasing-rules.md)).

### Stage 3: Cross-Platform Band Rendering (`band_renderer.py` — `garageband` / `fluidsynth`)
Render 48 kHz stereo stems into `outputs/stems/`:
- **Unified Stage 3 Dispatcher ([band_renderer.py](./scripts/band_renderer.py))**: Supports `--backend auto|garageband|fluidsynth`.
  - On **macOS (`auto` -> `garageband`)**: uses 100% native GarageBand instruments (`gb_render` + `gb_caf_sampler.py`), falling back to `fluidsynth` only if an `.exs`/`.caf` asset is missing.
  - On **Linux / CUDA servers (`auto` -> `fluidsynth`)**: automatically degrades to `fluidsynth` + GM SoundFont (`FluidR3_GM.sf2`) so the entire song pipeline runs cross-platform without macOS hardware.
- **Native GarageBand EXS via `$ROOT/bin/gb_render`** (`35/66` verified audible — see [garageband-exs-inventory.md](./references/garageband-exs-inventory.md)): `Vintage Strat.exs`, `Vintage Strat KB.exs`, `Fingerstyle Electric Bass.exs`, `Upright Jazz Bass.exs`, `String Ensemble.exs`, `Flute Solo Legato/Staccato/+.exs`, `Clarinet Solo Legato/Staccato/+.exs`, `Alto Sax.exs` (supports `pitchBendEvents` & `CC11`/`CC64`), and all 19 Orchestral Brass `.exs`.
- **Native GarageBand CAF / Alchemy Studio Instruments via [gb_caf_sampler.py](./scripts/gb_caf_sampler.py)** (0% FluidR3 GM dependency):
  - `render_gb_steinway`: **Steinway D-274 Grand Piano** (`Steinway Piano_consolidated.caf`) with sustain-pedal group switching (`CC64`).
  - `render_gb_socal_kit`: **SoCal Live Studio Drum Kit** (`SoCal Kit.exs` + 6 `.caf` banks) with round-robin & open/closed Hi-Hat choke.
  - `render_gb_epiano_mk2`: **Rhodes EPiano Mrk II** (`Alchemy Samples/.../EPiano Mrk II/*.wav`) with YIN root-tuning & classic autopan tremolo.
  - `ensure_patched_acoustic_guitar_exs` / `render_gb_acoustic_fallback`: **Studio Acoustic Guitar** (`Acoustic Guitar_consolidated.caf`).
- **Apple Loops**: `Shaker 01.caf`, `Remix Shaker 01.caf`, `Tambourine 01.caf` via `afconvert -f WAVE -d LEF32@48000` + `librosa.effects.time_stretch` to `2 bars` (`8.0 * BEAT_SEC * 48000` samples).
- **Optional GM Fallback**: Remaining GM instruments (e.g. Banjo, Synth Pads) via `fluidsynth -ni -g 0.9 -R 0 -C 0 -r 48000` + `FluidR3_GM.sf2` only if a native GarageBand sample is unavailable.
- Export multi-track MIDI + `GARAGEBAND_GUIDE.md` into `garageband_pack/`.
- See [styles-and-arrangements.md](./references/styles-and-arrangements.md) for genre-specific recipes and Apple AU FX chain configs.

### Stage 4: Smoke Test Gate -> Cached Synthesis + Humanization (MPS)
1. **Smoke test first** on `02_smoke_metadata.json` (`cli.inference --device mps --control score --pitch_shift 0`, **NEVER pass `--auto_shift` or `--fp16`**).
   - Gate: `pyworld` F0 MAE `< 0.6 st` and legible Paraformer Chinese ASR output before running the full song.
2. **Cached Full Lead (& Optional Harmony) Synthesis** via [synthesize_vocals_cached.py](./scripts/synthesize_vocals_cached.py):
   - Default recommended path (`--control score` for crisp lyrics + post-synthesis `--humanize-profile <profile>` writing `03_lead_vocal_humanized.wav`):
     ```bash
     "$ROOT/venvs/soulx/bin/python" "$ROOT/skills/voxcpm-soulx-song/scripts/synthesize_vocals_cached.py" \
       --song-dir "$SONG_DIR" --role lead \
       --prompt-wav "$SONG_DIR/outputs/01_lead_aligned.wav" \
       --prompt-meta "$SONG_DIR/outputs/01_lead_metadata.json" \
       --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
       --out-wav "$SONG_DIR/outputs/03_lead_vocal_dry.wav" \
       --humanize-profile natural --falsetto-mode auto \
       --humanized-out-wav "$SONG_DIR/outputs/03_lead_vocal_humanized.wav"
     ```
   - Optional flags: `--climax-prompt-wav` / `--climax-prompt-meta` (dual-emotion prompt switching for `ch,br`), `--control melody --humanize-f0` (explicit pitch contour mode; see [human-vocal-expression.md](./references/human-vocal-expression.md) for consonant CER trade-offs).
   - **If `vocal_mode != "solo"`**, synthesize `03_harmony_vocal_dry.wav` as well; **if `solo`**, skip harmony completely!
   - Standalone A/B re-sculpting is always fast (~2s) via [vocal_humanizer.py](./scripts/vocal_humanizer.py) without re-running SoulX inference.

### Stage 5: Studio Mix, Apple AU Mastering, Ducking & Synced LRC (`04_mix_master*.py`)
- Reuse presets ([mandopop_94.json](./presets/mandopop_94.json), [country_108.json](./presets/country_108.json), [campus_folk_88.json](./presets/campus_folk_88.json)) and [dsp_utils.py](./scripts/dsp_utils.py) (`rms_compress_fast`, `de_ess`, `duck_band_by_vocal`, `apply_apple_au_fx`).
- Use `03_lead_vocal_humanized.wav` if present (else `03_lead_vocal_dry.wav`). Check `03_harmony_vocal_dry.wav`: **if absent (`solo` mode), omit the harmony bus and harmony GarageBand WAV cleanly**.
- Apply per-stem EQ/panning, split-band vocal De-essing (`6–8.8 kHz`), Apple native **`AUReverb2`** vocal reverb, and **`duck_band_by_vocal`** (`1–4 kHz` dynamic pocket ducking only while vocals sing).
- Normalize Band bus to **`-15.8 LUFS`**, Lead bus to **`-13.4` to `-13.6 LUFS`** (and optional Harmony bus to **`-19.0 LUFS`**, or `-20.0 LUFS` for `same-harmony`).
- Export `garageband_pack/Lead_Vocal_48k_Bar1Aligned.wav` (and `Harmony_Vocal_48k_Bar1Aligned.wav` only if harmony exists) padded by `intro_sec`.
- Glue Master via Apple **`AUMultibandCompressor` + `AUPeakLimiter`**, normalize to **`-13.0 LUFS`** with soft-clipped Peak strictly **`<= -1.00 dBFS`** (`ceil=0.891`), save 48 kHz `.wav`, 320 kbps `.mp3`, and synced **`.lrc`** lyrics via [export_lrc.py](./scripts/export_lrc.py).

### Stage 6: Objective QA Verification & Mandatory Audio Audit
Run [qa_verify_song.py](./scripts/qa_verify_song.py) (reports LUFS, Peak dBFS, 4× Oversampled True Peak `dBTP`, Stereo Phase Correlation, Section VocalLift, 7-band Spectrum, Vocal Expression Arch & Tension metrics, **Timbre & Gender Consistency** `eval_timbre_consistency`, `pyworld` F0 MAE, and `--asr-all` full-song Levenshtein CER; cleanly handles Solo mode):
```bash
"$ROOT/venvs/soulx/bin/python" \
  "$ROOT/skills/voxcpm-soulx-song/scripts/qa_verify_song.py" \
  --song-dir "$SONG_DIR" \
  --master-wav "outputs/<master>.wav" \
  --band-wav "outputs/<band>.wav" \
  --master-mp3 "outputs/<master>.mp3" \
  --asr-all
```
**Mandatory Listening & AI-Tell Audit Gate**: Before delivering any song, always slice and directly inspect (`read_file`) Verse, Chorus/Bridge, and Outro clips from the final master WAV, confirm zero `[WARN TIMBRE/GENDER DRIFT]` warnings, and complete the `mc-ai-tell-audit` checklist (breaths, chorus lift, ending fade, drum variety) routing any issue via [songwriting-and-audit-bridge.md](./references/songwriting-and-audit-bridge.md).
Consult [troubleshooting-and-qa.md](./references/troubleshooting-and-qa.md) for pass thresholds and known pitfalls.
