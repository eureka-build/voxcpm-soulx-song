#!/usr/bin/env python3
"""Classic-Mandopop-Calibrated, Section-Aware Phrasing & Breath Gate for SoulX-Singer scores.

Checks `02_lead_target_metadata.json` against:
1. Hard acoustic/singability guardrails (no rapid-fire 16th-note walls, no suffocating duty cycle,
   minimum rest anchor, minimum note duration, extreme density).
2. Section-aware musical phrasing targets calibrated to classic Mandopop ballads
   (Verse / Pre-Chorus / Chorus / Bridge / Outro) plus open-vowel checks on high sustained notes.
3. Song-level cross-section contrast (Archetype A「密主疏副」 vs Archetype B「疏主阔副」)
   and anti-template checks (`OVER_SUSTAINED_VERSE`, `MONOTONOUS_PHRASING`).
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

SECTION_TARGETS: dict[str, dict[str, Any]] = {
    "verse": {
        "chars_range": (11.0, 22.0),
        "duty_range": (52.0, 80.0),
        "min_rest_s": 0.55,
        "long_range": (0, 1),
    },
    "pre": {
        "chars_range": (10.0, 20.0),
        "duty_range": (58.0, 82.0),
        "min_rest_s": 0.50,
        "long_range": (0, 1),
        "min_trailing_rest_s": 0.45,
    },
    "chorus": {
        "chars_range": (10.0, 18.0),
        "duty_range": (55.0, 78.0),
        "min_rest_s": 0.80,
        "long_range": (1, 2),
    },
    "chorus_soft": {
        "chars_range": (8.0, 16.0),
        "duty_range": (45.0, 75.0),
        "min_rest_s": 0.80,
        "long_range": (1, 2),
    },
    "bridge": {
        "chars_range": (10.0, 18.0),
        "duty_range": (55.0, 78.0),
        "min_rest_s": 0.80,
        "long_range": (1, 2),
    },
    "outro": {
        "chars_range": (6.0, 14.0),
        "duty_range": (40.0, 68.0),
        "min_rest_s": 1.00,
        "long_range": (1, 4),
    },
}


def classify_section(index: str) -> str:
    """Map a segment index (e.g. v1_a, pre1, ch1_a, ch3_a, br_a, out_a) to its musical role."""
    idx = index.strip().lower()
    if idx == "ch3_a" or idx.endswith("_soft"):
        return "chorus_soft"
    if idx.startswith("v"):
        return "verse"
    if idx.startswith("pre"):
        return "pre"
    if idx.startswith("ch"):
        return "chorus"
    if idx.startswith("br"):
        return "bridge"
    if idx.startswith("out"):
        return "outro"
    return "other"


def is_closed_mandarin_vowel(phoneme: str) -> bool:
    """Return True for narrow/closed Mandarin finals (-i, -u, -v/-ü) unsuitable for high long belting."""
    tok = phoneme.strip().lower()
    if not tok.startswith("zh_"):
        return False
    syl = re.sub(r"^zh_", "", tok)
    syl = re.sub(r"[1-5]$", "", syl)
    if not syl:
        return False
    if syl in {"i", "u", "v", "yu", "yi", "wu"}:
        return True
    if syl.endswith(("ai", "ei", "ui", "iu", "ou")):
        return False
    return syl.endswith(("i", "u", "v", "ü"))


def _infer_bars(seg: dict[str, Any], seg_dur: float, bpm: float | None) -> float:
    if bpm is not None and bpm > 0:
        return max(0.5, seg_dur / (4.0 * 60.0 / bpm))
    if "bars" in seg and float(seg["bars"]) > 0:
        return float(seg["bars"])
    if 7.0 <= seg_dur <= 15.0:
        return 4.0
    return max(1.0, (seg_dur / 11.0) * 4.0)


def analyze_phrasing(meta: list[dict[str, Any]], bpm: float | None = None) -> dict[str, Any]:
    """Evaluate phrasing density, breathing room, long-note distribution, and cross-section contrast."""
    segments: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    for seg_pos, seg in enumerate(meta):
        seg_idx = str(seg.get("index", f"seg_{seg_pos}"))
        sec_type = classify_section(seg_idx)
        toks = seg.get("text", "").split()
        phs = seg.get("phoneme", "").split()
        pitches = [int(x) for x in seg.get("note_pitch", "").split()]
        durs = [float(x) for x in seg.get("duration", "").split()]

        n = min(len(toks), len(durs), len(pitches))
        seg_dur = sum(durs) if durs else max(0.0, (seg["time"][1] - seg["time"][0]) / 1000.0)
        bars = _infer_bars(seg, seg_dur, bpm)

        sung_durs: list[float] = []
        rest_durs: list[float] = []
        sung_pitches: list[int] = []
        closed_high_long: list[dict[str, Any]] = []

        run_240 = 0
        max_run_240 = 0
        run_200 = 0
        max_run_200 = 0

        # Merge adjacent <SP> items when measuring rest anchors & trailing rest
        cur_rest_block = 0.0
        for i in range(n):
            tok = toks[i]
            dur = durs[i]
            pitch = pitches[i]
            ph = phs[i] if i < len(phs) else ""
            is_sp = tok == "<SP>" or pitch <= 0

            if is_sp:
                cur_rest_block += dur
                run_240 = 0
                run_200 = 0
            else:
                if cur_rest_block > 0.0:
                    rest_durs.append(cur_rest_block)
                    cur_rest_block = 0.0
                sung_durs.append(dur)
                sung_pitches.append(pitch)
                if dur < 0.24:
                    run_240 += 1
                    max_run_240 = max(max_run_240, run_240)
                else:
                    run_240 = 0
                if dur < 0.20:
                    run_200 += 1
                    max_run_200 = max(max_run_200, run_200)
                else:
                    run_200 = 0

                if dur >= 1.20 and pitch >= 64 and is_closed_mandarin_vowel(ph):
                    closed_high_long.append(
                        {"char": tok, "phoneme": ph, "pitch": pitch, "dur_s": round(dur, 3)}
                    )

        trailing_rest_s = cur_rest_block
        if cur_rest_block > 0.0:
            rest_durs.append(cur_rest_block)

        chars = len(sung_durs)
        chars_per_4bar = chars * (4.0 / bars) if bars > 0 else float(chars)
        duty_pct = (sum(sung_durs) / seg_dur * 100.0) if seg_dur > 0 else 0.0
        max_rest_s = max(rest_durs) if rest_durs else 0.0
        min_sung_s = min(sung_durs) if sung_durs else 0.0
        max_sung_s = max(sung_durs) if sung_durs else 0.0
        long_1s = sum(1 for d in sung_durs if d >= 1.0)
        long_075s = sum(1 for d in sung_durs if d >= 0.75)
        mean_pitch = (sum(sung_pitches) / len(sung_pitches)) if sung_pitches else 0.0

        seg_info = {
            "index": seg_idx,
            "sec_type": sec_type,
            "bars": round(bars, 2),
            "seg_dur_s": round(seg_dur, 3),
            "chars": chars,
            "chars_per_4bar": round(chars_per_4bar, 1),
            "duty_pct": round(duty_pct, 1),
            "max_rest_s": round(max_rest_s, 2),
            "trailing_rest_s": round(trailing_rest_s, 2),
            "min_sung_s": round(min_sung_s, 3),
            "max_sung_s": round(max_sung_s, 2),
            "long_notes_1s": long_1s,
            "long_notes_075s": long_075s,
            "max_rapid_run_240ms": max_run_240,
            "max_rapid_run_200ms": max_run_200,
            "mean_pitch": round(mean_pitch, 2),
            "closed_vowel_high_long": closed_high_long,
        }
        segments.append(seg_info)

        # --- 1. Hard Acoustic & Singability Guardrails ---
        if sung_durs and min_sung_s < 0.13:
            errors.append({
                "code": "MIN_NOTE_TOO_SHORT",
                "seg_index": seg_idx,
                "message": f"{seg_idx}: min sung note {min_sung_s:.3f}s < 0.130s (SoulX-Singer phoneme misalignment risk)",
            })
        if max_run_240 >= 5 or max_run_200 >= 4:
            errors.append({
                "code": "RAPID_FIRE_RUN",
                "seg_index": seg_idx,
                "message": (
                    f"{seg_idx}: rapid-fire syllable wall "
                    f"(run<0.24s={max_run_240}, run<0.20s={max_run_200}); SoulX timbre thins & diction blurs"
                ),
            })
        if duty_pct > 86.0:
            errors.append({
                "code": "SUFFOCATING_DUTY",
                "seg_index": seg_idx,
                "message": f"{seg_idx}: vocal duty {duty_pct:.1f}% > 86.0% (no room to breathe)",
            })
        if max_rest_s < 0.45:
            errors.append({
                "code": "NO_BREATH_REST",
                "seg_index": seg_idx,
                "message": f"{seg_idx}: max rest {max_rest_s:.2f}s < 0.45s (no natural breath pause)",
            })
        if (bpm is None or bpm <= 98.0) and chars_per_4bar > 26.0:
            errors.append({
                "code": "EXTREME_DENSITY",
                "seg_index": seg_idx,
                "message": f"{seg_idx}: density {chars_per_4bar:.1f} chars/4-bar > 26.0 in ballad tempo",
            })

        # --- 2. Section-Aware Musical Warnings ---
        for cv in closed_high_long:
            warnings.append({
                "code": "CLOSED_VOWEL_HIGH_LONG",
                "seg_index": seg_idx,
                "message": (
                    f"{seg_idx}: high sustained note on closed vowel {cv['char']!r} ({cv['phoneme']}) "
                    f"at MIDI {cv['pitch']} for {cv['dur_s']:.2f}s — prefer open vowel (a/ao/ang/ou)"
                ),
            })

        targets = SECTION_TARGETS.get(sec_type)
        if not targets:
            continue

        c_lo, c_hi = targets["chars_range"]
        if chars_per_4bar < c_lo or chars_per_4bar > c_hi:
            warnings.append({
                "code": "SECTION_DENSITY_OUT_OF_RANGE",
                "seg_index": seg_idx,
                "message": (
                    f"{seg_idx} ({sec_type}): {chars_per_4bar:.1f} chars/4-bar outside recommended "
                    f"[{c_lo:.0f}, {c_hi:.0f}]"
                ),
            })

        d_lo, d_hi = targets["duty_range"]
        if duty_pct < d_lo or duty_pct > d_hi:
            warnings.append({
                "code": "SECTION_DUTY_OUT_OF_RANGE",
                "seg_index": seg_idx,
                "message": f"{seg_idx} ({sec_type}): duty {duty_pct:.1f}% outside [{d_lo:.0f}%, {d_hi:.0f}%]",
            })

        if max_rest_s < targets["min_rest_s"]:
            warnings.append({
                "code": "SECTION_REST_SHORT",
                "seg_index": seg_idx,
                "message": f"{seg_idx} ({sec_type}): max rest {max_rest_s:.2f}s < {targets['min_rest_s']:.2f}s",
            })

        if sec_type == "pre":
            next_is_pre = (seg_pos + 1 < len(meta)) and (
                classify_section(str(meta[seg_pos + 1].get("index", ""))) == "pre"
            )
            if not next_is_pre and trailing_rest_s < targets["min_trailing_rest_s"]:
                warnings.append({
                    "code": "MISSING_PRE_LIFT",
                    "seg_index": seg_idx,
                    "message": (
                        f"{seg_idx} (pre): trailing rest before chorus is {trailing_rest_s:.2f}s < "
                        f"{targets['min_trailing_rest_s']:.2f}s — add breath lift before chorus entry"
                    ),
                })
            if long_1s > targets["long_range"][1]:
                warnings.append({
                    "code": "OVER_SUSTAINED_PRE",
                    "seg_index": seg_idx,
                    "message": f"{seg_idx} (pre): {long_1s} long notes >=1.0s (recommend <=1 to save climax for Chorus)",
                })
        elif sec_type in ("chorus", "chorus_soft", "bridge"):
            l_lo, l_hi = targets["long_range"]
            if long_1s < l_lo:
                warnings.append({
                    "code": "CHORUS_NO_LONG_ANCHOR",
                    "seg_index": seg_idx,
                    "message": f"{seg_idx} ({sec_type}): 0 sustained notes >=1.0s; add >=1 hook anchor",
                })
            elif long_1s > l_hi:
                warnings.append({
                    "code": "CHORUS_OVER_SUSTAINED",
                    "seg_index": seg_idx,
                    "message": f"{seg_idx} ({sec_type}): {long_1s} long notes >=1.0s (>2 can feel dragged)",
                })
        elif sec_type == "outro":
            if long_1s < 1:
                warnings.append({
                    "code": "OUTRO_NO_LONG_TAIL",
                    "seg_index": seg_idx,
                    "message": f"{seg_idx} (outro): no >=1.0s tail note; let final phrase linger",
                })

    # --- 3. Song-Level Cross-Section Contrast & Anti-Template Checks ---
    archetype = "n/a"
    verses = [s for s in segments if s["sec_type"] == "verse"]
    choruses = [s for s in segments if s["sec_type"] in ("chorus", "chorus_soft")]

    if len(verses) >= 2:
        over_v = sum(1 for v in verses if v["long_notes_1s"] >= 2)
        if over_v / len(verses) > 0.50:
            warnings.append({
                "code": "OVER_SUSTAINED_VERSE",
                "seg_index": "SONG",
                "message": (
                    f"{over_v}/{len(verses)} verse segments have >=2 long notes (>=1.0s); "
                    "verses risk dragging instead of saving sustain for Chorus"
                ),
            })

    if len(segments) >= 4 and verses and choruses:
        avg_v_chars = sum(v["chars_per_4bar"] for v in verses) / len(verses)
        avg_c_chars = sum(c["chars_per_4bar"] for c in choruses) / len(choruses)
        avg_v_long = sum(v["long_notes_1s"] for v in verses) / len(verses)
        avg_c_long = sum(c["long_notes_1s"] for c in choruses) / len(choruses)
        avg_v_pitch = sum(v["mean_pitch"] for v in verses) / len(verses)
        avg_c_pitch = sum(c["mean_pitch"] for c in choruses) / len(choruses)

        arch_a = (avg_v_chars - avg_c_chars >= 2.0) or (avg_c_long - avg_v_long >= 0.4)
        arch_b = (avg_c_pitch - avg_v_pitch >= 1.8) or (avg_c_long > avg_v_long)

        if arch_a and (avg_v_chars - avg_c_chars >= 2.0):
            archetype = "型A·密主疏副 (Dense Verse -> Spacious Chorus)"
        elif arch_a or arch_b:
            archetype = "型B·疏主阔副 (Spacious Verse -> Elevated/Sustained Chorus)"
        else:
            archetype = "低对比度告警 (Low Verse/Chorus Contrast)"
            warnings.append({
                "code": "LOW_VC_CONTRAST",
                "seg_index": "SONG",
                "message": (
                    f"Verse avg ({avg_v_chars:.1f} chars, {avg_v_long:.2f} long, MIDI {avg_v_pitch:.1f}) vs "
                    f"Chorus avg ({avg_c_chars:.1f} chars, {avg_c_long:.2f} long, MIDI {avg_c_pitch:.1f}) "
                    "lack rhythmic/long-note or pitch-register contrast"
                ),
            })

    if len(segments) >= 4:
        long_counts: dict[int, int] = {}
        for s in segments:
            k = s["long_notes_1s"]
            if k >= 2:
                long_counts[k] = long_counts.get(k, 0) + 1
        max_same_ge2 = max(long_counts.values(), default=0)
        non_outro = [s for s in segments if s["sec_type"] != "outro"] or segments
        char_spread = max(s["chars_per_4bar"] for s in non_outro) - min(s["chars_per_4bar"] for s in non_outro)
        if (max_same_ge2 / len(segments)) >= 0.75 and char_spread <= 3.0:
            warnings.append({
                "code": "MONOTONOUS_PHRASING",
                "seg_index": "SONG",
                "message": (
                    f"{max_same_ge2}/{len(segments)} segments repeat identical >=2 long-note template "
                    f"with narrow density spread ({char_spread:.1f} chars/4-bar); vary Verse vs Chorus phrasing"
                ),
            })

    return {
        "bpm": bpm,
        "segment_count": len(segments),
        "archetype": archetype,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "segments": segments,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Section-aware Mandopop phrasing & breath gate.")
    ap.add_argument("--target-meta", required=True, help="Path to 02_lead_target_metadata.json")
    ap.add_argument("--arrangement-json", default="", help="Optional path to 02_arrangement.json (auto-detected if sibling)")
    ap.add_argument("--bpm", type=float, default=0.0, help="Override BPM (otherwise read from 02_arrangement.json)")
    ap.add_argument("--strict", action="store_true", help="Exit 1 if any hard errors are detected")
    ap.add_argument("--json", action="store_true", help="Print JSON report")
    args = ap.parse_args()

    meta_path = Path(args.target_meta)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    bpm: float | None = args.bpm if args.bpm > 0 else None
    if bpm is None:
        arr_path = Path(args.arrangement_json) if args.arrangement_json else (meta_path.parent / "02_arrangement.json")
        if arr_path.exists():
            try:
                arr = json.loads(arr_path.read_text(encoding="utf-8"))
                if float(arr.get("bpm", 0)) > 0:
                    bpm = float(arr["bpm"])
            except Exception:
                pass

    report = analyze_phrasing(meta, bpm=bpm)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        bpm_str = f"{bpm:.1f}" if bpm else "auto"
        print(f"=== MANDOPOP PHRASING & BREATH GATE (v2) ===")
        print(f"Score     : {meta_path} (BPM={bpm_str})")
        print(f"Archetype : {report['archetype']}")
        print(f"Summary   : segments={report['segment_count']} | hard_errors={report['error_count']} | warnings={report['warning_count']}\n")
        print(f"{'Seg':8s} {'Role':11s} {'Chars/4b':8s} {'Duty%':7s} {'MaxRest':8s} {'MinSung':8s} {'Long>=1s':8s} {'Pitch':6s}")
        print("-" * 74)
        for s in report["segments"]:
            print(
                f"{s['index']:8s} {s['sec_type']:11s} {s['chars_per_4bar']:8.1f} "
                f"{s['duty_pct']:6.1f}% {s['max_rest_s']:7.2f}s {s['min_sung_s']:7.3f}s "
                f"{s['long_notes_1s']:8d} {s['mean_pitch']:6.1f}"
            )
        if report["errors"]:
            print("\nHARD ERRORS:")
            for e in report["errors"]:
                print(f"  [ERROR {e['code']}] {e['message']}")
        if report["warnings"]:
            print("\nMUSICAL WARNINGS:")
            for w in report["warnings"]:
                print(f"  [WARN  {w['code']}] {w['message']}")

    if args.strict and report["error_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
