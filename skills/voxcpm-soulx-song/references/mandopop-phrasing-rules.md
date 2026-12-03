# Classic-Mandopop-Calibrated Phrasing, Breathing & Long-Note Rules (v2)

Why rigid uniform rules fail—and how real Mandopop hits balance **density contrast, rest anchors, and strategic sustain**.

---

## 1. Benchmark Lessons from Classic Mandopop Ballads

Across iconic Mandarin ballads—**《十年》** (陈奕迅)、**《晴天》** (周杰伦)、**《遇见》** (孙燕姿)、**《突然好想你》** (五月天)、**《可惜不是你》** (梁静茹)—almost none repeat the exact same `2 long notes (>=1.0s)` template every 4 bars. Doing so creates a mechanical, template-driven "chanting" feel and prevents Chorus sustained hooks from standing out.

| Reference Song | Verse Phrasing | Pre-Chorus / Transition | Chorus Phrasing & Long-Note Placement | Musical Takeaway |
| :--- | :--- | :--- | :--- | :--- |
| **《十年》** | Steady 8th/4th narrative (`14–18` chars/4 bars), conversational breath pauses | Rising tension | Widened contour, **1–2** key hook sustains at phrase tails (`来` / `斯`) | Verse narrates cleanly; save long sustain for Chorus emotional peaks |
| **《晴天》** | Crisp, dense conversational 8th/16th pickups (`18–22` chars/4 bars) | Short lift | Brighter, cleaner open phrasing; natural tail extension (`好想你`) | Rhythmic **density contrast** (`密主疏副`) makes Chorus feel liberating |
| **《遇见》** | Smooth flowing 4-bar breathing units, restrained tails | Smooth pickup | Parabolic arc; clean, punctual tail sustains (`景` / `爱`), never bloated | Avoid forced dragging when the melody wants forward momentum |
| **《突然好想你》** | Sparse, restrained space (`11–14` chars/4 bars) in low register | Incremental build | High register belting + **1–2** iconic climactic sustains (`好想你—`) | **Spacious Verse -> Elevated/Belted Chorus** (`疏主阔副`) works via pitch & energy jump |
| **《可惜不是你》** | Tender low-register storytelling | Rising ladder | Wide melodic span + expressive crescendo/decrescendo long tails (`最后—`) | Long notes shine when paired with dynamic arches & open vowels |

---

## 2. Two Proven Mandopop Archetypes (Choose One per Song)

Never let Verses and Choruses collapse into the same density, sustain count, AND pitch register:

1. **型 A「密主疏副」（Dense Verse -> Spacious Chorus）** — e.g., 《晴天》《十年》
   - **Verse**: `15–22` chars / 4 bars, `0–1` long note `>= 1.0s`, short `0.55–1.0s` mid-phrase breaths (`62%–80%` duty).
   - **Chorus**: Drops to `10–16` chars / 4 bars (`>= 2` fewer chars/4 bars than Verse) and opens into **1–2** sustained `>= 1.0s` open-vowel anchors (`55%–76%` duty).
2. **型 B「疏主阔副」（Spacious Verse -> Elevated & Sustained Chorus）** — e.g., 《突然好想你》 & slow-breathing ballads
   - **Verse**: `11–15` chars / 4 bars with generous `1.1–2.2s` Call-and-Response gaps, keeping **`0–1` long note `>= 1.0s`** (`<= 50%` of verse segments may hold 2 long notes) so the verse remains light and conversational.
   - **Chorus**: Lifts mean pitch by **`>= +1.8` semitones** (or adds sustained `1–2` long hooks + fuller band/tension), creating unmistakable elevation.

---

## 3. Hard Acoustic Guardrails vs. Section-Aware Musical Targets

Enforced programmatically via [`check_phrasing_gate.py`](../scripts/check_phrasing_gate.py):

### A. Hard Acoustic Red Lines (`--strict` exits non-zero)
| Rule Code | Threshold | Why It Exists (Empirical SoulX-Singer Boundary) |
| :--- | :--- | :--- |
| `MIN_NOTE_TOO_SHORT` | Any sung note `< 0.13s` | Sub-130 ms syllables cause phoneme misalignment / dropped consonants |
| `RAPID_FIRE_RUN` | `>= 5` consecutive `< 0.24s` OR `>= 4` consecutive `< 0.20s` | Machine-gun 16th-note walls starve SoulX chest resonance & blur diction (2–3 fast pickup notes in a Verse remain allowed!) |
| `SUFFOCATING_DUTY` | Vocal duty `> 86.0%` | Zero breathing space; triggers "rushed AI recitation" fatigue |
| `NO_BREATH_REST` | Max `<SP>` rest `< 0.45s` in segment | Leaves no room for organic same-voice breath insertion |
| `EXTREME_DENSITY` | `> 26.0` chars/4 bars at `BPM <= 98` | Empirical ballad ceiling before timbre thinning (`troubleshooting-and-qa.md` §1.8) |

### B. Section-Aware Musical Targets (Warnings, Tuned to Song Role)
| Section | Chars / 4 Bars | Vocal Duty | Max Rest Anchor | Long Notes (`>= 1.0s`) | Specific Rule |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Verse (`v*`)** | `11–22` | `52%–80%` | `>= 0.55s` | **`0–1` (preferred)** | `OVER_SUSTAINED_VERSE` warns if `> 50%` of verse segments hold `>= 2` long notes |
| **Pre-Chorus (`pre*`)** | `10–20` | `58%–82%` | `>= 0.50s` | `0–1` | `MISSING_PRE_LIFT` warns if final `pre` trailing rest `< 0.45s` before Chorus |
| **Chorus (`ch*`)** | `10–18` | `55%–78%` | `>= 0.80s` | **`1–2` (sweet spot)** | `0` warns (`CHORUS_NO_LONG_ANCHOR`); `>= 3` warns (`CHORUS_OVER_SUSTAINED`) |
| **Soft Chorus (`ch3_a`)** | `8–16` | `45%–75%` | `>= 0.80s` | `1–2` | Pairs with subtractive arrangement drop (drums/bass exit) |
| **Bridge (`br*`)** | `10–18` | `55%–78%` | `>= 0.80s` | `1–2` | Keep male chest sustains inside comfortable mid-high tessitura (`<= Eb4` sustained) |
| **Outro (`out*`)** | `6–14` | `40%–68%` | `>= 1.00s` | `>= 1` | Let the final line linger (`1.4–2.4s`) into instrument fade-out |

### C. Cross-Section & Singability Rules
- **No Uniform Template (`MONOTONOUS_PHRASING`)**: Warns if `>= 75%` of segments repeat the exact same `>= 2` long-note template while keeping char density spread `<= 3.0` chars/4 bars.
- **Verse/Chorus Contrast (`LOW_VC_CONTRAST`)**: Warns if neither Archetype A (density drop / sustain jump) nor Archetype B (pitch lift / sustain jump) distinguishes Chorus from Verse.
- **Open-Vowel High Long Notes (`CLOSED_VOWEL_HIGH_LONG`)**: Per `lw-mandarin`, warns when a high sustained note (`MIDI >= 64`, `dur >= 1.20s`) lands on a narrow closed Mandarin final (`-i`, `-u`, `-ü`), e.g. `yi`/`shi`/`yu`/`lu` instead of open/resonant finals (`a`/`ao`/`ang`/`ou`/`an`).

---

## 4. Call-and-Response Placement & Gate Usage

1. **Fill Rests Intentionally**: Wherever `max_rest_s >= 1.1s`, assign a clear instrumental reply in `03_render_*_band.py` (e.g., Piano upper-register raindrop motif in Verse rests, Vintage Strat harmonic reply in Chorus rests, Alto Sax call-and-response in Bridge/Turnaround/Outro rests).
2. **Run Right After Stage 2 (Alongside `check_mandarin_tones.py`)**:
   ```bash
   "$ROOT/venvs/soulx/bin/python" \
     "$ROOT/skills/voxcpm-soulx-song/scripts/check_phrasing_gate.py" \
     --target-meta "$SONG_DIR/outputs/02_lead_target_metadata.json" \
     --strict
   ```
