# voxcpm-soulx-song

[![CI](https://github.com/eureka-build/voxcpm-soulx-song/actions/workflows/ci.yml/badge.svg)](https://github.com/eureka-build/voxcpm-soulx-song/actions/workflows/ci.yml)

English · [中文版](README_ZH.md)

**An experimental local AI song production skill & macOS studio pipeline** — combining **VoxCPM2** (timbre design), **SoulX-Singer** (MIDI score-controlled singing synthesis), **Gemini** (as the orchestrating AI Agent), and **100% native macOS GarageBand / Logic libraries** (`EXS` / `CAF` / `Alchemy` / Apple Loops + Apple AudioUnits).

> **What this is (and is not):**
> - **Experimental workflow**: Built as a hands-on engineering exploration of whether an AI Agent (Gemini) driving open-source local models (`VoxCPM2` + `SoulX-Singer`) and native macOS audio engines can take a song from a one-sentence theme all the way to Bar-1 aligned DAW stems and a car-ready stereo master.
> - **Trades time for controllability**: Unlike one-click cloud generators, a full iterative pass takes **30–60 minutes** per song (spec drafting, tone-melody checks, smoke test, segment synthesis, humanization, band rendering, and listening audits).
> - **Ships no copyrighted works or weights**: No third-party lyrics, melodies, audio files, or model checkpoints are bundled in this repository.

---

## Why this experiment exists

Cloud generators such as Suno and Udio turn a sentence into a finished-sounding track in seconds, but they operate as black boxes: you cannot inspect a score bar by bar, fix a single mispronounced Chinese character without re-rolling the entire song, adjust individual instrument stems, or export dry vocals aligned to Bar 1 of a DAW.

Meanwhile, specification-driven skill libraries like [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) and [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) solve the *arranger's and lyricist's decision problem* (`LYR-SPEC` & `ARR-SPEC`), leaving execution to external renderers.

**This project connects that decision layer to a 100% local macOS execution engine**:
1. **VoxCPM2** designs clean 8–10s speaking voice prompts (because VoxCPM is a TTS model with *no* `singing` mode).
2. **SoulX-Singer** sings from explicit MIDI pitch + duration + phoneme scores (`--control score --pitch_shift 0`).
3. **Gemini** acts as the session producer/engineer—drafting specs, translating them into Python score & arrangement scripts, running objective checks, and inspecting rendered audio clips.
4. **Native macOS GarageBand & Apple AudioUnits** render all accompaniment stems and vocal reverb / multiband glue / peak limiting locally.

---

## Honest Strengths & Limitations

Because this is an experimental attempt rather than a commercial black-box product, here is a candid assessment based on real end-to-end runs:

### Strengths
- **100% local, editable, bar- & syllable-accurate control**: Every word, phoneme, MIDI pitch, chord voicing, and instrument entry/exit lives in local JSON/Python files. SHA-256 segment caching (`synthesize_vocals_cached.py`) lets you tweak 1–2 lyric lines and re-synthesize only changed segments in seconds instead of re-rolling the whole track.
- **Real DAW-ready deliverables**: Outputs 48 kHz stereo master `.wav`, 320 kbps `.mp3`, synced `.lrc` lyrics, 9 individual GarageBand instrument stems (`gb_render.swift` + `gb_caf_sampler.py`), and a Bar-1 aligned vocal + multi-track MIDI `garageband_pack/`.
- **Measurable Mandarin singing QA**: Includes a pre-synthesis Mandarin `倒字` (tone-melody conflict) detector (`check_mandarin_tones.py`), `pyworld` F0 MAE auto-reroll (`0.13–0.16 st` achieved), Paraformer Chinese ASR intelligibility check (`1.86%–2.99%` CER), and spectral timbre/gender drift detection.
- **Reusable Voice Bank & sample-domain vocal humanization**: `register_voice.py` archives frame-aligned voices for cross-song reuse, while `vocal_humanizer.py` adds long-note loudness arches, chorus chest-tension curves, windowed `pyworld` falsetto, and subtle pre-phrase breaths without smudging consonants.

### Limitations & Known Weaknesses
- **Audible AI tells remain in subtle passages**: Micro-phrasing, expressive vocal runs, breathy transitions, and nuanced emotional inflections still lag behind skilled human singers and top commercial end-to-end cloud models. Human listening (`mc-ai-tell-audit`) and selective segment re-rendering remain essential.
- **Slow & Agent-heavy workflow**: A full song requires **~30–60 minutes** of multi-stage Gemini reasoning, code generation, GPU/MPS synthesis, and human listening feedback—much slower than one-shot prompt generators.
- **SoulX-Singer acoustic fragility**: Overly dense consecutive 16th-note Mandarin phrases (`> 26` characters per 4-bar ballad segment) or switching to theatrical/breathy climax prompts (`min note_pitch < 40` or weak `80–200 Hz` energy) can trigger thin timbre or gender collapse on high notes (`MIDI 62–65`), requiring strict prompt and rhythm guardrails.
- **macOS-first GarageBand quality, Linux FluidSynth fallback**: `gb_render.swift` and `gb_caf_sampler.py` deliver studio-grade instruments exclusively on macOS with GarageBand/Logic libraries installed. Non-macOS / CUDA Linux hosts automatically fall back via [`band_renderer.py`](skills/voxcpm-soulx-song/scripts/band_renderer.py) (`--backend fluidsynth`) and pure-DSP FX in `dsp_utils.py`, trading GarageBand realism for cross-platform compatibility.
- **Per-song script authoring**: Currently Gemini authors or adapts per-song score and arrangement Python scripts from `ARR-SPEC`; there is no standalone GUI or universal zero-code arranger yet.

---

## Open-Source Skills, Models & Attributions

This repository stands on top of several open-source projects and explicitly credits their authors and licenses:

### 1. Companion Open-Source Agent Skills (7 Skills Integrated via Bridge)

> **Non-Redistribution Notice**: This repository **does NOT vendor, copy, or redistribute** the upstream skill files below. It ships only the integration bridge ([songwriting-and-audit-bridge.md](skills/voxcpm-soulx-song/references/songwriting-and-audit-bridge.md)) and an installer script ([scripts/install_companion_skills.sh](scripts/install_companion_skills.sh)) that fetches them directly from their upstream GitHub repositories under their respective `LICENSE` and `NOTICE` terms.

| Skill | Upstream Repository | Author / License | Role in Pipeline |
| :--- | :--- | :--- | :--- |
| `lw-workflow` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | Lyric entry point & router (`LYR-SPEC`: speaker, addressee, verse vs chorus) |
| `lw-mandarin` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | Mandarin 十三辙 rhyme families, cadence, pauses & open/closed vowels |
| `lw-tone-check` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | Incoming-interval `倒字` theory (implemented in code by our [check_mandarin_tones.py](skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py)) |
| `mc-workflow` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | Master composition/arrangement router (`ARR-SPEC`: key, BPM, roster, section roles) |
| `mc-arrangement-arch` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | Macro energy curve, instrument entry/exit matrix, subtractive drops & endings |
| `mc-render-compile` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | Spec-to-engine compiler contract translating `LYR-SPEC` + `ARR-SPEC` into Stage 2/3 code |
| `mc-ai-tell-audit` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | 14-point post-generation human listening checklist & symptom-to-module remediation |

### 2. Core Models, Architectural Inspiration & AI Agent

| Component | Source / Attribution | Role |
| :--- | :--- | :--- |
| **VoxCPM2** | [`OpenBMB/VoxCPM`](https://github.com/OpenBMB/VoxCPM) | Voice Design / TTS speaker prompt generation (8–10s clean timbre reference) |
| **SoulX-Singer** | [`Soul-AILab/SoulX-Singer`](https://github.com/Soul-AILab/SoulX-Singer) | Zero-shot MIDI-controlled Singing Voice Synthesis & frame-aligned preprocessing |
| **Dual-Model Insight** | Community `voxcpm-audio-mcp` | Separating TTS timbre design (VoxCPM) from MIDI SVS singing (SoulX-Singer) |
| **Gemini** | Google Gemini (AI Coding & Audio Agent) | Orchestrating the workflow, drafting `LYR-SPEC`/`ARR-SPEC`, writing song scripts, and auditing clips |

---

## Pipeline Architecture

```mermaid
flowchart LR
  Gate["Pre-Flight Gate<br/>(solo / same-harmony / duet<br/>+ Expression Profile)"] --> S0["Stage 0: Scaffold & Voice Bank<br/>(init_song_project.sh)"]
  S0 --> S1["Stage 1: VoxCPM2 Timbre Design<br/>+ SoulX Frame Alignment<br/>+ register_voice.py"]
  S1 --> S2["Stage 2: Score & Lyrics<br/>(LYR-SPEC + ARR-SPEC<br/>+ check_mandarin_tones.py)"]
  S2 --> S3["Stage 3: 100% GarageBand Band<br/>(gb_render.swift + gb_caf_sampler.py<br/>+ Apple Loops)"]
  S2 --> S4["Stage 4: Cached SoulX SVS<br/>(synthesize_vocals_cached.py<br/>+ vocal_humanizer.py)"]
  S3 --> S5["Stage 5: Studio Mix & Apple AU Master<br/>(dsp_utils.py + export_lrc.py)"]
  S4 --> S5
  S5 --> S6["Stage 6: Objective QA & Audio Audit<br/>(qa_verify_song.py + mc-ai-tell-audit)"]
```

---

## Natural-Language Usage Examples (with Gemini / Agent)

Once installed as an Agent Skill, trigger the workflow with natural prompts:

```text
# 1. Full original song from a theme (lyrics + arrangement + singing + GarageBand stems)
"Use voxcpm-soulx-song to write and produce a slightly melancholic Mandarin pop song
 about rain stopping at an old intersection, campus youth male solo vocal,
 100% GarageBand accompaniment."
→ Pre-Flight Gate (solo + natural) → lw-workflow + lw-mandarin → mc-workflow + mc-arrangement-arch
→ Stage 2 score + check_mandarin_tones.py → Stage 3 GarageBand band → Stage 4 SoulX + vocal_humanizer
→ Stage 5 Apple AU mix/master → Stage 6 qa_verify_song.py + mc-ai-tell-audit

# 2. Re-arrange or re-style existing lyrics
"Re-arrange these lyrics into a 94 BPM F-Major Mandopop ballad with GarageBand Steinway
 piano, SoCal live drums, Vintage Strat, and Bar-1 aligned vocal stems."

# 3. Post-generation AI-tell audit & selective repair
"These chorus lines sound robotic and rushed in the master MP3. Audit them with
 mc-ai-tell-audit, adjust note durations/humanization, and re-render only the changed segments."
```

---

## Install & Quick Start (macOS Apple Silicon)

### 1. Clone & Configure Workspace Root
```bash
git clone https://github.com/eureka-build/voxcpm-soulx-song.git
cd voxcpm-soulx-song

export VOXCPM_SOULX_ROOT="/Volumes/SSD/VoxCPM-SoulX-Song"  # or any local/SSD path
bash scripts/setup_env.sh
```
`setup_env.sh` scaffolds `cache/`, `models/`, `songs/`, `voice_bank/`, clones `OpenBMB/VoxCPM` and `Soul-AILab/SoulX-Singer`, builds `bin/gb_render`, and sets up isolated Python 3.11 / 3.10 venvs if `uv` is installed.

### 2. Install Companion Skills (Recommended)
Fetches the 7 MIT-licensed skills from `jtydhr88/lyric-writing-skills` and `jtydhr88/music-composition-skills` alongside `skills/voxcpm-soulx-song/`:
```bash
bash scripts/install_companion_skills.sh
```

### 3. Register as an Agent Skill
Copy or symlink `skills/*` into your agent's skill directory (e.g., `~/.agents/skills/` or `~/.claude/skills/`).

### 4. Verify Build, Minimal 8-Bar Demo & Unit Tests
```bash
make verify      # bash -n + py_compile + CLI help check
make test        # cross-platform unit & synthetic-audio smoke tests (tests/test_pipeline_smoke.py)
make probe-exs   # (macOS) builds gb_render & probes /Library/Application Support/{Logic,GarageBand}/*.exs

# Render the 8-bar demo arrangement locally (auto-selects GarageBand on macOS, FluidSynth on Linux)
python3 skills/voxcpm-soulx-song/scripts/band_renderer.py \
  --backend auto \
  --arrangement examples/minimal_8bar/outputs/02_arrangement.json \
  --out-dir /tmp/minimal_8bar_stems
```
See [`examples/minimal_8bar/`](examples/minimal_8bar/README.md) for a zero-audio, copyright-free 8-bar test project.

### 5. Standalone CLI Examples
```bash
# Check Mandarin lyrics vs melody for dao-zi conflicts before synthesis
python3 skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --high-only

# Re-sculpt expression on an existing 24 kHz dry vocal (~2s)
python3 skills/voxcpm-soulx-song/scripts/vocal_humanizer.py \
  --in-wav "$SONG_DIR/outputs/03_lead_vocal_dry.wav" \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --out-wav "$SONG_DIR/outputs/03_lead_vocal_humanized.wav" \
  --profile natural --falsetto-mode auto
```

---

## Repository Structure

```text
voxcpm-soulx-song/
├── LICENSE                                  # MIT License (original code & docs in this repo)
├── Makefile                                 # build / verify / test / probe-exs / clean targets
├── README.md                                # English documentation
├── README_ZH.md                             # 中文说明文档
├── .github/workflows/ci.yml                 # Linux CI (syntax, tone check, unit tests & FluidSynth render)
├── examples/minimal_8bar/                   # Pure-config 8-bar Mandopop test fixture (zero audio)
├── tests/test_pipeline_smoke.py             # Cross-platform unit & synthetic-audio smoke tests
├── scripts/
│   ├── build_gb_render.sh                   # Compile Swift EXS & Apple AU offline renderer
│   ├── setup_env.sh                         # Bootstrap workspace, repos, and Python 3.11/3.10 venvs
│   └── install_companion_skills.sh          # Fetch upstream lw-* & mc-* skills (jtydhr88, MIT)
└── skills/
    └── voxcpm-soulx-song/
        ├── SKILL.md                         # Master Agent Skill runbook (Stages 0–6)
        ├── presets/
        │   ├── campus_folk_88.json
        │   ├── country_108.json
        │   └── mandopop_94.json
        ├── references/
        │   ├── exs_inventory.json
        │   ├── garageband-exs-inventory.md
        │   ├── human-vocal-expression.md
        │   ├── songwriting-and-audit-bridge.md
        │   ├── styles-and-arrangements.md
        │   └── troubleshooting-and-qa.md
        └── scripts/
            ├── band_renderer.py             # Cross-platform Stage 3 backend dispatcher (garageband | fluidsynth)
            ├── check_mandarin_tones.py      # Mandarin dao-zi tone-vs-melody conflict detector
            ├── dsp_utils.py                 # 48 kHz EQ, split-band de-esser, vocal ducking, Apple AU FX
            ├── export_lrc.py                # Synced .lrc lyrics exporter
            ├── gb_caf_sampler.py            # Direct GarageBand .caf / Alchemy sampler (Steinway, SoCal, Rhodes, Acoustic)
            ├── gb_render.swift              # Swift AVAudioEngine offline EXS + Apple AU renderer & probe
            ├── init_song_project.sh         # Portable project scaffold & voice bank mounter
            ├── probe_exs_inventory.py       # Batch .exs audibility prober
            ├── qa_verify_song.py            # LUFS, TruePeak, phase, F0 MAE, timbre drift & Paraformer ASR QA
            ├── register_voice.py            # Validate & archive voices into voice_bank/
            ├── synthesize_vocals_cached.py  # SHA-256 cached segment synthesis + F0 MAE reroll
            └── vocal_humanizer.py           # 5-pillar human singing expression engine
```

---

## Verified Objective QA Benchmarks

Measurements recorded on local test runs (audio outputs are not committed to this repository):

| Test Run | Mode / Band | Master LUFS / Peak | Stereo Phase (Full / Low) | Lead F0 MAE | Paraformer CER | Timbre Drift Warnings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **《小城与你们》(Mandopop, 94 BPM)** | Duet (EXS + FluidR3) | `-12.21 LUFS` / `-1.00 dBFS` (`-0.84 dBTP`) | `+0.773` / `+0.908` | `0.13 st` (`377` notes) | `1.86%` (`7/377`) | — |
| **《风吹过操场》(Campus Folk, 88 BPM)** | Solo (`natural` expression) | — | — | `0.16 st` | `2.99%` (`14/468`) | `0` |
| **《雨停在旧路口》(Rainy Pop, 90 BPM)** | Solo (100% Native GarageBand) | `-12.90 LUFS` / `-1.16 dBFS` (`-0.33 dBTP`) | `+0.816` / `+0.901` | `0.16 st` (`371` notes) | — | `0` (`18/18` segs) |

---

## License

All original scripts, Swift source, presets, and documentation in this repository are released under the [MIT License](./LICENSE).
Model weights (`VoxCPM2`, `SoulX-Singer`), macOS GarageBand sample libraries, and upstream companion skills retain their respective licenses and copyrights.
