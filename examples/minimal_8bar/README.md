# Minimal 8-Bar Example (`examples/minimal_8bar`)

A pure-config, copyright-free 8-bar Mandopop sketch (`90 BPM`, `F Major`, `4 bars Intro + 4 bars Verse 1`, zero audio files committed) for testing the pipeline end-to-end without downloading multi-gigabyte model weights.

## Included Files

- `outputs/00_vocal_config.json`: Solo vocal arrangement + `natural` expression profile.
- `outputs/02_arrangement.json`: 8-bar chord progression (`Fmaj7 | C/E | Dm7 | Bbmaj7` × 2).
- `outputs/02_lead_target_metadata.json`: 4-phrase Mandarin vocal score aligned to SoulX-Singer `phone_set.json`.

## Quick Commands

### 1. Mandarin Tone (`倒字`) Check
```bash
python3 skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py \
  --target-meta examples/minimal_8bar/outputs/02_lead_target_metadata.json
```

### 2. Synced `.lrc` Export
```bash
python3 skills/voxcpm-soulx-song/scripts/export_lrc.py \
  --song-dir examples/minimal_8bar \
  --out-lrc /tmp/minimal_8bar.lrc \
  --title "Minimal 8-Bar Demo"
```

### 3. Cross-Platform Stage 3 Band Rendering (`garageband` on macOS / `fluidsynth` on Linux)
```bash
# Auto-detects GarageBand on macOS (or FluidSynth on Linux/CI)
python3 skills/voxcpm-soulx-song/scripts/band_renderer.py \
  --backend auto \
  --arrangement examples/minimal_8bar/outputs/02_arrangement.json \
  --out-dir /tmp/minimal_8bar_stems

# Force FluidSynth explicitly
python3 skills/voxcpm-soulx-song/scripts/band_renderer.py \
  --backend fluidsynth \
  --arrangement examples/minimal_8bar/outputs/02_arrangement.json \
  --out-dir /tmp/minimal_8bar_stems_fs
```

### 4. Vocal Humanizer Unit Test on Synthetic Audio
```bash
python3 -m unittest discover -s tests -v
```
