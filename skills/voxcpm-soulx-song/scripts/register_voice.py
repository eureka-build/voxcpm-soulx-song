#!/usr/bin/env python3
"""Validate, rename, archive, and index a newly generated voice into `<workspace>/voice_bank/`."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pyworld as pw
import soundfile as sf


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


def render_readme(voices: list[dict], generated_at: str, bank_dir: Path) -> str:
    md_lines = [
        "# Voice Bank（VoxCPM2 + SoulX-Singer 音色库）",
        "",
        f"归档时间：`{generated_at}`｜存放路径：`{bank_dir}`",
        "",
        "所有音色均已包含 3 个标准文件，可直接供后续任何新歌调用：",
        "- `voice_aligned.wav`：24 kHz 单声道裁剪对齐参考音频（与 `voice_metadata.json` 严格逐帧对齐）",
        "- `voice_metadata.json`：SoulX-Singer 推理所需 `--prompt_metadata_path`",
        "- `voice_raw.wav`：VoxCPM2 原始高质量生成音频归档",
        "",
        "## 音色总览表",
        "| Voice ID | 中文名 | 语言 | 性别 | 中位基频 F0 | 时长 | 种子 | 适用场景 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for v in voices:
        seed_s = f"`{v['seed']}`" if v.get("seed") is not None else "—"
        md_lines.append(
            f"| `{v['id']}` | {v['label_zh']} | {v['language']} | {v['gender']} | `{v['f0_median_hz']} Hz` | `{v['duration_sec']}s` | {seed_s} | {v['best_for']} |"
        )
    md_lines.extend([
        "",
        "## 快速调用方式",
        "```bash",
        "# 查看全部可用音色",
        "bash \"${VOXCPM_SOULX_ROOT:-$PWD}/skills/voxcpm-soulx-song/scripts/init_song_project.sh\" --list-voices",
        "",
        "# 新建歌曲工程并自动挂载指定主唱/和声音色",
        "bash \"${VOXCPM_SOULX_ROOT:-$PWD}/skills/voxcpm-soulx-song/scripts/init_song_project.sh\" my_new_song \\",
        "  --lead-voice zh_male_campus_boy_tender_153Hz \\",
        "  --harmony-voice zh_female_folk_bright_283Hz",
        "```",
        "",
    ])
    return "\n".join(md_lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Archive and register a voice into workspace voice_bank.")
    parser.add_argument("--root", default=str(default_workspace_root()))
    parser.add_argument("--aligned-wav", required=True)
    parser.add_argument("--metadata-json", required=True)
    parser.add_argument("--raw-wav", default=None)
    parser.add_argument("--language", required=True, choices=["Mandarin", "English"])
    parser.add_argument("--gender", required=True, choices=["male", "female"])
    parser.add_argument("--style-slug", required=True, help="Snake-case descriptor, e.g. campus_boy_tender")
    parser.add_argument("--id", dest="voice_id", default=None, help="Optional explicit Voice ID override")
    parser.add_argument("--label-zh", required=True)
    parser.add_argument("--prompt-style", default="")
    parser.add_argument("--best-for", default="")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--source-song", default="")
    args = parser.parse_args()

    root = Path(args.root)
    bank = root / "voice_bank"
    bank.mkdir(parents=True, exist_ok=True)

    src_aligned = Path(args.aligned_wav)
    src_meta = Path(args.metadata_json)
    src_raw = Path(args.raw_wav) if args.raw_wav else src_aligned
    for p in (src_aligned, src_meta, src_raw):
        if not p.exists():
            raise FileNotFoundError(f"Missing voice file: {p}")

    # Validate audio & compute median F0
    y, sr = sf.read(src_aligned)
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != 24000 or not np.all(np.isfinite(y)) or len(y) == 0:
        raise ValueError(f"Invalid aligned WAV (expect 24 kHz finite): {src_aligned}")
    f0, _ = pw.harvest(y.astype(np.float64), sr)
    vf = f0[f0 > 0]
    if len(vf) == 0:
        raise ValueError(f"No voiced F0 frames detected in {src_aligned}")
    f0_med = round(float(np.median(vf)), 1)
    dur_s = round(len(y) / sr, 2)

    # Validate phonemes against phone_set.json
    phoneset_path = root / "repos/SoulX-Singer/soulxsinger/utils/phoneme/phone_set.json"
    valid_phones = set(json.loads(phoneset_path.read_text(encoding="utf-8")))
    meta = json.loads(src_meta.read_text(encoding="utf-8"))
    bad = [b for seg in meta for b in check_phones(seg.get("phoneme", ""), valid_phones)]
    if bad:
        raise ValueError(f"Invalid phonemes in {src_meta}: {bad}")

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

    entry = {
        "id": voice_id,
        "label_zh": args.label_zh,
        "language": args.language,
        "gender": args.gender,
        "f0_median_hz": f0_med,
        "duration_sec": dur_s,
        "seed": args.seed,
        "prompt_style": args.prompt_style,
        "best_for": args.best_for,
        "source_song": args.source_song,
        "aligned_wav": str(dst_aligned),
        "metadata_json": str(dst_meta),
        "raw_wav": str(dst_raw),
    }

    cat_path = bank / "catalog.json"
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

    now_iso = datetime.now().isoformat(timespec="seconds")
    now_hm = datetime.now().strftime("%Y-%m-%d %H:%M")
    cat_path.write_text(
        json.dumps({"generatedAt": now_iso, "count": len(voices), "voices": voices}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (bank / "README.md").write_text(render_readme(voices, now_hm, bank), encoding="utf-8")
    print(f"[voice-bank] Registered '{voice_id}' ({f0_med} Hz, {dur_s}s) -> {vdir} (total={len(voices)})")


if __name__ == "__main__":
    main()
