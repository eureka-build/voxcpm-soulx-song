# voxcpm-soulx-song

[![CI](https://github.com/eureka-build/voxcpm-soulx-song/actions/workflows/ci.yml/badge.svg)](https://github.com/eureka-build/voxcpm-soulx-song/actions/workflows/ci.yml)

[English](README.md) · 中文版

**一次基于 `VoxCPM2 + SoulX-Singer + Gemini + macOS 原生库乐队` 的端到端 AI 歌曲创作与演唱实验技能包。**

> **项目定位（先说清楚边界）：**
> - **实验性探索**：这是一次用 AI Agent（Gemini）编排本地开源语音/歌声模型（`VoxCPM2` + `SoulX-Singer`）与 macOS 原生库乐队（GarageBand / Logic `EXS`、`CAF`、`Alchemy`、`Apple Loops` 与 Apple AudioUnits），尝试从一句话灵感走到 48 kHz 立体声母带与 Bar-1 对齐分轨的工程实践。
> - **用时间换可控性**：和一键出歌的云端模型不同，完整走一遍工作流（立意写词、编曲结构、倒字检测、冒烟测试、分段歌声合成、唱腔塑形、库乐队分轨渲染与多轮听审修复）单曲通常需要 **30–60 分钟**。
> - **不打包任何版权作品或模型权重**：本仓库仅包含流程技能、DSP/渲染/质检脚本与安装桥接脚本，不含任何歌词成品、音频或模型权重文件。

---

## 为什么做这次尝试

Suno、Udio 等云端端到端模型几秒钟就能输出一首听起来完整的歌，但它们是**黑盒**：你没法逐小节改旋律、没法只修其中一个唱错或“倒字”的中文字而不重摇整首歌、没法单独调整钢琴或吉他的踏板与混响，更拿不到与 DAW 第一小节严格对齐的干声与分轨。

另一方面，像 [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) 与 [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) 这样的规格驱动（Spec-Driven）技能库已经很好地解决了**作词与编曲决策层**（`LYR-SPEC` / `ARR-SPEC`），但执行渲染依然主要依赖外部工具。

**本项目的尝试，就是把这套专业作词/编曲规格决策层，直接接到一套 100% 本地可控的 macOS 执行管线上：**
1. **VoxCPM2**：专门负责 TTS / Voice Design 造 8–10 秒干净说话音色（VoxCPM 本身是纯说话模型，没有 `singing` 参数）。
2. **SoulX-Singer**：专门负责 SVS 歌声合成，严格按照 MIDI 音高、音素与节拍唱出旋律（`--control score --pitch_shift 0`）。
3. **Gemini（作为编排制作人 Agent）**：串联立意、写词、编曲规格、编写单曲 Python 乐谱/编曲脚本，并直接切分音频片段复听与定位问题。
4. **macOS 原生库乐队与 Apple AudioUnits**：离线渲染 100% 原生乐器伴奏分轨并完成混音母带胶合。

---

## 值得了解的核心设计亮点

如果你关注「如何把 AI 作词编曲规格真正落地成可控的本地工程管线」，下面这 5 项设计最值得重点介绍：

1. **经典华语金曲校准的「分段呼吸与留白门禁」**（[`check_phrasing_gate.py`](skills/voxcpm-soulx-song/scripts/check_phrasing_gate.py) + [`mandopop-phrasing-rules.md`](skills/voxcpm-soulx-song/references/mandopop-phrasing-rules.md)）
   - 对照《十年》《晴天》《遇见》《突然好想你》《可惜不是你》等经典抒情结构设计，避免全曲每 4 小节套用同一套拖腔模板的「AI 念经感」。
   - 明确区分**声学底线硬门禁**（`--strict` 拦截 `< 0.13s` 短音、机枪式连发快音、`> 86%` 窒息占空比、`< 0.45s` 无气口、抒情拍速超 `26` 字/4 小节）与**分段差异化音乐指标**（主歌克制 `0–1` 长音、预副歌留换气推进、副歌/桥段 `1–2` 个开口韵母长音锚点、闭口高长音提醒），校验**型 A「密主疏副」**与**型 B「疏主阔副」**主副歌对比，并把 `>= 1.1s` 停顿精确分配给钢琴/吉他/萨克斯做 **Call-and-Response 问答应答**。
2. **防性别坍缩音色体检与同音色真实吸气库**（[`register_voice.py`](skills/voxcpm-soulx-song/scripts/register_voice.py) + [`init_song_project.sh`](skills/voxcpm-soulx-song/scripts/init_song_project.sh) + [`vocal_humanizer.py`](skills/voxcpm-soulx-song/scripts/vocal_humanizer.py)）
   - 音色归档入库前自动执行声学体检（`80–200 Hz` 胸声能量占比、底噪/削波、基频稳定性），把高音易坍缩的高风险参考音色拦在合成之前。
   - 自动从同一 VoxCPM2 参考音色中切出真实换气声存入 `voice_bank/<id>/breaths/`，新建工程时自动挂载到 `outputs/01_lead_breaths/`，让长停顿后的起唱呼吸与本音色完全贴合（缺失时自动回退至塑形 DSP 气声）。
3. **SHA-256 分段缓存与局部 Best-of-N 盲听选优**（[`synthesize_vocals_cached.py`](skills/voxcpm-soulx-song/scripts/synthesize_vocals_cached.py)）
   - 改一两句词或只重抽个别咬字/音色偏弱的段落（`--reroll-indices v2_b,br_a --takes 3`），其余段落命中缓存秒过；多 Take 候选自动按 `pyworld` F0 MAE + Paraformer ASR CER + 音色一致性打分，并导出拼接盲听带与 `reroll_report.json`。
4. **辅音保护的五维时域真人唱腔塑形**（[`vocal_humanizer.py`](skills/voxcpm-soulx-song/scripts/vocal_humanizer.py)）
   - 在时域叠加长音响度拱形（柔入 → 中段推强 → 尾音渐弱）、主副歌胸腔张力曲线、定点 `pyworld` 轻假声窗口、同音色真实吸气，并支持带清辅音起音 `F0=0` 保护的 50 Hz F0 曲线生成（`--control melody --humanize-f0`），避免颤音抹糊辅音咬字。
5. **合成前中文「倒字」检测与双后端分轨渲染**（[`check_mandarin_tones.py`](skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py) + [`band_renderer.py`](skills/voxcpm-soulx-song/scripts/band_renderer.py)）
   - 在消耗 GPU/MPS 合成前即检出进入音程导致的声调语义翻车（实测压至 `0` 高危倒字），并支持 macOS 100% 原生库乐队 9 轨（`EXS`/`CAF`/`Alchemy`/`Apple Loops` + Apple AU 母带）与跨平台 Linux FluidSynth + 纯 DSP 回退渲染。

---

## 诚实复盘：优点与不足

基于多首中英文歌曲的实测迭代，直接列出这套 `VoxCPM2 + SoulX-Singer + Gemini` 路线的真实优点与当前短板：

### 优点（Strengths）
- **100% 本地逐小节、逐字可控**：所有歌词、音素、MIDI 音高、和弦进行、乐器进退场都在本地脚本与 JSON 中透明可控；配合 SHA-256 分段缓存与局部 Best-of-N 重抽（`synthesize_vocals_cached.py --reroll-indices`），局部改词或重选 Take 只需秒级耗时，无需整首重来。
- **真正可用于后期 DAW 的工程交付物**：直接产出 48 kHz 母带 `.wav`、320 kbps `.mp3`、同步 `.lrc` 歌词、9 轨原生库乐队分轨（`gb_render.swift` + `gb_caf_sampler.py`），以及对齐第一小节的干声与多轨 MIDI 工程包（`garageband_pack/`）。
- **可量化的中文演唱与分段结构质检**：集成合成前中文「倒字」检测（`check_mandarin_tones.py`）、分段留白与主副歌对比门禁（`check_phrasing_gate.py`）、`pyworld` 音高误差自动重摇（实测 `F0 MAE = 0.13–0.16 st`）、Paraformer 中文 ASR 咬字校验（`CER = 1.86%–6.86%`）与音色/性别漂移检测。
- **音色体检、真实吸气库与无损动态塑形**：`register_voice.py` 自动完成音色健康审计、提取真实吸气样本并归档；`vocal_humanizer.py` 在时域叠加长音响度拱形、副歌胸腔张力曲线、定点 `pyworld` 轻假声窗口与同音色真实吸气，同时保住辅音清晰度。

### 不足与当前局限（Limitations）
- **细节处仍有可闻 AI 味**：复杂转音、极细微的气声叹息、真实歌手的情感微动态与连音咬字细节，与真人专业歌手及顶级商业闭源模型仍有差距，仍需人工试听配合 `mc-ai-tell-audit` 做局部重渲染修复。
- **制作周期慢、重度依赖强推理 Agent 与人工听审**：一首歌通常需要 **30–60 分钟** 的多轮协同与复听微调，远不如 Suno 等一键式工具省事快捷。
- **SoulX-Singer 声学稳定性边界明显**：抒情段落若连续密集塞入过多十六分音符（4 小节超过 26 个汉字），或副歌切换带喘息/戏剧化压低声线的第二参考音频，高音区（`MIDI 62–65`）容易出现音色变薄甚至男女声线坍缩，必须在规则与脚本中严加约束。
- **高质量伴奏仍偏重 macOS 库乐队**：`gb_render.swift` 与 `gb_caf_sampler.py` 依赖 macOS 原生 `AVFoundation` / `AudioToolbox` 及本机 GarageBand 采样库；非 macOS / Linux GPU 服务器现在可通过 [`band_renderer.py`](skills/voxcpm-soulx-song/scripts/band_renderer.py)（`--backend fluidsynth`）与 `dsp_utils.py` 纯 DSP 回退跑通全流程，但伴奏音色质感会低于 macOS 原生库乐队。
- **仍需按单曲生成脚本**：目前需要由 Gemini 根据每首歌的 `ARR-SPEC` 编写或调整对应的 `02_build_*_score.py` 与 `03_render_*_band.py`，尚未封装成零代码 GUI 或通用一键编曲器。

---

## 开源技能归属与上游致谢

本项目整合了多套优秀的开源项目与技能库，在此明确标注所有使用的开源技能、来源仓库、作者与协议：

### 1. 引用的 7 个开源伴随技能（通过桥接文档与安装脚本联动）

> **开源合规与非转售说明**：本仓库**不直接搬运、复制或二次分发**上述上游技能源码，仅提供联动桥接说明（[songwriting-and-audit-bridge.md](skills/voxcpm-soulx-song/references/songwriting-and-audit-bridge.md)）与一键拉取脚本（[scripts/install_companion_skills.sh](scripts/install_companion_skills.sh)），由使用者按上游各自的 `LICENSE` 与 `NOTICE` 条款从原仓库直接安装使用。

| 技能名称 | 来源开源仓库 | 原作者 / 协议 | 在本流程中的职责 |
| :--- | :--- | :--- | :--- |
| `lw-workflow` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | 作词总路由与立意门禁（产出 `LYR-SPEC`：谁在唱、唱给谁、主副歌分工） |
| `lw-mandarin` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | 普通话十三辙押韵、字数节奏、停顿换气与高音开闭口音检查 |
| `lw-tone-check` | [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) | Terry Jia (`jtydhr88`) · MIT | 中文「倒字」进入音程理论模型（本仓库 [check_mandarin_tones.py](skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py) 为其 §2/§4 规则的代码实现） |
| `mc-workflow` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | 作曲编曲总路由（产出 `ARR-SPEC`：调性、速度、段落表、人声与乐器编制） |
| `mc-arrangement-arch` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | 宏观能量曲线、乐器进退场矩阵、减法撤层设计与结尾渐弱 |
| `mc-render-compile` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | 将 `LYR-SPEC` + `ARR-SPEC` 结构化编译交接给 Stage 2/3 乐谱与伴奏渲染器 |
| `mc-ai-tell-audit` | [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills) | Terry Jia (`jtydhr88`) · MIT | 生成后 14 项「AI 味」人工听审检查单与问题模块定位 |

### 2. 核心底层模型、架构参考与编排 Agent

| 组件 | 来源 / 归属 | 职责 |
| :--- | :--- | :--- |
| **VoxCPM2** | [`OpenBMB/VoxCPM`](https://github.com/OpenBMB/VoxCPM) | TTS / Voice Design 零样本参考音色生成（8–10 秒干净说话干声） |
| **SoulX-Singer** | [`Soul-AILab/SoulX-Singer`](https://github.com/Soul-AILab/SoulX-Singer) | 零样本 MIDI 乐谱控制歌声合成（SVS）与逐帧预处理标注 |
| **双模型思路参考** | 社区 `voxcpm-audio-mcp` | 明确区分 VoxCPM 造音色与 SoulX-Singer 唱旋律的双模型架构 |
| **Gemini** | Google Gemini（编排与音频审查 Agent） | 负责词曲规格起草、单曲脚本编写、流程调度与分段实听质检 |

---

## 流水线架构

```mermaid
flowchart LR
  Gate["前置交互门禁<br/>(solo / same-harmony / duet<br/>+ 表现力预设)"] --> S0["Stage 0: 工程初始化与呼吸挂载<br/>(init_song_project.sh + 真实吸气)"]
  S0 --> S1["Stage 1: VoxCPM2 造音色<br/>+ SoulX 逐帧对齐<br/>+ register_voice.py (体检与吸气提取)"]
  S1 --> S2["Stage 2: 词曲、倒字与留白门禁<br/>(LYR-SPEC + ARR-SPEC<br/>+ check_mandarin_tones + check_phrasing_gate)"]
  S2 --> S3["Stage 3: 100% 原生库乐队伴奏<br/>(gb_render.swift + gb_caf_sampler.py<br/>+ Apple Loops)"]
  S2 --> S4["Stage 4: 分段缓存歌声合成<br/>(Best-of-N 重抽 + vocal_humanizer.py<br/>同音色真实吸气)"]
  S3 --> S5["Stage 5: 混音闪避与 Apple AU 母带<br/>(dsp_utils.py + export_lrc.py)"]
  S4 --> S5
  S5 --> S6["Stage 6: 客观质检与听审审计<br/>(qa_verify_song.py + mc-ai-tell-audit)"]
```

---

## 自然语言调用示例（配合 Gemini / AI Agent）

将本技能包挂载给 Agent 后，可以直接用自然语言驱动：

```text
# 1. 从零创作并制作一首完整歌曲（词曲 + 演唱 + 100% 库乐队伴奏 + 母带）
"使用 voxcpm-soulx-song 技能生成一首校园青年音、有点悲伤的国语流行歌曲，
 主题是雨停在旧路口，纯独唱，伴奏全部使用库乐队原生音色。"
→ 前置门禁确认 (solo + natural) → lw-workflow + lw-mandarin → mc-workflow + mc-arrangement-arch
→ Stage 2 乐谱与倒字检查 → Stage 3 库乐队分轨渲染 → Stage 4 SoulX 合成 + 真人唱腔塑形
→ Stage 5 Apple AU 混音母带 → Stage 6 qa_verify_song.py + mc-ai-tell-audit

# 2. 对已有歌词重新编曲与改风格
"把这首歌词改成 94 BPM F大调国语流行编曲，用库乐队 Steinway 钢琴、SoCal 鼓组和 Vintage Strat。"

# 3. 声音 AI 味审计与局部重渲染
"这几句副歌听起来有点平直抢拍，按 mc-ai-tell-audit 审计一下，调整字距与唱腔后只重渲染改动段落。"
```

---

## 快速安装与使用（macOS Apple Silicon）

### 1. 克隆仓库并初始化工作区
```bash
git clone https://github.com/eureka-build/voxcpm-soulx-song.git
cd voxcpm-soulx-song

export VOXCPM_SOULX_ROOT="/Volumes/SSD/VoxCPM-SoulX-Song"  # 可设为任意本地或 SSD 目录
bash scripts/setup_env.sh
```
`setup_env.sh` 会初始化 `cache/`、`models/`、`songs/`、`voice_bank/`，拉取 `OpenBMB/VoxCPM` 与 `Soul-AILab/SoulX-Singer`，编译 `bin/gb_render`，并在检测到 `uv` 时创建 Python 3.11 / 3.10 隔离虚拟环境。

### 2. 安装 7 个开源伴随技能（推荐）
从 `jtydhr88/lyric-writing-skills` 与 `jtydhr88/music-composition-skills` 拉取对应技能并安装到 `skills/` 目录：
```bash
bash scripts/install_companion_skills.sh
```

### 3. 注册为 Agent Skill
将 `skills/*` 复制或软链接到你的 Agent 技能目录（如 `~/.agents/skills/` 或 `~/.claude/skills/`）。

### 4. 校验脚本、运行 8 小节极简示例与单元测试
```bash
make verify      # bash -n + py_compile + CLI --help 检查
make test        # 跨平台单元测试与合成波形冒烟测试 (tests/test_pipeline_smoke.py)
make probe-exs   # (macOS) 编译 gb_render 并探测本机 Logic / GarageBand .exs 可用性

# 用 8 小节极简示例渲染伴奏分轨（macOS 默认走 GarageBand，Linux 自动走 FluidSynth）
python3 skills/voxcpm-soulx-song/scripts/band_renderer.py \
  --backend auto \
  --arrangement examples/minimal_8bar/outputs/02_arrangement.json \
  --out-dir /tmp/minimal_8bar_stems
```
无版权音频依赖的 8 小节测试工程详见 [`examples/minimal_8bar/`](examples/minimal_8bar/README.md)。

### 5. 独立命令行工具示例
```bash
# GPU 合成前检查中文歌词与旋律是否存在「倒字」风险
python3 skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --high-only

# 校验分段留白、气口停顿与主副歌对比度（密主疏副 / 疏主阔副）
python3 skills/voxcpm-soulx-song/scripts/check_phrasing_gate.py \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --strict

# 对已入库音色补做声学体检并提取同音色真实吸气样本到 voice_bank/
"$VOXCPM_SOULX_ROOT/venvs/soulx/bin/python" skills/voxcpm-soulx-song/scripts/register_voice.py \
  --backfill-breaths zh_male_campus_youth_rainy_121Hz

# 仅对指定问题段落做多 Take Best-of-N 重抽并导出盲听拼接带
"$VOXCPM_SOULX_ROOT/venvs/soulx/bin/python" skills/voxcpm-soulx-song/scripts/synthesize_vocals_cached.py \
  --song-dir "$SONG_DIR" --role lead \
  --prompt-wav "$SONG_DIR/outputs/01_lead_aligned.wav" \
  --prompt-meta "$SONG_DIR/outputs/01_lead_metadata.json" \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --out-wav "$SONG_DIR/outputs/03_lead_vocal_dry.wav" \
  --reroll-indices v2_b,br_a --takes 3 \
  --audition-dir "$SONG_DIR/outputs/auditions"

# 对已有 24 kHz 干声快速重塑真人唱腔动态、同音色吸气与假声（约 2 秒）
"$VOXCPM_SOULX_ROOT/venvs/soulx/bin/python" skills/voxcpm-soulx-song/scripts/vocal_humanizer.py \
  --in-wav "$SONG_DIR/outputs/03_lead_vocal_dry.wav" \
  --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
  --out-wav "$SONG_DIR/outputs/03_lead_vocal_humanized.wav" \
  --breath-dir "$SONG_DIR/outputs/01_lead_breaths" \
  --profile natural --falsetto-mode auto
```

---

## 仓库目录结构

```text
voxcpm-soulx-song/
├── LICENSE                                  # MIT 开源协议（本仓库原创代码与文档）
├── Makefile                                 # build / verify / test / probe-exs / clean
├── README.md                                # 英文主文档
├── README_ZH.md                             # 中文说明文档
├── .github/workflows/ci.yml                 # Linux CI（语法检查、倒字检查、单元测试与 FluidSynth 渲染）
├── examples/minimal_8bar/                   # 纯配置 8 小节测试示例（不含音频文件）
├── tests/test_pipeline_smoke.py             # 跨平台单元测试与合成波形冒烟测试
├── scripts/
│   ├── build_gb_render.sh                   # 编译 macOS Swift EXS 与 Apple AU 离线渲染器
│   ├── setup_env.sh                         # 一键初始化工作区、上游模型源码与 Python 环境
│   └── install_companion_skills.sh          # 从 jtydhr88 仓库安装 7 个伴随作词/编曲技能（MIT）
└── skills/
    └── voxcpm-soulx-song/
        ├── SKILL.md                         # 核心技能运行手册（Stage 0–6）
        ├── presets/
        │   ├── campus_folk_88.json
        │   ├── country_108.json
        │   └── mandopop_94.json
        ├── references/
        │   ├── exs_inventory.json
        │   ├── garageband-exs-inventory.md
        │   ├── human-vocal-expression.md
        │   ├── mandopop-phrasing-rules.md
        │   ├── songwriting-and-audit-bridge.md
        │   ├── styles-and-arrangements.md
        │   └── troubleshooting-and-qa.md
        └── scripts/
            ├── band_renderer.py             # 跨平台 Stage 3 伴奏后端调度器（garageband | fluidsynth）
            ├── check_mandarin_tones.py      # 中文「倒字」检测器
            ├── check_phrasing_gate.py       # 经典华语校准的分段呼吸、留白与主副歌对比门禁
            ├── dsp_utils.py                 # 48 kHz EQ、分频段去齿音、人声闪避、Apple AU FX
            ├── export_lrc.py                # 母带时间轴同步 .lrc 歌词导出
            ├── gb_caf_sampler.py            # 直读库乐队 .caf / Alchemy 采样（Steinway / SoCal / Rhodes / 原声吉他）
            ├── gb_render.swift              # Swift AVAudioEngine 离线 EXS + Apple AU 渲染器
            ├── init_song_project.sh         # 可移植工程脚手架、音色库与真实吸气样本挂载
            ├── probe_exs_inventory.py       # 批量探测本机 .exs 音源可用性
            ├── qa_verify_song.py            # LUFS、TruePeak、相位、F0 MAE、音色漂移与 Paraformer ASR 质检
            ├── register_voice.py            # 音色健康体检、真实吸气提取与 voice_bank/ 归档
            ├── synthesize_vocals_cached.py  # SHA-256 分段缓存、F0/CER Best-of-N 重抽与盲听带导出
            └── vocal_humanizer.py           # 五维真人唱腔塑形引擎（含真实吸气与辅音保护 F0 生成）
```

---

## 实测客观质检基准

以下为本地实测歌曲记录到的客观指标（仓库本身不上传音频成品）：

| 实测工程 | 人声 / 伴奏模式 | 母带响度 / 峰值 | 立体声相位 (全频 / 低频) | 主唱 F0 MAE | Paraformer 中文 CER | 音色漂移告警 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **《小城与你们》(Mandopop, 94 BPM)** | 男女对唱 (EXS + FluidR3) | `-12.21 LUFS` / `-1.00 dBFS` (`-0.84 dBTP`) | `+0.773` / `+0.908` | `0.13 st` (`377` 音符) | `1.86%` (`7/377`) | — |
| **《风吹过操场》(校园民谣, 88 BPM)** | 纯独唱 (`natural` 预设) | — | — | `0.16 st` | `2.99%` (`14/468`) | `0` |
| **《雨停在旧路口》(国语流行, 90 BPM)** | 纯独唱 (100% 原生库乐队) | `-12.90 LUFS` / `-1.16 dBFS` (`-0.33 dBTP`) | `+0.816` / `+0.901` | `0.16 st` (`371` 音符) | — | `0` (`18/18` 段) |
| **《雨停在旧路口（82 BPM 慢板呼吸版）》(国语慢板呼吸版, 82 BPM)** | 纯独唱 (100% 原生库乐队, 真实吸气 + Best-of-N) | `-13.14 LUFS` / `-1.16 dBFS` (`-0.25 dBTP`) | `+0.773` / `+0.885` | `0.13 st` (`175` 音符) | `6.86%` (`12/175`) | `0` (`14/14` 段) |

---

## 开源协议

本仓库中所有原创脚本、Swift 源码、预置参数与文档均采用 [MIT License](./LICENSE) 开源。
上游模型权重（`VoxCPM2`、`SoulX-Singer`）、macOS 库乐队自带音源库以及伴随作词/编曲技能均各自保留其原仓库协议与版权。
