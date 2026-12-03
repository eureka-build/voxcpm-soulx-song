#!/usr/bin/env python3
"""Mandarin tone-vs-melody conflict detector (`lw-tone-check` / 倒字检测器) for SoulX-Singer scores.

Implements the `lw-tone-check` §2 & §4 incoming-interval model on `02_lead_target_metadata.json`:
- Extracts Mandarin tone digits (`1..5`) from `zh_<pinyin><tone>` phonemes.
- Computes incoming melodic interval `incoming = note_pitch[i] - note_pitch[i-1]` within phrases
  (resetting across `<SP>` rests).
- Flags conflicts:
  * Tone 2 (阳平, 35 rising) entered downward (`incoming < 0`)
  * Tone 3/4 (上/去声, 21/51 falling) entered upward (`incoming > 0`)
  * Tone 1 (阴平, 55 flat) or Tone 5 (轻声) entered by leap (`|incoming| >= 3 st`)
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

TONE_NAMES = {
    1: "阴平(平55)",
    2: "阳平(升35)",
    3: "上声(降21)",
    4: "去声(降51)",
    5: "轻声(平~3)",
}


def extract_tone(phoneme_tok: str) -> int | None:
    if not phoneme_tok.startswith("zh_"):
        return None
    m = re.search(r"([1-5])$", phoneme_tok)
    return int(m.group(1)) if m else None


def score_tone_conflict(tone: int, incoming: int) -> tuple[float, str] | None:
    """Return `(risk_score, reason)` or `None` using lw-tone-check §4 rules."""
    mag = min(abs(incoming), 12) / 12.0
    if tone == 2 and incoming < 0:
        return mag, f"阳平升调被下行进入 ({incoming:+d} st)"
    if tone in (3, 4) and incoming > 0:
        name = "上声" if tone == 3 else "去声"
        return mag, f"{name}降调被上行进入 ({incoming:+d} st)"
    if tone == 1 and abs(incoming) >= 3:
        return mag * 0.8, f"阴平平调遇大跳 ({incoming:+d} st)"
    if tone == 5 and abs(incoming) >= 3:
        return mag * 0.4, f"轻声遇大跳 ({incoming:+d} st)"
    return None


def analyze_metadata(meta: list[dict[str, Any]], min_risk: float = 0.08) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    total_pairs = 0

    for seg in meta:
        seg_idx = seg.get("index", "")
        toks = seg.get("text", "").split()
        phs = seg.get("phoneme", "").split()
        pitches = [int(x) for x in seg.get("note_pitch", "").split()]
        durs = [float(x) for x in seg.get("duration", "").split()]

        voiced_pitches = [p for p in pitches if p > 0]
        seg_peak = max(voiced_pitches) if voiced_pitches else 0

        # Split into phrases by <SP> / pitch == 0 to display readable lyric context
        phrase_chars: list[str] = []
        phrase_indices: list[int] = []
        for i in range(len(pitches) + 1):
            at_end = i == len(pitches)
            is_sp = at_end or pitches[i] <= 0 or (i < len(toks) and toks[i] == "<SP>")
            if not is_sp:
                phrase_chars.append(toks[i] if i < len(toks) else "")
                phrase_indices.append(i)
                continue
            if not phrase_indices:
                continue

            phrase_str = "".join(phrase_chars)
            for pos_in_phrase, note_i in enumerate(phrase_indices):
                if pos_in_phrase == 0:
                    continue
                total_pairs += 1
                prev_i = phrase_indices[pos_in_phrase - 1]
                tone = extract_tone(phs[note_i] if note_i < len(phs) else "")
                if tone is None:
                    continue
                incoming = pitches[note_i] - pitches[prev_i]
                res = score_tone_conflict(tone, incoming)
                if res is None:
                    continue
                risk, reason = res
                if risk < min_risk:
                    continue

                dur = durs[note_i] if note_i < len(durs) else 0.0
                pitch = pitches[note_i]
                tags: list[str] = []
                if abs(incoming) >= 5:
                    tags.append("LEAP>=5st")
                if pitch == seg_peak and seg_peak > 0:
                    tags.append("SEG_PEAK")
                if dur >= 0.45:
                    tags.append(f"LONG({dur:.2f}s)")

                is_high = abs(incoming) >= 3 and (tone in (2, 3, 4) or abs(incoming) >= 5)
                severity = "HIGH" if is_high else "MEDIUM"
                findings.append(
                    {
                        "seg_index": seg_idx,
                        "phrase": phrase_str,
                        "char": toks[note_i] if note_i < len(toks) else "",
                        "prev_char": toks[prev_i] if prev_i < len(toks) else "",
                        "tone": tone,
                        "tone_label": TONE_NAMES.get(tone, str(tone)),
                        "incoming_st": incoming,
                        "pitch": pitch,
                        "dur": round(dur, 3),
                        "risk": round(risk, 2),
                        "severity": severity,
                        "tags": tags,
                        "reason": reason,
                    }
                )
            phrase_chars, phrase_indices = [], []

    findings.sort(key=lambda x: (-x["risk"], x["severity"] != "HIGH", x["seg_index"]))
    high_cnt = sum(1 for f in findings if f["severity"] == "HIGH")
    med_cnt = len(findings) - high_cnt
    rate_pct = (100.0 * len(findings) / total_pairs) if total_pairs else 0.0
    high_rate_pct = (100.0 * high_cnt / total_pairs) if total_pairs else 0.0
    return {
        "total_adjacent_pairs": total_pairs,
        "flagged_count": len(findings),
        "high_count": high_cnt,
        "medium_count": med_cnt,
        "flagged_rate_pct": round(rate_pct, 2),
        "high_rate_pct": round(high_rate_pct, 2),
        "findings": findings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check Mandarin lyrics-vs-melody dao-zi risks (lw-tone-check model).")
    parser.add_argument("--target-meta", required=True, help="Path to 02_lead_target_metadata.json")
    parser.add_argument("--min-risk", type=float, default=0.08, help="Minimum risk threshold (default 0.08)")
    parser.add_argument("--high-only", action="store_true", help="Only print HIGH severity findings")
    parser.add_argument("--json-out", default=None, help="Optional JSON report path")
    args = parser.parse_args()

    meta = json.loads(Path(args.target_meta).read_text(encoding="utf-8"))
    report = analyze_metadata(meta, min_risk=args.min_risk)

    print("=== MANDARIN TONE CHECK (lw-tone-check incoming-interval model) ===")
    print(f"Score       : {args.target_meta}")
    print(
        f"Adjacent Pairs: {report['total_adjacent_pairs']} | "
        f"High-Risk (>=3st): {report['high_count']} ({report['high_rate_pct']:.1f}%) | "
        f"Medium (1-2st): {report['medium_count']} | Total Flagged: {report['flagged_count']} ({report['flagged_rate_pct']:.1f}%)"
    )

    shown = [f for f in report["findings"] if (not args.high_only or f["severity"] == "HIGH")]
    print(f"\nTop Flagged Syllables (showing {min(len(shown), 30)} of {len(shown)}):")
    for f in shown[:30]:
        tag_s = f" [{','.join(f['tags'])}]" if f["tags"] else ""
        print(
            f"  [{f['severity']:6s} r={f['risk']:.2f}] {f['seg_index']:7s} | "
            f"{f['prev_char']}->{f['char']} in \"{f['phrase']}\" | "
            f"{f['tone_label']} {f['reason']} (MIDI={f['pitch']}, {f['dur']:.2f}s){tag_s}"
        )

    print("\nNote (lw-tone-check §5): Flagged items are highlighting risks, not automatic verdicts.")
    print("Read high-risk phrases aloud; fix awkward multi-sense words (换字/改词序/微调跳进) and mark idioms/long-notes as confirmed.")

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
