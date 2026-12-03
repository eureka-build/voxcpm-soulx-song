# Human-Like Vocal Expression & Arrangement Guide

This reference documents how the `voxcpm-soulx-song` skill turns flat, machine-steady AI singing into expressive, human-sounding vocals **without sacrificing Mandarin/English diction** (`CER` & `F0 MAE`).

---

## 1. Vocal Arrangement Options (Always Confirm Upfront)

Do **not** force a male+female duet by default. Before Stage 0, always ask the user to choose one of:

1. **`solo` (Recommended Default — 纯独唱)**
   - Single lead vocal (`01_lead_*` -> `03_lead_vocal_dry.wav` -> `03_lead_vocal_humanized.wav`).
   - Do **not** generate `02_harmony_target_metadata.json` or `03_harmony_vocal_dry.wav`, and omit the harmony bus in the mix/master script (`04_mix_master*.py`).
2. **`same-harmony` (同声部轻和声)**
   - Lead voice also sings soft diatonic 3rd-up backing harmony in selected chorus/bridge/outro tails (`01_harmony_*` mirrors `01_lead_*`), mixed subtly (`~ -19.5` to `-21.0 LUFS`) behind lead (`-13.4 LUFS`).
3. **`duet` (男女双声部合唱)**
   - Lead voice paired with a contrasting archived or newly generated voice in `voice_bank/` (e.g., male lead + `zh_female_folk_bright_283Hz` diatonic 3rd-up harmony).

`init_song_project.sh` records this choice in `$SONG_DIR/outputs/00_vocal_config.json`.

---

## 2. Five Pillars of Human-Like Singing Expression

Human singers rarely hold a straight line in volume, vocal fold tension, register, pitch onset, or breathing. The skill combines **upstream synthesis choices** with **post-synthesis acoustic sculpting** ([vocal_humanizer.py](../scripts/vocal_humanizer.py)):

### A. Long-Note Loudness Arch (动态曲线: 起音稍弱 -> 中段推强 -> 尾音渐弱)
- **What happens**: On every sustained voiced note (`duration >= 0.48s`), `apply_loudness_contour()` shapes a smooth, click-free sample-domain envelope (preserving crisp consonants):
  - **Attack (`0–20%`)**: gentle cosine entry (`-2.8 dB` on `natural`, depth scaled by note duration).
  - **Mid-Swell (`20–62%`)**: expressive chest/breath push peaking at `+1.6 dB` around the middle of the sustain.
  - **Tail Fade (`62–100%`)**: natural breath tapering (`-4.0 dB`, plus `-1.0 dB` extra on phrase endings).
- **Observed A/B Result (`feng_chui_guo_caochang`, 145 notes >= 0.48s)**:
  - Raw dry SoulX output: `Attack -4.38 dB | Mid +1.34 dB | Tail -1.21 dB`
  - Humanized (`natural`): `Attack -4.90 dB | Mid +1.86 dB | Tail -2.10 dB` (`+6.76 dB` swell from attack to center, `-3.96 dB` taper into tail).

### B. Tension & Chest-Resonance Curve (张力与胸腔共鸣)
- **What happens**: `apply_tension_curve()` computes a continuous per-sample `tension(t) ∈ [0.0, 1.0]` baseline by section (`v1/v2 ≈ 0.28–0.34`, `pre ≈ 0.48`, `ch1/ch2/br/ch3 ≈ 0.78–0.88`, `out ≈ 0.24`), lifting subtly on higher chest notes and mid-note swells, and relaxing on falsetto notes.
- **How timbre thickens cleanly**: Instead of running the entire track through a destructive vocoder, `apply_tension_curve()` blends three zero-phase parallel filters cleanly:
  1. **Chest Fundamental Warmth (`145–320 Hz`)**: `-0.6 dB` (relaxed verse) to `+2.3 dB` (climax chorus/bridge).
  2. **Vocal-Fold Adduction / Core (`1100–3600 Hz`)**: `-1.8 dB` (tender intimacy) to `+2.6 dB` (firm, focused core).
  3. **Warm Asymmetric Chest Harmonics (`tanh + 2nd-order`)**: `0%` in gentle verses, ramping up (`tension > 0.35`) to solidify and thicken emotional chorus belts.
- **Observed A/B Result (`feng_chui_guo_caochang`)**:
  - Dry `Chorus vs Verse`: `RMS +0.10 dB | MidPres(1.1–3.6k/Low) +0.06 dB`
  - Humanized (`natural`): `RMS +3.22 dB | MidPres(1.1–3.6k/Low) +0.78 dB`

### C. Targeted Falsetto & Breathy Head-Voice (假声与轻混声)
- **Why selective resynthesis**: Applying `pyworld` vocoder resynthesis across a whole song dulls consonants and smears phrasing. Instead, `apply_falsetto_zones()` targets **only** delicate high notes:
  - `--falsetto-mode auto`: automatically picks top sustained notes (`>= max(median_midi + 2, tender_p90)`, `dur >= 0.42s`) inside tender sections (`pre`, `v1`, `v2`, `out`), keeping `ch`/`br` belts chest-driven.
  - `--falsetto-mode manual`: sculpts only notes explicitly marked `"falsetto": "1"` in the score metadata.
  - `--falsetto-mode off`: disables falsetto resynthesis.
- **DSP mechanism inside those padded note windows**:
  1. `pyworld.harvest -> cheaptrick -> d4c`
  2. Boost fundamental `H1` (`+2.8 dB`) while softening upper-chest edge (`1.6*F0 .. 4.2 kHz` by `-3.8 dB`).
  3. Increase high-band glottal aperiodicity (`2–9.5 kHz` `+0.24`, capped at `0.78`) for genuine airy float, attenuate `-1.4 dB`, and `32 ms` Hann-crossfade seamlessly back into the dry waveform.
- **Verified Safety (`feng_chui_guo_caochang`)**: With `8` auto-selected falsetto notes across `pre2` & `out`, overall **`F0 MAE = 0.16 st`** and **`Mandarin CER = 2.99% (14/468)`** (0% degradation vs raw dry!).

### D. Organic Pre-Phrase Breaths (换气声)
- `add_subtle_breaths()` detects major phrase onsets preceded by silence (`>= 0.34s`) and places a deterministic, formant-filtered (`850–4200 Hz` + `1800 Hz` resonance) inhalation swell `~18 ms` prior to onset at `-36 dB` relative to vocal RMS (`--no-breaths` or `--breath-db` adjusts/disables).

### E. Prompt Consistency & Dual-Prompt Caution (SoulX-Singer Gender Stability)
- **Recommended Safe Rule**: Drive the **entire song** from **one verified, stable reference prompt** (`--prompt-wav` only) that has steady chest speech (`min(note_pitch) >= 40` and strong `80–200 Hz` fundamental energy share), and achieve verse intimacy vs chorus chest power cleanly via `vocal_humanizer.py`'s Tension/Loudness curves.
- **Pitfall Observed (`feng_chui_guo_caochang_v2`)**: Feeding a theatrical second prompt (`min note_pitch 35 / 62 Hz`, gasp breaths, `80–200 Hz` share `57.8%`) via `--climax-prompt-wav` caused SoulX-Singer's CFM decoder to **collapse into a female singing voice** on high chorus notes (`MIDI 62–65`), while the stable primary prompt (`86.5%` fundamental share) stayed 100% pure male across all choruses and bridges. Only enable `--climax-prompt-wav` after smoke-testing + listening to Chorus segments (`read_file`) and verifying zero `[WARN TIMBRE/GENDER DRIFT]` alerts in `qa_verify_song.py`.

---

## 3. Expression Profiles & Score Metadata Overrides

### Built-In Profiles (`--profile` / `--expression`)
| Profile | Intended Genre / Feel | Verse -> Chorus Tension | Swell / Tail Arch | Falsetto Airiness |
| :--- | :--- | :--- | :--- | :--- |
| `natural` (Default) | Mandopop, Campus Folk, Acoustic Ballad | `0.28 -> 0.88` | `-2.8 / +1.6 / -4.0 dB` | Moderate (`max 8` auto notes) |
| `intimate_breathy` | Late-night acoustic, soft indie, sighing ballad | `0.18 -> 0.65` | `-3.2 / +1.3 / -4.8 dB` | Deeper breathiness (`max 12`) |
| `chest_power` | Anthemic rock/pop, highway country belt | `0.42 -> 0.96` | `-2.2 / +2.0 / -3.2 dB` | Sparing (`max 5`), chest forward |
| `raw` | Bypass expression sculpting completely | Unchanged | Unchanged | Off |

### Optional Per-Note Annotations in `02_lead_target_metadata.json`
In any segment dict, you can add optional whitespace-separated arrays aligned 1-to-1 with `duration` / `note_pitch`:
- `"falsetto"`: e.g. `"0 0 0 1 0 ..."` (`1` forces falsetto/head-voice on that specific lyric syllable)
- `"tension"`: e.g. `"0.30 0.35 0.92 ..."` (`0.0` soft/relaxed to `1.0` intense chest push)
- `"loudness_db"`: e.g. `"-2.0 0.0 +1.5 ..."` (explicit per-note dB offset)

---

## 4. When to Use `--control score` vs `--control melody`

`synthesize_vocals_cached.py` supports both modes, plus `--humanize-f0` (which generates a 50 Hz expressive `f0` contour with onset pitch scoops, 40 ms legato glides, 5.3 Hz delayed vibrato on notes `>= 0.65s`, and phrase-end pitch relaxation):

- **Empirical A/B Comparison (2 segments: `pre1_b` + `ch1_a`, same campus boy voice)**:
  - `--control score` (Default): **`F0 MAE = 0.20 st`**, **Paraformer ASR `CER = 0.00% (0/39)`**.
  - `--control melody --humanize-f0`: **`F0 MAE = 0.03 st`** (ultra-tight contour tracking), **Paraformer ASR `CER = 10.26% (4/39)`** (forcing continuous voiced F0 over initial voiceless Mandarin fricatives/plosives can soften consonant clarity on fast syllables).
- **Recommendation**: Use **`--control score` + post-synthesis `vocal_humanizer.py`** as the standard workflow for crisp lyrics + expressive human dynamics/tension/falsetto. Use `--control melody --humanize-f0` only when precise custom vibrato/portamento curves outweigh consonant crispness (e.g., slow vocalise or humming passages).
