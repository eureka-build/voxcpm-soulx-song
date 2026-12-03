# Companion Songwriting & Audit Skills Bridge (`LYR-SPEC` / `ARR-SPEC` -> VoxCPM2 + SoulX-Singer + GarageBand)

`voxcpm-soulx-song` pairs seamlessly with 7 upstream open-source songwriting and composition skills (from [`jtydhr88/lyric-writing-skills`](https://github.com/jtydhr88/lyric-writing-skills) and [`jtydhr88/music-composition-skills`](https://github.com/jtydhr88/music-composition-skills), MIT License — install as sibling skills via `scripts/install_companion_skills.sh`):

| Skill | Role in Pipeline | Key Deliverable / Artifact |
| :--- | :--- | :--- |
| [`lw-workflow`](../../lw-workflow/SKILL.md) | Lyric-writing entry point & router (`先词后曲` vs `先曲后词`, `谁在唱、唱给谁`) | `outputs/00_lyr_spec.md` (`LYR-SPEC`) |
| [`lw-mandarin`](../../lw-mandarin/SKILL.md) | Mandarin 十三辙 rhyme families, syllable count, pauses, breathability, open/closed vowels | Polished singable Chinese lyrics |
| [`lw-tone-check`](../../lw-tone-check/SKILL.md) | Incoming-interval vs syllable-tone `倒字` detector (`§2`–`§6` + `checks.self_audit`) | Run via [check_mandarin_tones.py](../scripts/check_mandarin_tones.py) after Stage 2 |
| [`mc-workflow`](../../mc-workflow/SKILL.md) | Composition & arrangement master router (key, BPM, vocal, section roles, brief -> spec) | `outputs/00_arr_spec.md` (`ARR-SPEC`) |
| [`mc-arrangement-arch`](../../mc-arrangement-arch/SKILL.md) | Macro energy curve, instrument entry/exit matrix, subtractive drops (e.g. `ch3_a`), ending fade | Dynamic arrangement plan (`02_arrangement.json`) |
| [`mc-render-compile`](../../mc-render-compile/SKILL.md) | Compiler handoff translating `LYR-SPEC` + `ARR-SPEC` into target engine input (no audio synthesis itself) | Compiles into `02_lead_target_metadata.json` + `03_render_*_band.py` |
| [`mc-ai-tell-audit`](../../mc-ai-tell-audit/SKILL.md) | Post-generation 14-point AI-tell diagnostic checklist & symptom -> module routing | Human listening audit paired with `qa_verify_song.py` + `read_file` |

---

## End-to-End 5-Phase Handoff Flow

### 1. From Zero to Lyrics (`lw-workflow` + `lw-mandarin`)
Activate when the user wants **original lyrics written from a theme**, or wants existing draft lyrics tightened before composing:
1. Run `lw-workflow` first: clarify speaker (`谁在唱`), addressee (`唱给谁听`), core narrative (`主歌讲具体画面`) vs central hook (`副歌放反复唱的那句`), and fork (`先词后曲` vs `先曲后词`).
2. Load `lw-mandarin` for Mandarin lines: check 十三辙 rhyme family, trim tongue-twister consonant clusters or over-dense syllables, avoid landing high climax notes (`>= MIDI 64`) on closed/narrow vowels (`i`/`u`/`ü`) when wide open vowels (`a`/`ao`/`ang`) are available, and write `outputs/00_lyr_spec.md`.

### 2. Arrangement & Macro Energy Architecture (`mc-workflow` + `mc-arrangement-arch`)
Activate before writing `02_build_*_score.py` and `03_render_*_band.py`:
1. Use `mc-workflow` to lock key, BPM, meter, vocal arrangement (`solo` / `same-harmony` / `duet`), and instrument roster, saving `outputs/00_arr_spec.md`.
2. Use `mc-arrangement-arch` whenever Verses and Choruses feel too flat/uniform:
   - Map exact **instrument entry/exit events** (`Intro` solo acoustic -> `Verse 1` sparse rhythm -> `Pre-Chorus` build -> `Chorus` full bass/strings/shaker).
   - Schedule at least one **subtractive pullback** (e.g., dropping drums/bass in `Chorus 3a` before final `ch3_b–d` bloom).
   - Ensure `Verse 2` adds new rhythmic/counter-melody detail (e.g., flute/piano fills) instead of copying `Verse 1`, and give `Outro Tail` a gradual wind-down rather than an abrupt cut.

### 3. Score Compile & Mandarin Tone Gate (`mc-render-compile` + `lw-tone-check`)
In our local macOS production engine, **Stage 2 + Stage 3 play the role of `mc-render-compile`**:
- Instead of outputting only Suno/YuE text prompts, `mc-render-compile` principles compile `LYR-SPEC` + `ARR-SPEC` cleanly into:
  - `outputs/02_lead_target_metadata.json` (and optional `02_harmony_target_metadata.json`),
  - `outputs/02_arrangement.json`,
  - `scripts/03_render_*_band.py` (EXS + FluidR3 + Apple Loops stems).
- **Mandatory Mandarin Tone & Phrasing Gates (Right After Stage 2, Before Stage 4 Synthesis)**:
  ```bash
  "$ROOT/venvs/soulx/bin/python" \
    "$ROOT/skills/voxcpm-soulx-song/scripts/check_mandarin_tones.py" \
    --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
    --high-only

  "$ROOT/venvs/soulx/bin/python" \
    "$ROOT/skills/voxcpm-soulx-song/scripts/check_phrasing_gate.py" \
    --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
    --strict
  ```
  Apply `lw-tone-check` §5 & §6: read flagged `HIGH` phrases aloud (`v1`/`pre`/`ch`/`br`); resolve awkward meaning flips via word swap (`换字`), word order (`改词序`), note lengthening, or a 1–2 st melodic adjustment BEFORE spending GPU synthesis time. Review any [mandopop-phrasing-rules.md](./mandopop-phrasing-rules.md) warnings (`OVER_SUSTAINED_VERSE`, `MONOTONOUS_PHRASING`, `LOW_VC_CONTRAST`, `CLOSED_VOWEL_HIGH_LONG`) so Verses stay crisp and Choruses earn their long sustains.

### 4. Post-Generation Audit (`mc-ai-tell-audit` + `qa_verify_song.py` + `read_file`)
Objective metrics (`LUFS`, `TruePeak`, `F0 MAE`, `ASR CER`, `Timbre Consistency`) do not catch musical monotony, awkward breath placement, or abrupt endings. Always pair `qa_verify_song.py` with `mc-ai-tell-audit` AND direct listening (`read_file` on Verse/Chorus/Outro clips):

| Observed Symptom (`mc-ai-tell-audit`) | Inspect First | Owning Module & Concrete Fix |
| :--- | :--- | :--- |
| 换气声生硬 / 出现时机怪异 | `03_lead_vocal_humanized.wav` | Adjust `--breath-db` (`-38` / `-40`), `--no-breaths`, or `<SP>` durations in `02_build_*_score.py` |
| 主歌、副歌听起来像同一段 / 没起伏 | `04_band_*.wav` + `05_*.wav` | Revisit `mc-arrangement-arch`: pull instruments out in `v1`/`pre`/`ch3_a`, widen `section_tension` or use `chest_power` |
| 副歌突然变声线 / 男女漂移 | `qa_verify_song.py` Timbre check + `read_file` | Remove unstable secondary prompt (`--climax-prompt-wav`); keep single verified prompt (`01_lead_aligned.wav`) |
| 歌词唱出来被听错（倒字） | `check_mandarin_tones.py` + ASR log | Fix `POLY_PHRASE_OVERRIDES` or `lw-tone-check` §6 (`换字` / `改词序` / `微调音高`) in `02_build_*_score.py` |
| 长音平直像机器人 | `VOCAL EXPRESSION METRICS` | Ensure `"loudness_db"` is unset in score metadata & re-run `vocal_humanizer.py --profile natural` |
| 全曲节奏模板化 / 主歌拖腔过密 / 赶拍喘不过气 | `check_phrasing_gate.py` | Keep Verses to `0–1` long note (`>= 1.0s`), preserve Verse/Chorus contrast (`密主疏副` or `疏主阔副`), add `>= 0.55–0.80s` breath rests + instrument Call-and-Response |
| 结尾突然截断、没有余韵 | `Outro Tail` (`read_file` clip) | Keep `outro_tail` bars + `fade_out_sec` + `apply_apple_au_fx(..., tail_sec=1.5)` in `04_mix_master*.py` |
