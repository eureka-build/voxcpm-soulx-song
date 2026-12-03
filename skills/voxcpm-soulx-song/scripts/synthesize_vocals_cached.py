#!/usr/bin/env python3
"""Segment-level SHA-256 cached SoulX-Singer inference with F0 MAE reroll, dual-emotion prompts,
expressive `--control melody` support, and optional post-synthesis vocal humanization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import subprocess
import time
from pathlib import Path

import numpy as np
import pyworld as pw
import soundfile as sf

# Ensure sibling scripts (vocal_humanizer.py) can be imported regardless of cwd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vocal_humanizer as vh

SR = 24000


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


def hz_to_midi(hz: np.ndarray) -> np.ndarray:
    return 69.0 + 12.0 * np.log2(hz / 440.0)


def eval_segment_mae(seg_y: np.ndarray, seg: dict, sr: int = SR) -> float:
    durs = [float(x) for x in seg["duration"].split()]
    pitches = [int(x) for x in seg["note_pitch"].split()]
    seg_f0, _ = pw.harvest(seg_y.astype(np.float64), sr, frame_period=10.0)
    errs, cur = [], 0.0
    for d, p in zip(durs, pitches):
        if p > 0 and d > 0.08:
            a = int(((cur + 0.2 * d) * 1000.0) / 10.0)
            b = min(max(a + 1, int(((cur + 0.8 * d) * 1000.0) / 10.0)), len(seg_f0))
            if a < len(seg_f0):
                vf = seg_f0[a:b]
                vf = vf[vf > 0]
                if len(vf) > 0:
                    errs.append(abs(float(np.median(hz_to_midi(vf))) - p))
        cur += d
    return float(np.mean(errs)) if errs else 0.0


def seg_cache_key(prompt_wav_sha: str, prompt_meta: list[dict], seg: dict, control: str) -> str:
    payload = {
        "prompt_wav_sha256": prompt_wav_sha,
        "prompt_text": prompt_meta[0].get("text", ""),
        "prompt_phoneme": prompt_meta[0].get("phoneme", ""),
        "phoneme": seg.get("phoneme", ""),
        "note_pitch": seg.get("note_pitch", ""),
        "duration": seg.get("duration", ""),
        "note_type": seg.get("note_type", ""),
        "control": control,
        "pitch_shift": 0,
    }
    if control == "melody":
        payload["f0_sha256"] = hashlib.sha256(seg.get("f0", "").encode("utf-8")).hexdigest()[:16]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def run_cli_batch(
    root: Path,
    device: str,
    prompt_wav: Path,
    prompt_meta_path: Path,
    batch_meta: list[dict],
    work_dir: Path,
    control: str = "score",
) -> Path:
    meta_file = work_dir / "batch_target.json"
    save_dir = work_dir / "raw_out"
    shutil.rmtree(save_dir, ignore_errors=True)
    save_dir.mkdir(parents=True, exist_ok=True)
    meta_file.write_text(json.dumps(batch_meta, ensure_ascii=False, indent=2), encoding="utf-8")

    cmd_base = [
        str(root / "venvs/soulx/bin/python"),
        "-m", "cli.inference",
        "--model_path", str(root / "models/soulx_pretrained/SoulX-Singer/model.pt"),
        "--config", str(root / "repos/SoulX-Singer/soulxsinger/config/soulxsinger.yaml"),
        "--prompt_wav_path", str(prompt_wav),
        "--prompt_metadata_path", str(prompt_meta_path),
        "--target_metadata_path", str(meta_file),
        "--phoneset_path", str(root / "repos/SoulX-Singer/soulxsinger/utils/phoneme/phone_set.json"),
        "--save_dir", str(save_dir),
        "--control", control,
        "--pitch_shift", "0",
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "repos/SoulX-Singer")
    env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"

    try:
        subprocess.run(cmd_base + ["--device", device], cwd=str(root / "repos/SoulX-Singer"), env=env, check=True)
    except subprocess.CalledProcessError:
        if device != "cpu":
            print(f"[cache-synth] device={device} failed, falling back to cpu...")
            shutil.rmtree(save_dir, ignore_errors=True)
            subprocess.run(cmd_base + ["--device", "cpu"], cwd=str(root / "repos/SoulX-Singer"), env=env, check=True)
        else:
            raise
    return save_dir / "generated.wav"


def _uses_climax_prompt(seg: dict, climax_prefixes: tuple[str, ...]) -> bool:
    idx = (seg.get("index") or "").lower()
    return any(idx.startswith(p) for p in climax_prefixes)


def _validate_melody_prompts(prompt_meta: list[dict], label: str) -> None:
    if not prompt_meta or not (prompt_meta[0].get("f0") or "").strip():
        raise ValueError(f"{label} prompt metadata is missing 'f0', which is required when --control melody is active.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cached segment-level SoulX-Singer vocal synthesis with F0 MAE reroll.")
    parser.add_argument("--root", default=str(default_workspace_root()))
    parser.add_argument("--song-dir", required=True)
    parser.add_argument("--role", required=True, choices=["lead", "harmony", "smoke"])
    parser.add_argument("--prompt-wav", required=True)
    parser.add_argument("--prompt-meta", required=True)
    parser.add_argument("--climax-prompt-wav", default=None, help="Optional passionate/chest prompt WAV for chorus/bridge segments")
    parser.add_argument("--climax-prompt-meta", default=None, help="Optional passionate/chest prompt metadata JSON")
    parser.add_argument("--climax-prefixes", default="ch,br", help="Comma-separated segment index prefixes routed to climax prompt")
    parser.add_argument("--target-meta", required=True)
    parser.add_argument("--out-wav", required=True)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--control", default="score", choices=["score", "melody"])
    parser.add_argument("--humanize-f0", action="store_true", help="Auto-generate expressive 50 Hz F0 curves when --control melody is used")
    parser.add_argument("--f0-profile", default="natural", choices=list(vh.PROFILES.keys()))
    parser.add_argument("--humanize-profile", default="none", choices=["none", "natural", "intimate_breathy", "chest_power"])
    parser.add_argument("--falsetto-mode", default="auto", choices=["auto", "manual", "off"])
    parser.add_argument("--humanized-out-wav", default=None)
    parser.add_argument("--no-breaths", action="store_true")
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--mae-threshold", type=float, default=0.45)
    args = parser.parse_args()

    if bool(args.climax_prompt_wav) != bool(args.climax_prompt_meta):
        parser.error("--climax-prompt-wav and --climax-prompt-meta must be provided together.")

    t0_wall = time.time()
    root = Path(args.root)
    song_dir = Path(args.song_dir)
    prompt_wav = Path(args.prompt_wav)
    prompt_meta_p = Path(args.prompt_meta)
    target_meta_p = Path(args.target_meta)
    out_wav = Path(args.out_wav)
    cache_dir = Path(args.cache_dir) if args.cache_dir else (song_dir / "outputs/vocal_cache" / args.role)
    cache_dir.mkdir(parents=True, exist_ok=True)
    work_root = root / "cache/tmp" / f"synth_{args.role}_{os.getpid()}"
    work_root.mkdir(parents=True, exist_ok=True)

    prompt_wav_sha = hashlib.sha256(prompt_wav.read_bytes()).hexdigest()
    prompt_meta = json.loads(prompt_meta_p.read_text(encoding="utf-8"))
    target_meta = json.loads(target_meta_p.read_text(encoding="utf-8"))

    use_climax = bool(args.climax_prompt_wav and args.climax_prompt_meta)
    climax_wav = Path(args.climax_prompt_wav) if use_climax else prompt_wav
    climax_meta_p = Path(args.climax_prompt_meta) if use_climax else prompt_meta_p
    climax_wav_sha = hashlib.sha256(climax_wav.read_bytes()).hexdigest() if use_climax else prompt_wav_sha
    climax_meta = json.loads(climax_meta_p.read_text(encoding="utf-8")) if use_climax else prompt_meta
    climax_prefixes = tuple(p.strip().lower() for p in args.climax_prefixes.split(",") if p.strip())

    if args.control == "melody":
        _validate_melody_prompts(prompt_meta, "primary")
        if use_climax:
            _validate_melody_prompts(climax_meta, "climax")
        if args.humanize_f0:
            for seg in target_meta:
                if not (seg.get("f0") or "").strip():
                    seg["f0"] = vh.build_expressive_f0_for_segment(seg, sr=SR, hop=vh.HOP, profile=args.f0_profile)
        else:
            missing_f0 = [seg.get("index", str(i)) for i, seg in enumerate(target_meta) if not (seg.get("f0") or "").strip()]
            if missing_f0:
                raise ValueError(f"--control melody selected without --humanize-f0, and segments lack 'f0': {missing_f0[:5]}")

    seg_prompts: list[tuple[str, Path, Path, str, list[dict]]] = []
    keys: list[str] = []
    for seg in target_meta:
        is_cli = use_climax and _uses_climax_prompt(seg, climax_prefixes)
        if is_cli:
            seg_prompts.append(("climax", climax_wav, climax_meta_p, climax_wav_sha, climax_meta))
            keys.append(seg_cache_key(climax_wav_sha, climax_meta, seg, args.control))
        else:
            seg_prompts.append(("base", prompt_wav, prompt_meta_p, prompt_wav_sha, prompt_meta))
            keys.append(seg_cache_key(prompt_wav_sha, prompt_meta, seg, args.control))

    miss_indices = [i for i, k in enumerate(keys) if not (cache_dir / f"{k}.wav").exists()]
    hits = len(target_meta) - len(miss_indices)
    print(f"[cache-synth] role={args.role} control={args.control}: total={len(target_meta)}, hits={hits}, misses={len(miss_indices)}, dual_prompt={use_climax}")

    try:
        best_takes: dict[int, tuple[float, np.ndarray]] = {}
        pending = list(miss_indices)

        for attempt in range(1 + max(0, args.max_retries)):
            if not pending:
                break

            next_pending = []
            # Group pending segments by prompt tag ('base' vs 'climax')
            for ptag in ("base", "climax"):
                group_indices = [idx for idx in pending if seg_prompts[idx][0] == ptag]
                if not group_indices:
                    continue
                _, p_wav, p_meta_p, _, _ = seg_prompts[group_indices[0]]
                batch_meta = []
                cur_ms = 0
                slices = []
                for seg_idx in group_indices:
                    seg = dict(target_meta[seg_idx])
                    dur_ms = int(seg["time"][1]) - int(seg["time"][0])
                    seg["time"] = [cur_ms, cur_ms + dur_ms]
                    batch_meta.append(seg)
                    slices.append((seg_idx, cur_ms, cur_ms + dur_ms))
                    cur_ms += dur_ms

                attempt_dir = work_root / f"try_{attempt}_{ptag}"
                attempt_dir.mkdir(parents=True, exist_ok=True)
                gen_wav = run_cli_batch(root, args.device, p_wav, p_meta_p, batch_meta, attempt_dir, control=args.control)
                y_batch, sr = sf.read(gen_wav, dtype="float32")
                if y_batch.ndim > 1:
                    y_batch = y_batch.mean(axis=1)

                for seg_idx, s_ms, e_ms in slices:
                    a = int(round(s_ms / 1000.0 * sr))
                    b = int(round(e_ms / 1000.0 * sr))
                    seg_y = np.zeros(max(b - a, 1), dtype=np.float32)
                    if a < len(y_batch):
                        avail = min(len(y_batch) - a, len(seg_y))
                        seg_y[:avail] = y_batch[a : a + avail]
                    mae = eval_segment_mae(seg_y, target_meta[seg_idx], sr=sr)
                    prev = best_takes.get(seg_idx)
                    if prev is None or mae < prev[0]:
                        best_takes[seg_idx] = (mae, seg_y)
                    print(f"  [try {attempt}:{ptag}] seg[{seg_idx:02d}] {target_meta[seg_idx].get('index','')}: f0_MAE={mae:.2f} st")
                    if mae > args.mae_threshold and attempt < args.max_retries:
                        next_pending.append(seg_idx)
            pending = next_pending

        for seg_idx, (mae, seg_y) in best_takes.items():
            cache_file = cache_dir / f"{keys[seg_idx]}.wav"
            sf.write(cache_file, seg_y, SR)
            print(f"  [cached] seg[{seg_idx:02d}] best MAE={mae:.2f} st -> {cache_file.name}")

        total_ms = int(target_meta[-1]["time"][1])
        total_samples = int(round(total_ms / 1000.0 * SR))
        assembled = np.zeros(total_samples, dtype=np.float32)
        for seg_idx, seg in enumerate(target_meta):
            seg_y, _ = sf.read(cache_dir / f"{keys[seg_idx]}.wav", dtype="float32")
            if seg_y.ndim > 1:
                seg_y = seg_y.mean(axis=1)
            start_samp = int(round(int(seg["time"][0]) / 1000.0 * SR))
            end_samp = min(start_samp + len(seg_y), total_samples)
            if end_samp > start_samp:
                assembled[start_samp:end_samp] = seg_y[: end_samp - start_samp]

        out_wav.parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_wav, assembled, SR)
        print(f"[cache-synth] Wrote dry {out_wav} ({total_samples/SR:.3f}s) in {time.time()-t0_wall:.2f}s")

        if args.humanize_profile != "none":
            hum_path = Path(args.humanized_out_wav) if args.humanized_out_wav else out_wav.with_name(f"{out_wav.stem}_humanized.wav")
            hum_y, report = vh.humanize_vocal(
                assembled,
                SR,
                target_meta,
                profile=args.humanize_profile,
                falsetto_mode=args.falsetto_mode,
                enable_breaths=not args.no_breaths,
            )
            hum_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(hum_path, hum_y, SR)
            a = report["after"]
            print(
                f"[cache-synth] Wrote humanized {hum_path} (profile={args.humanize_profile}, falsetto={len(report['falsetto_notes'])}, "
                f"breaths={report['breaths_added']}, Arch={a['long_attack_rel_db']:+.2f}/{a['long_mid_rel_db']:+.2f}/{a['long_tail_rel_db']:+.2f} dB)"
            )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


if __name__ == "__main__":
    main()
