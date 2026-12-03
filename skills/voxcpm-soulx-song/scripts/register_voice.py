#!/usr/bin/env python3
"""Validate, health-audit, extract real breath samples, rename, archive, and index voices in `voice_bank/`."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pyworld as pw
import soundfile as sf
from scipy.signal import butter, sosfiltfilt


def default_workspace_root() -> Path:
    env_root = os.environ.get("VOXCPM_SOULX_ROOT") or os.environ.get("ROOT")
    if env_root:
        return Path(env_root)
    candidate = Path(__file__).resolve().parents[3]
    if any((candidate / d).exists() for d in ("venvs", "voice_bank", "bin")):
        return candidate
    ssd_default = Path("/Volumes/SSD/VoxCPM-SoulX-Song")
    if ssd_default.exists():
        return ssd_default
    return candidate


def check_phones(phoneme_str: str, valid_phones: set[str]) -> list[str]:
    bad: list[str] = []
    for tok in phoneme_str.split():
        if tok in valid_phones:
            continue
        if "_" in tok and "-" in tok:
            pref, rest = tok.split("_", 1)
            for sub in rest.split("-"):
                cand = f"{pref}_{sub}"
                if cand not in valid_phones:
                    bad.append(cand)
        else:
            bad.append(tok)
    return bad


def audit_voice_health(y: np.ndarray, sr: int, meta: list[dict], gender: str) -> dict[str, Any]:
    """Audit reference prompt pitch floor and fundamental energy share to prevent SoulX-Singer gender collapse."""
    pitches = [int(p) for seg in meta for p in seg.get("note_pitch", "").split() if int(p) > 0]
    min_note_pitch = min(pitches) if pitches else 0

    arr = y.astype(np.float64)
    S = np.abs(np.fft.rfft(arr)) ** 2
    freqs = np.fft.rfftfreq(len(arr), d=1.0 / sr)
    e_ref = float(np.sum(S[(freqs >= 80.0) & (freqs <= 1000.0)]) + 1e-18)

    if gender == "male":
        band = (80.0, 200.0)
        min_pitch_thresh = 40
        fund_pct_thresh = 65.0
    else:
        band = (150.0, 400.0)
        min_pitch_thresh = 50
        fund_pct_thresh = 50.0

    fund_energy_pct = round(100.0 * float(np.sum(S[(freqs >= band[0]) & (freqs <= band[1])])) / e_ref, 1)

    warnings: list[str] = []
    if min_note_pitch < min_pitch_thresh:
        warnings.append(
            f"min(note_pitch)={min_note_pitch} < {min_pitch_thresh} (low vocal-fry/gasp drops risk SoulX-Singer high-note collapse)"
        )
    if fund_energy_pct < fund_pct_thresh:
        warnings.append(
            f"{int(band[0])}-{int(band[1])} Hz fundamental share={fund_energy_pct:.1f}% < {fund_pct_thresh:.1f}% "
            f"(weak chest/core support risks gender/timbre drift on high notes)"
        )

    return {
        "passed": len(warnings) == 0,
        "gender": gender,
        "min_note_pitch": min_note_pitch,
        "min_pitch_threshold": min_pitch_thresh,
        "fund_band_hz": [int(band[0]), int(band[1])],
        "fund_energy_pct": fund_energy_pct,
        "fund_pct_threshold": fund_pct_thresh,
        "warnings": warnings,
    }


def extract_breath_samples(
    y: np.ndarray,
    sr: int,
    meta: list[dict],
    out_dir: Path | None,
    max_samples: int = 3,
) -> list[str]:
    """Extract clean natural pre-phrase breath clips from `<SP>` pauses in the reference audio."""
    arr = y.astype(np.float64)
    v_rms = float(np.sqrt(np.mean(arr ** 2)) + 1e-12)
    win_n = int(round(0.160 * sr))
    hop_n = int(round(0.020 * sr))
    pre_margin = int(round(0.025 * sr))
    post_margin = int(round(0.015 * sr))

    candidates: list[tuple[float, int, int, float]] = []

    for seg in meta:
        t0_seg = float(seg.get("time", [0, 0])[0]) / 1000.0
        toks = seg.get("text", "").split()
        durs = [float(x) for x in seg.get("duration", "").split()]
        cur = t0_seg
        for tok, dur in zip(toks, durs):
            if tok == "<SP>" and dur >= 0.14:
                a0 = max(0, int(round(cur * sr)))
                b0 = min(len(arr), int(round((cur + dur) * sr)))
                if dur < 0.20:
                    w_len = min(win_n, max(int(0.12 * sr), b0 - a0 - int(0.02 * sr)))
                    if w_len < int(0.11 * sr):
                        cur += dur
                        continue
                    mid = (a0 + b0) // 2
                    wa = max(a0, mid - w_len // 2)
                    wb = min(b0, wa + w_len)
                    starts = [wa]
                    cur_win = wb - wa
                else:
                    sa = min(b0, a0 + pre_margin)
                    sb = max(sa, b0 - post_margin)
                    if sb - sa < win_n:
                        cur += dur
                        continue
                    starts = list(range(sa, sb - win_n + 1, hop_n))
                    cur_win = win_n

                for wa in starts:
                    wb = wa + cur_win
                    sl = arr[wa:wb]
                    w_rms = float(np.sqrt(np.mean(sl ** 2)) + 1e-12)
                    rel_db = float(20.0 * np.log10(w_rms / v_rms))
                    if not (-48.0 <= rel_db <= -14.0):
                        continue
                    S = np.abs(np.fft.rfft(sl)) ** 2
                    freqs = np.fft.rfftfreq(len(sl), d=1.0 / sr)
                    tot_8k = float(np.sum(S[(freqs >= 80.0) & (freqs <= 8000.0)]) + 1e-18)
                    breath_share = float(np.sum(S[(freqs >= 700.0) & (freqs <= 5500.0)])) / tot_8k
                    voiced_bleed = float(np.sum(S[(freqs >= 80.0) & (freqs <= 350.0)])) / tot_8k
                    if breath_share < 0.35 or voiced_bleed >= 0.45:
                        continue
                    score = breath_share * 2.0 - voiced_bleed * 1.5 - abs(rel_db + 28.0) * 0.02
                    candidates.append((score, wa, wb, rel_db))
            cur += dur

    candidates.sort(key=lambda x: x[0], reverse=True)
    chosen: list[tuple[float, int, int, float]] = []
    min_gap = int(round(0.25 * sr))
    for cand in candidates:
        _, wa, wb, _ = cand
        if any(not (wb + min_gap <= c_a or wa >= c_b + min_gap) for _, c_a, c_b, _ in chosen):
            continue
        chosen.append(cand)
        if len(chosen) >= max_samples:
            break

    saved_paths: list[str] = []
    if out_dir is None or not chosen:
        return [f"candidate_{i:02d}@{wa/sr:.2f}s({rel_db:+.1f}dB)" for i, (_, wa, _, rel_db) in enumerate(chosen)]

    out_dir.mkdir(parents=True, exist_ok=True)
    for old_wav in out_dir.glob("breath_*.wav"):
        old_wav.unlink(missing_ok=True)

    sos_hp = butter(2, 220.0, btype="highpass", fs=sr, output="sos")
    fade_in = int(round(0.015 * sr))
    fade_out = int(round(0.020 * sr))

    for i, (_sc, wa, wb, _rel) in enumerate(chosen):
        clip = sosfiltfilt(sos_hp, arr[wa:wb]).astype(np.float64)
        if len(clip) > fade_in + fade_out + 4:
            clip[:fade_in] *= 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, fade_in)))
            clip[-fade_out:] *= 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, fade_out)))
        c_rms = float(np.sqrt(np.mean(clip ** 2)) + 1e-12)
        clip = clip * (0.05 / c_rms)
        pk = float(np.max(np.abs(clip)))
        if pk > 0.50:
            clip *= 0.50 / pk
        out_p = out_dir / f"breath_{i:02d}.wav"
        sf.write(out_p, clip.astype(np.float32), sr)
        saved_paths.append(str(out_p))

    return saved_paths


def render_readme(voices: list[dict], generated_at: str, bank_dir: Path) -> str:
    md_lines = [
        "# Voice Bank（VoxCPM2 + SoulX-Singer 音色库）",
        "",
        f"归档时间：`{generated_at}`｜存放路径：`{bank_dir}`",
        "",
        "所有音色均包含标准对齐文件与体检指标，可直接供后续任何新歌调用：",
        "- `voice_aligned.wav`：24 kHz 单声道裁剪对齐参考音频（与 `voice_metadata.json` 严格逐帧对齐）",
        "- `voice_metadata.json`：SoulX-Singer 推理所需 `--prompt_metadata_path`",
        "- `voice_raw.wav`：VoxCPM2 原始高质量生成音频归档",
        "- `breaths/breath_*.wav`：从原音色参考提取的真实轻吸气切片（供 `vocal_humanizer.py` 使用）",
        "",
        "## 音色总览表",
        "| Voice ID | 中文名 | 语言 | 性别 | 中位基频 F0 | 体检 (min_p / 基频%) | 真实吸气 | 时长 | 适用场景 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for v in voices:
        min_p = v.get("min_note_pitch")
        fpct = v.get("fund_energy_pct")
        if min_p is not None and fpct is not None:
            status = "PASS" if v.get("health_passed", True) else "WARN"
            health_s = f"`{status}` ({min_p} / {fpct:.1f}%)"
        else:
            health_s = "—"
        b_cnt = v.get("breath_count", 0)
        b_s = f"`{b_cnt}` clips" if b_cnt else "—"
        md_lines.append(
            f"| `{v['id']}` | {v['label_zh']} | {v['language']} | {v['gender']} | `{v['f0_median_hz']} Hz` | {health_s} | {b_s} | `{v['duration_sec']}s` | {v['best_for']} |"
        )
    md_lines.extend([
        "",
        "## 快速调用方式",
        "```bash",
        "# 查看全部可用音色",
        "bash \"${VOXCPM_SOULX_ROOT:-$PWD}/skills/voxcpm-soulx-song/scripts/init_song_project.sh\" --list-voices",
        "",
        "# 新建歌曲工程并自动挂载指定主唱/和声音色（含真实吸气采样）",
        "bash \"${VOXCPM_SOULX_ROOT:-$PWD}/skills/voxcpm-soulx-song/scripts/init_song_project.sh\" my_new_song \\",
        "  --lead-voice zh_male_campus_boy_tender_153Hz \\",
        "  --harmony-voice zh_female_folk_bright_283Hz",
        "```",
        "",
    ])
    return "\n".join(md_lines)


def _save_catalog(bank: Path, voices: list[dict]) -> None:
    now_iso = datetime.now().isoformat(timespec="seconds")
    now_hm = datetime.now().strftime("%Y-%m-%d %H:%M")
    (bank / "catalog.json").write_text(
        json.dumps({"generatedAt": now_iso, "count": len(voices), "voices": voices}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (bank / "README.md").write_text(render_readme(voices, now_hm, bank), encoding="utf-8")


def _load_and_validate_wav(wav_path: Path) -> tuple[np.ndarray, int]:
    y, sr = sf.read(wav_path)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != 24000 or not np.all(np.isfinite(y)) or len(y) == 0:
        raise ValueError(f"Invalid aligned WAV (expect 24 kHz finite): {wav_path}")
    return y, sr


def main() -> None:
    parser = argparse.ArgumentParser(description="Health-audit, extract breaths, and archive a voice into voice_bank.")
    parser.add_argument("--root", default=str(default_workspace_root()))
    parser.add_argument("--aligned-wav", default=None)
    parser.add_argument("--metadata-json", default=None)
    parser.add_argument("--raw-wav", default=None)
    parser.add_argument("--language", default=None, choices=["Mandarin", "English"])
    parser.add_argument("--gender", default=None, choices=["male", "female"])
    parser.add_argument("--style-slug", default=None, help="Snake-case descriptor, e.g. campus_boy_tender")
    parser.add_argument("--id", dest="voice_id", default=None, help="Optional explicit Voice ID override")
    parser.add_argument("--label-zh", default=None)
    parser.add_argument("--prompt-style", default="")
    parser.add_argument("--best-for", default="")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--source-song", default="")
    parser.add_argument("--allow-risky", action="store_true", help="Archive voice even if anti-gender-collapse health audit warns")
    parser.add_argument("--audit-only", action="store_true", help="Run voice health audit & breath preview without archiving")
    parser.add_argument("--backfill-breaths", default=None, metavar="VOICE_ID", help="Extract breath clips & update health audit for an existing archived voice")
    args = parser.parse_args()

    root = Path(args.root)
    bank = root / "voice_bank"
    cat_path = bank / "catalog.json"

    if args.backfill_breaths:
        vid = args.backfill_breaths
        vdir = bank / vid
        wav_p = vdir / "voice_aligned.wav"
        meta_p = vdir / "voice_metadata.json"
        if not wav_p.exists() or not meta_p.exists():
            raise FileNotFoundError(f"Archived voice not found in {vdir}")
        y, sr = _load_and_validate_wav(wav_p)
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        cat = json.loads(cat_path.read_text(encoding="utf-8")) if cat_path.exists() else {"voices": []}
        voices = cat.get("voices", [])
        entry = next((v for v in voices if v.get("id") == vid), None)
        gender = args.gender or (entry.get("gender") if entry else "male")
        health = audit_voice_health(y, sr, meta, gender)
        breaths = extract_breath_samples(y, sr, meta, vdir / "breaths", max_samples=3)
        if entry is not None:
            entry["min_note_pitch"] = health["min_note_pitch"]
            entry["fund_energy_pct"] = health["fund_energy_pct"]
            entry["health_passed"] = health["passed"]
            entry["health_warnings"] = health["warnings"]
            entry["breath_count"] = len(breaths)
            entry["breaths_dir"] = str(vdir / "breaths")
            _save_catalog(bank, voices)
        print(
            f"[voice-bank] Backfilled '{vid}': health={'PASS' if health['passed'] else 'WARN'} "
            f"(min_p={health['min_note_pitch']}, fund={health['fund_energy_pct']:.1f}%), "
            f"breaths={len(breaths)} -> {vdir / 'breaths'}"
        )
        for w in health["warnings"]:
            print(f"  [WARN] {w}")
        return

    if args.audit_only:
        if not args.aligned_wav or not args.metadata_json or not args.gender:
            parser.error("--audit-only requires --aligned-wav, --metadata-json, and --gender")
        y, sr = _load_and_validate_wav(Path(args.aligned_wav))
        meta = json.loads(Path(args.metadata_json).read_text(encoding="utf-8"))
        health = audit_voice_health(y, sr, meta, args.gender)
        preview = extract_breath_samples(y, sr, meta, None, max_samples=3)
        print(
            f"=== VOICE HEALTH AUDIT ({args.gender}) ===\n"
            f"File          : {args.aligned_wav}\n"
            f"min_note_pitch: {health['min_note_pitch']} (threshold >= {health['min_pitch_threshold']})\n"
            f"Fund Energy % : {health['fund_energy_pct']:.1f}% in {health['fund_band_hz'][0]}-{health['fund_band_hz'][1]} Hz "
            f"(threshold >= {health['fund_pct_threshold']:.1f}%)\n"
            f"Breath Clips  : {len(preview)} detected ({', '.join(preview) if preview else 'none'})\n"
            f"Verdict       : {'PASS' if health['passed'] else 'FAIL (GENDER/TIMBRE COLLAPSE RISK)'}"
        )
        for w in health["warnings"]:
            print(f"  [ALERT] {w}")
        sys.exit(0 if health["passed"] else 2)

    missing = [k for k in ("aligned_wav", "metadata_json", "language", "gender", "style_slug", "label_zh") if not getattr(args, k)]
    if missing:
        parser.error(f"Missing required arguments for registration: {', '.join('--' + m.replace('_', '-') for m in missing)}")

    bank.mkdir(parents=True, exist_ok=True)
    src_aligned = Path(args.aligned_wav)
    src_meta = Path(args.metadata_json)
    src_raw = Path(args.raw_wav) if args.raw_wav else src_aligned
    for p in (src_aligned, src_meta, src_raw):
        if not p.exists():
            raise FileNotFoundError(f"Missing voice file: {p}")

    y, sr = _load_and_validate_wav(src_aligned)
    f0, _ = pw.harvest(y.astype(np.float64), sr)
    vf = f0[f0 > 0]
    if len(vf) == 0:
        raise ValueError(f"No voiced F0 frames detected in {src_aligned}")
    f0_med = round(float(np.median(vf)), 1)
    dur_s = round(len(y) / sr, 2)

    phoneset_path = root / "repos/SoulX-Singer/soulxsinger/utils/phoneme/phone_set.json"
    valid_phones = set(json.loads(phoneset_path.read_text(encoding="utf-8")))
    meta = json.loads(src_meta.read_text(encoding="utf-8"))
    bad = [b for seg in meta for b in check_phones(seg.get("phoneme", ""), valid_phones)]
    if bad:
        raise ValueError(f"Invalid phonemes in {src_meta}: {bad}")

    health = audit_voice_health(y, sr, meta, args.gender)
    if not health["passed"]:
        print("[voice-bank] HEALTH AUDIT FAILED (anti-gender-collapse check):")
        for w in health["warnings"]:
            print(f"  [ALERT] {w}")
        if not args.allow_risky:
            print("[voice-bank] Blocked archiving. Regenerate a steadier chest prompt, or pass --allow-risky to archive anyway.", file=sys.stderr)
            sys.exit(2)
        print("[voice-bank] Proceeding due to --allow-risky.")

    slug = re.sub(r"[^a-z0-9_]+", "_", args.style_slug.strip().lower()).strip("_")
    lang_code = "zh" if args.language == "Mandarin" else "en"
    voice_id = args.voice_id or f"{lang_code}_{args.gender}_{slug}_{int(round(f0_med))}Hz"

    vdir = bank / voice_id
    vdir.mkdir(parents=True, exist_ok=True)
    dst_aligned = vdir / "voice_aligned.wav"
    dst_meta = vdir / "voice_metadata.json"
    dst_raw = vdir / "voice_raw.wav"

    if src_aligned.resolve() != dst_aligned.resolve():
        shutil.copy2(src_aligned, dst_aligned)
    if src_meta.resolve() != dst_meta.resolve():
        shutil.copy2(src_meta, dst_meta)
    if src_raw.resolve() != dst_raw.resolve():
        shutil.copy2(src_raw, dst_raw)

    breaths = extract_breath_samples(y, sr, meta, vdir / "breaths", max_samples=3)

    entry = {
        "id": voice_id,
        "label_zh": args.label_zh,
        "language": args.language,
        "gender": args.gender,
        "f0_median_hz": f0_med,
        "duration_sec": dur_s,
        "min_note_pitch": health["min_note_pitch"],
        "fund_energy_pct": health["fund_energy_pct"],
        "health_passed": health["passed"],
        "health_warnings": health["warnings"],
        "breath_count": len(breaths),
        "breaths_dir": str(vdir / "breaths"),
        "seed": args.seed,
        "prompt_style": args.prompt_style,
        "best_for": args.best_for,
        "source_song": args.source_song,
        "aligned_wav": str(dst_aligned),
        "metadata_json": str(dst_meta),
        "raw_wav": str(dst_raw),
    }

    if cat_path.exists():
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        voices = cat.get("voices", [])
    else:
        voices = []

    idx = next((i for i, v in enumerate(voices) if v.get("id") == voice_id), None)
    if idx is not None:
        voices[idx] = entry
    else:
        voices.append(entry)

    _save_catalog(bank, voices)
    print(
        f"[voice-bank] Registered '{voice_id}' ({f0_med} Hz, {dur_s}s, min_p={health['min_note_pitch']}, "
        f"fund={health['fund_energy_pct']:.1f}%, breaths={len(breaths)}) -> {vdir} (total={len(voices)})"
    )


if __name__ == "__main__":
    main()
