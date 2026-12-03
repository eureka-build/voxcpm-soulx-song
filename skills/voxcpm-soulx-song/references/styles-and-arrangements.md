# Style Blueprints, Instruments & Vocal Rules

## 1. Mandopop (国语流行) Blueprint — 94 BPM, F Major

Reference implementation: `$ROOT/songs/xiaocheng_yu_nimen_mandopop` (`82 bars`, `Intro = 10.213s`, `Total = 211.362s`) and 100% Native GarageBand upgrade `$ROOT/songs/yu_ting_zai_jiu_lukou` (`72 bars`, `90 BPM`).

### Chord Progressions (Descending Slash Bass & Maj7/Sus4 Colors)
- **Intro (4 bars)** & **Chorus (`ch1_a`, `ch2_a`)** & **Outro (`out_a`)**: `Fmaj7 | C/E | Dm7 | Bbmaj7` (and `Fmaj7 | C/E | Dm7 | Am7` on `v1_a` / `v2_a`)
- **Verse b (`v1_b`, `v2_b`)**: `Bbmaj7 | F/A | Gm7 | C7sus4`
- **Verse c (`v1_c`, `v2_c`)**: `Bbmaj7 | F/A | Gm7 | Fmaj7`
- **Pre-Chorus**: `Gm7 | Bbmaj7 | F/A | C/E` → `Dm7 | Bbmaj7 | Gm7 | C7sus4`
- **Chorus (`b`, `c`)**: `Fmaj7 | C/E | Bbmaj7 | C7sus4` → `Dm7 | Bbmaj7 | Gm7 | Fmaj7`
- **Bridge**: `Dm7 | Bbmaj7 | Fmaj7 | C/E` → `Dm7 | Bbmaj7 | Gm7 | C7sus4`
- **Turnaround (2 bars)** / **Outro Tail**: `Bbmaj7 | C7sus4` (`Outro Tail` resolves on `Fmaj7 | Fmaj7`)
- **Melody rule**: Keep `v1_a` and `v2_a` in lyrical pentatonic intervals (`A3-C4-D4-G3`) so notes stay consonant against `C/E` and `Am7` without minor-2nd `Bb`/`B` tension.

### 9-Stem Mandopop Band Architecture & Mix Gains
| Stem | Engine / Source | Musical Role | Gain | Key EQ / FX |
| :--- | :--- | :--- | :--- | :--- |
| `stem_piano.wav` | FluidR3 GM 0 (Grand Piano) | Main harmonic driver + Intro/Turnaround hook (`C5-D5-F5-E5-C5-A4`) | `1.15` | HPF 90 Hz, -1.5 dB @ 320 Hz, +1.8 dB shelf @ 5.5 kHz, width 0.95 |
| `stem_epiano.wav` | FluidR3 GM 4 (Rhodes EP) | Warm sustained `maj7/9` pad + beat-3 chime | `0.85` | HPF 130 Hz, -2.0 dB @ 350 Hz, pan 0.40, width 0.95 |
| `stem_synth_pad.wav` | FluidR3 GM 89 Warm + GM 88 New Age | Lush stereo bloom from Pre-Chorus onward | `0.72` | HPF 160 Hz, -2.5 dB @ 2.2 kHz (vocal pocket), width 1.15 |
| `stem_acoustic_pop.wav` | FluidR3 GM 25 (Steel Guitar) | Delicate single-track fingerpick / light 16th strums | `0.65` | HPF 120 Hz, -2.5 dB @ 340 Hz, +2.8 dB @ 6.5 kHz, pan 0.32 |
| `stem_gb_strat.wav` | EXS `Vintage Strat.exs` | **Clean** high pop plucks & add9 swells (NO overdrive!) | `0.42` | BPF 160–6500 Hz, 9 ms Haas shimmer + -18 dB 1/8th slap, pan 0.68 |
| `stem_gb_bass.wav` | EXS `Fingerstyle Electric Bass.exs` | Melodic slash roots (`F→E→D→A→Bb→A→G→C`) + 16th pocket | `0.22` | HPF 42 Hz, LPF 1500 Hz, mono-tight width 0.10 |
| `stem_gb_strings.wav` | EXS `String Ensemble.exs` | `ch1_b`+`c`, `ch2`, `Bridge`, `Outro` + high violin line | `0.95` | HPF 200 Hz, -2.5 dB @ 2.4 kHz, width 1.10 |
| `stem_drums.wav` | FluidR3 Ch 9 (Pop Kit) | V1 bars 1–4 silent; cross-stick → Snare+Clap (`38+39`), open hat lifts, 16th tom fills | `1.75` | HPF 40 Hz, -2.5 dB @ 280 Hz, +4.0 dB shelf @ 6.5 kHz |
| `stem_gb_perc_loops.wav` | Apple Loops `Shaker 01.caf` + `Remix Shaker 01.caf` | Synced 2-bar pop shaker groove (NO tambourine) | `0.95` | HPF 1500 Hz, +3.0 dB shelf @ 7.5 kHz |

### Mandopop Vocal Reverb, De-esser, Ducking & Mastering Preset ([mandopop_94.json](../presets/mandopop_94.json))
- **Lead Male**: HPF 85 Hz, -2.5 dB @ 290 Hz, +2.5 dB @ 3.2 kHz, +2.4 dB highshelf @ 7.5 kHz, split-band `de_ess` (`6–8.8 kHz`), air exciter `0.11`, `rms_compress_fast` (`-19 dB, 3.0:1`), Apple **`AUReverb2`** (`dryWetMix=22%, decayTimeAt0Hz=1.7s`) + `-22 dB` tempo 1/8th ping delay, normalized to `-13.4 LUFS`.
- **Female Harmony**: HPF 160 Hz, `de_ess`, wide Haas stereo (`11 ms`), Apple **`AUReverb2`** (`dryWetMix=28%, decayTimeAt0Hz=2.0s`), normalized to `-19.0 LUFS`.
- **Dynamic Band Ducking**: `duck_band_by_vocal` gently carves up to `-2.0 dB` in `1–4 kHz` while vocals are active, releasing to `0 dB` during `Intro`, `Turnaround`, and `Outro Tail`.
- **Master Bus**: Apple **`AUMultibandCompressor` + `AUPeakLimiter`** glue via `gb_render --fx`, LUFS normalized to `-13.0 LUFS` (`~ -12.2 LUFS` final), soft-clipped `Peak <= -1.00 dBFS` (`TruePeak -0.84 dBTP`).

---

## 2. Country / Highway Folk Blueprint — 108 BPM, F Major

Reference implementation: `$ROOT/songs/xiaocheng_yu_nimen` (`82 bars`, `Intro = 8.889s`, `Total = 184.222s`).

- **Progressions**: Triadic driving chords (`F | C | Dm7 | Bb | Gm7 | C7`).
- **9-Stem Band**:
  - Double-tracked steel acoustic guitars (`pan 0.27` & `pan 0.73`, gain `1.15` each)
  - Lightly saturated (`np.tanh * 2.2`) `Vintage Strat.exs` (`gain 0.45`)
  - Root-fifth `Fingerstyle Electric Bass.exs` (`gain 0.22`)
  - Country Grand Piano (`gain 0.70`), `String Ensemble.exs` (`gain 0.85`)
  - Banjo (GM 105) + Southern Organ (GM 18) color track (`gain 0.75`)
  - Highway Country Drums (`gain 1.85`)
  - Apple Loops `Tambourine 01.caf` + `Shaker 01.caf` (`gain 1.35`).

---

## 3. 100% Native GarageBand Rendering (`gb_render` + `gb_caf_sampler.py`)

Full machine-generated table with exact paths, probed best notes, RMS, peaks, and error codes: [garageband-exs-inventory.md](./garageband-exs-inventory.md) (`exs_inventory.json`).

### A. Direct Offline `AVAudioUnitSampler` EXS (`gb_render` — `35/66` Audible)
- **Guitars**: `Vintage Strat.exs` (`rms=0.2269, gain~0.22`), `Vintage Strat KB.exs` (`rms=0.0297, gain~1.68`)
- **Bass**: `Fingerstyle Electric Bass.exs` (`rms=0.2995, gain~0.17`), `Upright Jazz Bass.exs` (`rms=0.3511, gain~0.14`)
- **Strings**: `String Ensemble.exs` (`rms=0.0200, gain~2.0`)
- **Woodwinds (all 7!)**: `Flute Solo Legato/Staccato/+.exs`, `Clarinet Solo Legato/Staccato/+.exs`, `Alto Sax.exs` (great for Mandopop/ballad solo fills with `pitchBendEvents` vibrato!) + `Flute/Clarinet iOS KB.exs`
- **Brass (all 19 + iOS KB)**: `French Horn(s)`, `Trumpets`, `Trombones`, `Tuba Solo`, `Full Brass` (`Legato`/`Staccato`/`+`/`Crescendo`)

### B. Native CAF & Alchemy Studio Sampler ([gb_caf_sampler.py](../scripts/gb_caf_sampler.py) — 0% FluidR3 Dependency)
The remaining `31/66` consolidated GarageBand patches fail under raw `AVAudioUnitSampler` (`-10868` / `-43` missing sample pointer), so [gb_caf_sampler.py](../scripts/gb_caf_sampler.py) parses their `.exs` zone maps and `.caf` / `.wav` studio banks directly via `afconvert` + `44.1 -> 48 kHz` polyphase resampling:
- **`render_gb_steinway`**: **Steinway D-274 Concert Grand** (`Steinway Piano_consolidated.caf`) with pedal-up (`groups 0..15`) / pedal-down (`groups 16..19`) switching via `CC64`.
- **`render_gb_socal_kit`**: **SoCal Live Studio Drum Kit** (`SoCal Kit.exs` + 6 `SoCal Kit *_consolidated.caf` banks) with velocity layers, round-robin alternation, and Hi-Hat open/closed choke.
- **`render_gb_epiano_mk2`**: **Rhodes EPiano Mrk II** (`Alchemy Samples/.../EPiano Mrk II/*.wav`) with YIN root-pitch calibration and classic stereo autopan tremolo.
- **`ensure_patched_acoustic_guitar_exs` / `render_gb_acoustic_fallback`**: **Studio Acoustic Guitar** (`Acoustic Guitar_consolidated.caf`).

> Keep `FluidR3_GM.sf2` only as an optional fallback when targeting GM-only synth pads or non-GarageBand instruments (e.g., Banjo).

### Apple Native AU Chain JSON (`gb_render --fx <fx_spec.json>`)
Chain `AUReverb2` → `AUMultibandCompressor` → `AUPeakLimiter` natively at 48 kHz stereo:
```json
{
  "inWav": "03_lead_vocal_dry_48k.wav",
  "outWav": "03_lead_vocal_au.wav",
  "tailSec": 1.5,
  "fx": {
    "reverb2": { "dryWetMix": 24.0, "decayTimeAt0Hz": 1.7, "decayTimeAtNyquist": 0.95 },
    "multiband": { "pregain": 1.5, "postgain": 0.0, "threshold2": -18.0, "threshold3": -18.0, "headroom2": 6.0, "headroom3": 6.0, "attackTime": 0.015, "releaseTime": 0.12 },
    "limiter": { "attackTime": 0.005, "decayTime": 0.05, "preGain": 0.0 }
  }
}
```

---

## 4. Optional Harmony Rules (Only When `vocal_mode` is `same-harmony` or `duet`)

> **Important**: Default songs use `solo` mode unless the user explicitly asks for harmony or a male+female duet during the Pre-Flight Gate. Skip harmony synthesis and the harmony bus in `solo` mode.

- **Lead Male Range**: `F3 (53)` to `F4 (65)` (keeps VoxCPM/SoulX-Singer chest voice warm and pitch-accurate).
- **Harmony Range**: `A3 (57)` to `A4 (69)` (diatonic 3rd above Lead). Mix `duet` at `-19.0 LUFS` and subtle `same-harmony` at `-19.5` to `-21.0 LUFS`.
- **F-Major Diatonic 3rd-Up Interval Mapping** (`_F_MAJ_THIRD` semitone offset by `midi % 12`):
  ```python
  _F_MAJ_THIRD = {5: 4, 7: 3, 9: 3, 10: 4, 0: 4, 2: 3, 4: 3, 11: 3}
  ```
- **Harmony Placement (when enabled)**: Enter softly on the second half of `Chorus 1` (`ch1_b`, `ch1_c`), run full across `Chorus 2` (`ch2_a`–`ch2_c`), lift the climax of `Bridge` (`br_b`), and join the final line of `Outro` (`out_b` tail).
