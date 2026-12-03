# Troubleshooting Checklist & Objective QA Standards

## 1. Hard-Won Technical Pitfalls & Fixes

1. **VoxCPM2 Has NO Singing Mode**:
   - `VoxCPM` is purely a TTS timbre generator (`no singing parameter`). Use it exclusively to synthesize 8–10s clean speaking/narration reference prompts in `venvs/voxcpm`, then pass those to SoulX-Singer.
2. **Never Pass `--auto_shift` or `--fp16` to SoulX-Singer `cli.inference`**:
   - `--auto_shift` transposes speaking reference pitch and pushes the sung melody into the wrong octave/key.
   - `--fp16` is CUDA-only and crashes/fails on macOS MPS/CPU.
   - Always invoke with: `--device mps --control score --pitch_shift 0` (fallback to `--device cpu`).
3. **Strict Frame-Aligned Prompt Copy After `preprocess.pipeline`**:
   - Always pair `prep_<tag>/long_cut_wavs/<idx>.wav` -> `outputs/01_<tag>_aligned.wav` with `[meta[0]]` -> `outputs/01_<tag>_metadata.json`.
   - Never feed the un-cut input wav with segmented metadata, or `pt_mel` frame count will misalign with `prompt_meta`.
4. **Do Not Use `librosa.resample` Inside `venvs/voxcpm`**:
   - `librosa.resample` stalled under Python 3.11 in `venvs/voxcpm`. Always resample to 24 kHz with `scipy.signal.resample_poly` + `math.gcd`. (`librosa` works cleanly in `venvs/soulx`.)
5. **Prevent `nltk` SSRF / Proxy Errors**:
   - `preprocess.tools.g2p` loads `cmudict` on import and fails if `NLTK_DATA` is unset because proxy fetches from GitHub are blocked.
   - Always export `NLTK_DATA="$ROOT/cache/nltk_data"` (alongside `HF_HOME`, `MODELSCOPE_CACHE`, `TORCH_HOME`, `TMPDIR`).
6. **Phoneme Validation & Mandarin Polyphonic Overrides**:
   - `metadata["phoneme"]` is a **space-separated string**; validate via `seg["phoneme"].split()` against `soulxsinger/utils/phoneme/phone_set.json`, NOT by iterating over characters of the string!
   - G2P converts character-by-character and misreads polyphonic characters; always apply `POLY_PHRASE_OVERRIDES` for words such as `觉得` (`zh_jue2 zh_de5`), `长大` (`zh_zhang3 zh_da4`), `老巷` (`zh_lao3 zh_xiang4`), `都留` (`zh_dou1 zh_liu2`), `不紧/不慢/不大/不下/不过`, `一圈/一个/一半/一直/一首`, `朋友`, `只属`, `奔向`, `没见`, `说着/冒着/藏着/爱着`.
7. **Calibrate Raw EXS Bass vs FluidR3 Stems**:
   - GarageBand `Fingerstyle Electric Bass.exs` and `Vintage Strat.exs` render ~4–8x hotter raw RMS (`0.14–0.22`) than FluidR3 GM drums (`0.022–0.028`). Always balance gains (e.g. `bass * 0.22`, `strat * 0.42–0.45`, `drums * 1.75–1.85`) and measure spectral bands after mastering.
8. **SoulX-Singer High-Note Gender Collapse, Dense 16th-Note Timbre Drift & Mandatory Audio Audit**:
   - **Never switch prompts blindly for Choruses**: If a secondary or theatrical male prompt contains low vocal-fry drops (`min(note_pitch) < 40`), heavy breath gasps, or weak `80–200 Hz` fundamental share (`< 65%`), SoulX-Singer can flip to a female singing voice when synthesizing `MIDI 62–65 (D4–F4)`.
   - **Never cram `> 26` Mandarin characters (`0.25-beat` consecutive 16th-note runs) into a 4-bar ballad segment**: Rapid consecutive `~0.167s` notes starve SoulX-Singer of male chest resonance and trigger thin/female-like timbre drift plus elevated F0 MAE (`0.43–0.68 st`). Keep ballad verse notes predominantly `0.50–1.00 beats` (`~18–24` chars per 4 bars).
   - Default to a **single verified stable prompt** (`--prompt-wav` only) for all segments and shape verse/chorus contrast via `vocal_humanizer.py`. Always verify `eval_timbre_consistency` (`0 drift warnings`) AND inspect both Verse and Chorus master audio clips via `read_file` before delivery.
9. **Compiling `gb_render.swift` & Refreshing EXS Inventory**:
   - Canonical binary location: `$ROOT/bin/gb_render` (compile with AudioToolbox included):
     ```bash
     swiftc -O "$ROOT/skills/voxcpm-soulx-song/scripts/gb_render.swift" \
       -framework Foundation -framework AVFoundation -framework AudioToolbox \
       -o "$ROOT/bin/gb_render"
     ```
   - After installing additional GarageBand Sound Library packs, re-run `"$ROOT/venvs/soulx/bin/python" "$ROOT/skills/voxcpm-soulx-song/scripts/probe_exs_inventory.py"` to refresh `references/garageband-exs-inventory.md` & `exs_inventory.json`.

---

## 2. Objective QA Pass Thresholds (`qa_verify_song.py`)

| Check | Target / Pass Criteria | Observed Reference (`xiaocheng_yu_nimen_mandopop`) |
| :--- | :--- | :--- |
| **Phoneme check** | `bad=[]` across all lead/harmony/smoke JSONs | `bad=[]` (18 lead, 7 harmony) |
| **Smoke Test Pitch (`pyworld` MAE)** | `< 0.60 st` before full song synthesis | `0.17 st` (`v1_a`), `0.18 st` (`ch1_a`) |
| **Full Vocal Pitch (`pyworld` MAE)** | Lead `< 0.40 st`, Harmony `< 0.50 st`, all finite | Lead `0.13 st` (377 notes), Harm `0.19 st` (138 notes) |
| **Paraformer Chinese ASR (`--asr-all`)** | Overall CER `< 8%`; zero segments `> 20%` | Overall CER **`1.86%`** (`7/377` edits; `14/18` segs `0.0%`) |
| **Master Integrated LUFS** | `-13.2` to `-12.0 LUFS` (car-ready), Band `-15.8 LUFS` | Master `-12.21 LUFS`, Band `-15.80 LUFS` |
| **Peak & 4x Oversampled True Peak** | Peak `<= -1.00 dBFS`, `TruePeak <= -0.50 dBTP` | Peak `-1.00 dBFS`, TruePeak **`-0.84 dBTP`** |
| **Stereo Phase Correlation** | Full / Low / High `>= +0.20` (no mono cancellation) | Full `+0.773`, Low `+0.908`, High `+0.838` |
| **Section Dynamics (`VocalLift`)** | Verse quiet (`+5 to +8 dB`), Chorus full (`+1.8 to +3.2 dB`), `Chorus 2` highest RMS | `V1 +7.16 dB`, `Ch2 RMS 0.1870 (+2.81 dB)` |
| **Car-Audio Spectral Energy %** | `Sub+Bass < 50%` (Sub `< 3%`), `Mid+Pres` `40–55%`, `Brill+Air > 3%` | Sub `1.53%`, Bass `29.87%`, Mid `28.96%`, Pres `14.81%`, Brill+Air `4.98%` |
| **Disk / Cache Isolation** | `~/.cache/huggingface` `< 1 MB`; all outputs on SSD | `630 MB` song dir, `4.0 KB` internal HF cache |

## 3. Best Practices for CC64/CC11, Cached Synthesis & Human Expression
- **MIDI Expression**: Put bar-synchronized `CC64` sustain (`127` at chord attack, `0` right before the next bar) on Piano / Rhodes / Strat chorus swells, and `CC11` swells (`72 → 108 → 118 → 86`) on Synth Pads and `String Ensemble.exs` via `ccEvents`.
- **Segment Caching**: When revising lyrics or melody on 1–2 phrases, use `scripts/synthesize_vocals_cached.py` so unchanged segments hit `outputs/vocal_cache/<role>/` in `0.01s` instead of re-synthesizing the entire song.
- **`--control score` vs `--control melody` Diction Trade-Off**: Our A/B test (`pre1_b` + `ch1_a`) showed `--control melody --humanize-f0` tightens F0 MAE (`0.03 st` vs `0.20 st`), **but** raised Mandarin ASR CER from `0.00% (0/39)` to `10.26% (4/39)` because continuous F0 blurs unvoiced initial Mandarin consonants (`x`/`s`). Default to `--control score` + post-synthesis `scripts/vocal_humanizer.py`, which achieves expressive long-note dynamics, chorus chest tension, and targeted falsetto while keeping full-song `F0 MAE = 0.16 st` and `CER = 2.99%` (`0%` degradation vs dry).
- **Never Vocode the Whole Vocal**: Keep `pyworld` resynthesis (`apply_falsetto_zones`) strictly confined to padded falsetto-note windows with `32 ms` Hann crossfades; keep loudness arches and tension/chest EQ/harmonics in pure sample-domain processing so consonants stay crisp.
