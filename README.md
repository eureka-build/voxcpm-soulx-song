# VoxCPM-SoulX-Song

> **End-to-end macOS AI Song Production Skill & Studio Pipeline** — Combining **VoxCPM2** (Voice Timbre Design), **SoulX-Singer** (MIDI Score-Controlled Singing Synthesis), **5-Pillar Human Vocal Expression Sculpting**, **100% Native GarageBand EXS/CAF/Alchemy Band Rendering**, **Mandarin Tone (`倒字`) Checking**, and **Apple AudioUnit Mastering**.

[English](#english-overview) · [中文说明](#中文说明)

---

## 中文说明

`voxcpm-soulx-song` 是一套面向 macOS（Apple Silicon MPS + 原生 CoreAudio / GarageBand 音源库）的端到端 AI 歌曲创作、编曲、演唱与母带制作技能包，既可作为 **Agent Skill**（`skills/voxcpm-soulx-song/SKILL.md`）接入 AI 编程/创作助手，也可作为独立命令行工具链使用。

### 核心设计原则

1. **双模型各司其职**：
   - **VoxCPM2** 是纯说话 TTS / Voice Design 模型（没有 `singing` 参数），专门用于生成 8–10 秒干净零样本参考音色。
   - **SoulX-Singer** 负责真正的 SVS（歌声合成），严格按 MIDI 乐谱、音素与节拍唱出旋律（`--control score --pitch_shift 0`，禁用 `--auto_shift` 与 CUDA 专用的 `--fp16`）。
2. **真人级唱腔表现力塑形（`vocal_humanizer.py`）**：
   - **长音响度拱形曲线**：起音柔入（`-2.8 dB`）→ 中段气声/胸声推强（`+1.6 dB`）→ 尾音自然渐弱（`-4.0 dB`），不破坏辅音咬字。
   - **分段张力与胸腔共鸣曲线**：按段落（`v1/v2` → `pre` → `ch1/ch2/br/ch3` → `out`）平滑驱动 `145–320 Hz` 胸腔厚度、`1.1–3.6 kHz` 声带闭合核心与不对称暖泛音饱和。
   - **定点轻假声 / 气声头声**：仅对抒情段落的精致高音窗口做 `pyworld` 频谱包络与气声非周期性重合成（`32 ms` Hann 交叉淡化，始终从原始干声切片避免重叠二次失真）。
   - **乐句前自然吸气声** & **50 Hz 连续表现力 F0 曲线生成器**（用于 `--control melody` 场景）。
   - **前置交互门禁**：默认询问人声编排（`solo` 纯独唱 / `same-harmony` 同声部轻和声 / `duet` 双声部合唱）与唱腔预设（`natural` / `intimate_breathy` / `chest_power` / `raw`）。
3. **100% 原生库乐队伴奏与 Apple AU 母带**：
   - **Swift 离线渲染器（`gb_render.swift`）**：通过 `AVAudioEngine` + `AVAudioUnitSampler` 离线渲染 `35/66` 个可用原生 `.exs`（电吉他 Strat、指弹/立式贝斯、弦乐群、长笛、单簧管、中音萨克斯与全套管弦铜管），支持 `CC64` 延音、`CC11` 表情、弯音与 Apple 原生 `AUReverb2` / `AUMultibandCompressor` / `AUPeakLimiter`。
   - **原生 CAF / Alchemy 采样器（`gb_caf_sampler.py`）**：直接解析 `.exs` 分区并调用 `afconvert` 读取库乐队 `.caf` / `.wav` 录音室采样，解锁 **Steinway D-274 大钢琴**、**SoCal Live 真实套鼓**（含踩镲开合制音与轮循采样）、**Rhodes EPiano Mrk II** 与修复版 **Studio Acoustic Guitar**，实现 **0% FluidR3 GM 依赖**。
4. **中文「倒字」检测门禁与全曲客观质检**：
   - **GPU 合成前拦截倒字**：`check_mandarin_tones.py` 基于 `lw-tone-check` 进入音程模型检测阴平/阳平/上声/去声与旋律跳进冲突。
   - **分段 SHA-256 缓存合成**：`synthesize_vocals_cached.py` 支持局部改词秒级重合与 F0 MAE 超阈值自动重摇。
   - **客观质检（`qa_verify_song.py`）**：输出 LUFS、峰值、4× 过采样真峰值（`dBTP`）、立体声相位相关性、段落 `VocalLift`、7 频段车载光谱分布、音色/性别一致性漂移检测、`pyworld` F0 MAE 以及 Paraformer 中文 ASR 识别字错率（CER）。

---

## English Overview

### Pipeline Architecture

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

### Repository Structure

```text
voxcpm-soulx-song/
├── LICENSE                                  # MIT License
├── Makefile                                 # build / verify / probe-exs / clean targets
├── README.md
├── scripts/
│   ├── build_gb_render.sh                   # Compile Swift EXS & Apple AU offline renderer
│   ├── setup_env.sh                         # Bootstrap workspace, repos, and Python 3.11/3.10 venvs
│   └── install_companion_skills.sh          # Install upstream lw-* & mc-* songwriting skills
└── skills/
    └── voxcpm-soulx-song/
        ├── SKILL.md                         # Master Agent Skill runbook (Stages 0-6)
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

## Quick Start (macOS Apple Silicon)

### 1. Use as an Agent Skill
Copy or symlink `skills/voxcpm-soulx-song` into your agent's skills directory (or set `VOXCPM_SOULX_ROOT` to your dedicated SSD workspace, e.g. `/Volumes/SSD/VoxCPM-SoulX-Song`).

### 2. Bootstrap Workspace & Build Native GarageBand Renderer
```bash
export VOXCPM_SOULX_ROOT="/Volumes/SSD/VoxCPM-SoulX-Song"  # or any SSD path
bash scripts/setup_env.sh
```
Or compile just the Swift GarageBand/AU renderer:
```bash
make build
```

### 3. (Optional) Install Companion Songwriting & Audit Skills
This workflow integrates with 7 companion open-source skills (`lw-workflow`, `lw-mandarin`, `lw-tone-check`, `mc-workflow`, `mc-arrangement-arch`, `mc-render-compile`, `mc-ai-tell-audit`):
```bash
bash scripts/install_companion_skills.sh
```

### 4. Verify Scripts & Probe Local GarageBand EXS Instruments
```bash
make verify
make probe-exs   # probes installed /Library/Application Support/{Logic,GarageBand}/*.exs
```

### 5. Run Standalone Humanizer or Tone Check
```bash
# Check Mandarin lyrics vs melody for dao-zi conflicts before GPU synthesis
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

## Verified Objective QA Benchmarks

| Reference Song | Mode / Band | Master LUFS / Peak | Stereo Phase (Full / Low) | Lead F0 MAE | Paraformer CER | Timbre Drift Warnings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **《小城与你们》(Mandopop, 94 BPM)** | Duet (EXS + FluidR3) | `-12.21 LUFS` / `-1.00 dBFS` (`-0.84 dBTP`) | `+0.773` / `+0.908` | `0.13 st` (`377` notes) | `1.86%` (`7/377`) | — |
| **《风吹过操场》(Campus Folk, 88 BPM)** | Solo (`natural` expression) | — | — | `0.16 st` | `2.99%` (`14/468`) | `0` |
| **《雨停在旧路口》(Rainy Pop, 90 BPM)** | Solo (100% Native GarageBand) | `-12.90 LUFS` / `-1.16 dBFS` (`-0.33 dBTP`) | `+0.816` / `+0.901` | `0.16 st` (`371` notes) | — | `0` (`18/18` segs) |

---

## Upstream Acknowledgments & Licenses

- **Code & Original Skill Scripts in this Repo**: [MIT License](./LICENSE)
- **[OpenBMB/VoxCPM](https://github.com/OpenBMB/VoxCPM)**: Voice Design / TTS reference timbre generation
- **[Soul-AILab/SoulX-Singer](https://github.com/Soul-AILab/SoulX-Singer)**: Zero-shot MIDI-controlled Singing Voice Synthesis & preprocessing
- **[jtydhr88/lyric-writing-skills](https://github.com/jtydhr88/lyric-writing-skills)** (MIT) & **[jtydhr88/music-composition-skills](https://github.com/jtydhr88/music-composition-skills)** (MIT): Companion songwriting, arrangement architecture, and AI-tell audit skills (`lw-*`, `mc-*`)
