#!/usr/bin/env python3
"""Segment-level SHA-256 cached SoulX-Singer inference with F0 MAE reroll, targeted Best-of-N
multi-take auditioning, dual-emotion prompts, expressive `--control melody` with consonant
protection, and optional post-synthesis vocal humanization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import librosa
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


def levenshtein_chars(ref: str, hyp: str) -> tuple[int, int]:
    a, b = list(ref), list(hyp)
    if not a:
        return (len(b), 0)
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        new_dp = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            new_dp.append(min(new_dp[-1] + 1, dp[j] + 1, dp[j - 1] + cost))
        dp = new_dp
    return dp[-1], len(a)


def clean_zh(s: str) -> str:
    return re.sub(r"(<SP>|\s+)", "", s)


def compute_lo_energy_pct(y: np.ndarray, sr: int = SR) -> float:
    arr = y.astype(np.float64)
    if len(arr) < 64:
        return 0.0
    S = np.abs(np.fft.rfft(arr)) ** 2
    freqs = np.fft.rfftfreq(len(arr), d=1.0 / sr)
    tot = float(np.sum(S) + 1e-18)
    return 100.0 * float(np.sum(S[(freqs >= 100.0) & (freqs < 350.0)])) / tot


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


def score_reroll_take(
    seg_y: np.ndarray,
    seg: dict,
    sr: int = SR,
    ref_lo_pct: float = 65.0,
    asr_model: Any = None,
) -> dict[str, Any]:
    """Score a candidate singing take across pitch accuracy, ASR CER, timbre consistency, and dynamics."""
    f0_mae = eval_segment_mae(seg_y, seg, sr=sr)
    lo_pct = compute_lo_energy_pct(seg_y, sr=sr)
    timbre_drift_pct = abs(lo_pct - float(ref_lo_pct))

    # Frame-wise voiced RMS dynamic range (20 ms frames within 35 dB of peak)
    frame_n = max(1, int(round(0.020 * sr)))
    n_frames = len(seg_y) // frame_n
    if n_frames > 0:
        frames = seg_y[: n_frames * frame_n].reshape(n_frames, frame_n).astype(np.float64)
        frm_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
        pk_rms = float(np.max(frm_rms))
        active = frm_rms[frm_rms >= pk_rms * (10.0 ** (-35.0 / 20.0))]
        dyn_std_db = float(np.std(20.0 * np.log10(active + 1e-12))) if len(active) >= 2 else 0.0
    else:
        dyn_std_db = 0.0

    cer_pct: float | None = None
    asr_text = ""
    if asr_model is not None and len(seg_y) > int(0.15 * sr):
        sy16 = librosa.resample(seg_y.astype(np.float32), orig_sr=sr, target_sr=16000)
        res = asr_model.generate(input=sy16, batch_size_s=300)
        hyp = res[0]["text"] if res else ""
        ref_c, hyp_c = clean_zh(seg.get("text", "")), clean_zh(hyp)
        edits, nref = levenshtein_chars(ref_c, hyp_c)
        cer_pct = round((100.0 * edits / nref) if nref else 0.0, 2)
        asr_text = hyp_c

    score = round(
        100.0
        - 25.0 * f0_mae
        - 2.0 * (cer_pct if cer_pct is not None else 0.0)
        - 1.5 * timbre_drift_pct
        + min(dyn_std_db, 5.0) * 1.5,
        2,
    )
    return {
        "score": score,
        "f0_mae": round(f0_mae, 3),
        "cer_pct": cer_pct,
        "asr_text": asr_text,
        "lo_energy_pct": round(lo_pct, 1),
        "timbre_drift_pct": round(timbre_drift_pct, 1),
        "dyn_std_db": round(dyn_std_db, 2),
    }


def _export_audition_strip(take_waves: list[np.ndarray], out_wav: Path, sr: int = SR) -> None:
    """Concatenate candidate takes separated by 0.45s silence -> 60 ms 880 Hz chime -> 0.25s silence."""
    sil1 = np.zeros(int(round(0.45 * sr)), dtype=np.float32)
    sil2 = np.zeros(int(round(0.25 * sr)), dtype=np.float32)
    chime_n = int(round(0.060 * sr))
    t = np.arange(chime_n, dtype=np.float64) / float(sr)
    env = np.hanning(chime_n)
    chime = (0.12 * env * np.sin(2.0 * np.pi * 880.0 * t)).astype(np.float32)

    parts: list[np.ndarray] = []
    for i, w in enumerate(take_waves):
        if i > 0:
            parts.extend([sil1, chime, sil2])
        parts.append(w.astype(np.float32))
    strip = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, strip, sr)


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


_MULTITAKE_RUNNER = r"""
import json, random, sys
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from cli.inference import build_model
from soulxsinger.utils.data_processor import DataProcessor
from soulxsinger.utils.file_utils import load_config

cfg_file = Path(sys.argv[1])
cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
model_cfg = load_config(cfg["config_path"])

def set_seed(s: int) -> None:
    random.seed(s)
    np.random.seed(s)
    torch.manual_seed(s)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(s)
    if hasattr(torch, "mps") and torch.backends.mps.is_available():
        try:
            torch.mps.manual_seed(s)
        except Exception:
            pass

device = cfg["device"]
model = build_model(model_path=cfg["model_path"], config=model_cfg, device=device, use_fp16=False)
dp = DataProcessor(
    hop_size=model_cfg.audio.hop_size,
    sample_rate=model_cfg.audio.sample_rate,
    phoneset_path=cfg["phoneset_path"],
    device=device,
)
prompt_meta = json.loads(Path(cfg["prompt_meta_path"]).read_text(encoding="utf-8"))[0]
prompt_data = dp.process(prompt_meta, cfg["prompt_wav_path"])
target_segs = json.loads(Path(cfg["target_meta_path"]).read_text(encoding="utf-8"))
target_data_list = [dp.process(seg, None) for seg in target_segs]

out_root = Path(cfg["out_root"])
sr = int(model_cfg.audio.sample_rate)

for take_i in range(int(cfg["takes"])):
    take_seed = int(cfg["base_seed"]) + take_i * 1009
    take_dir = out_root / f"take_{take_i}"
    take_dir.mkdir(parents=True, exist_ok=True)
    for seg_pos, (seg, tdata) in enumerate(zip(target_segs, target_data_list)):
        set_seed(take_seed + seg_pos)
        with torch.no_grad():
            wav = model.infer(
                {"prompt": prompt_data, "target": tdata},
                auto_shift=False,
                pitch_shift=0,
                n_steps=model_cfg.infer.n_steps,
                cfg=model_cfg.infer.cfg,
                control=cfg["control"],
                use_fp16=False,
            )
        arr = wav.squeeze().cpu().numpy().astype(np.float32)
        exp_n = max(1, int(round((int(seg["time"][1]) - int(seg["time"][0])) / 1000.0 * sr)))
        out_arr = np.zeros(exp_n, dtype=np.float32)
        m = min(len(arr), exp_n)
        out_arr[:m] = arr[:m]
        sf.write(take_dir / f"seg_{seg_pos}.wav", out_arr, sr)
    print(f"[multitake] Finished take {take_i} (seed={take_seed})")
"""


def run_cli_multitake(
    root: Path,
    device: str,
    prompt_wav: Path,
    prompt_meta_path: Path,
    reroll_segs: list[dict],
    work_dir: Path,
    *,
    control: str,
    takes: int,
    base_seed: int,
) -> list[list[np.ndarray]]:
    """Load SoulX-Singer once and synthesize `takes` seeded variations per segment."""
    work_dir.mkdir(parents=True, exist_ok=True)
    target_p = work_dir / "reroll_targets.json"
    norm_segs = []
    for seg in reroll_segs:
        s = dict(seg)
        dur_ms = int(s["time"][1]) - int(s["time"][0])
        s["time"] = [0, dur_ms]
        norm_segs.append(s)
    target_p.write_text(json.dumps(norm_segs, ensure_ascii=False, indent=2), encoding="utf-8")

    out_root = work_dir / "takes_out"
    shutil.rmtree(out_root, ignore_errors=True)
    out_root.mkdir(parents=True, exist_ok=True)

    runner_p = work_dir / "run_multitake.py"
    runner_p.write_text(_MULTITAKE_RUNNER, encoding="utf-8")
    cfg_p = work_dir / "multitake_cfg.json"

    def _run_on(dev: str) -> None:
        cfg_p.write_text(
            json.dumps(
                {
                    "device": dev,
                    "model_path": str(root / "models/soulx_pretrained/SoulX-Singer/model.pt"),
                    "config_path": str(root / "repos/SoulX-Singer/soulxsinger/config/soulxsinger.yaml"),
                    "prompt_wav_path": str(prompt_wav),
                    "prompt_meta_path": str(prompt_meta_path),
                    "target_meta_path": str(target_p),
                    "phoneset_path": str(root / "repos/SoulX-Singer/soulxsinger/utils/phoneme/phone_set.json"),
                    "out_root": str(out_root),
                    "control": control,
                    "takes": int(takes),
                    "base_seed": int(base_seed),
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        env = os.environ.copy()
        env["PYTHONPATH"] = str(root / "repos/SoulX-Singer")
        env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
        subprocess.run(
            [str(root / "venvs/soulx/bin/python"), str(runner_p), str(cfg_p)],
            cwd=str(root / "repos/SoulX-Singer"),
            env=env,
            check=True,
        )

    try:
        _run_on(device)
    except subprocess.CalledProcessError:
        if device != "cpu":
            print(f"[multitake] device={device} failed, falling back to cpu...")
            shutil.rmtree(out_root, ignore_errors=True)
            out_root.mkdir(parents=True, exist_ok=True)
            _run_on("cpu")
        else:
            raise

    per_seg_takes: list[list[np.ndarray]] = [[] for _ in reroll_segs]
    for take_i in range(takes):
        for seg_pos in range(len(reroll_segs)):
            w, _ = sf.read(out_root / f"take_{take_i}" / f"seg_{seg_pos}.wav", dtype="float32")
            if w.ndim > 1:
                w = w.mean(axis=1)
            per_seg_takes[seg_pos].append(w)
    return per_seg_takes


def _uses_climax_prompt(seg: dict, climax_prefixes: tuple[str, ...]) -> bool:
    idx = (seg.get("index") or "").lower()
    return any(idx.startswith(p) for p in climax_prefixes)


def _validate_melody_prompts(prompt_meta: list[dict], label: str) -> None:
    if not prompt_meta or not (prompt_meta[0].get("f0") or "").strip():
        raise ValueError(f"{label} prompt metadata is missing 'f0', which is required when --control melody is active.")


def _load_paraformer_if_available(root: Path) -> Any:
    asr_dir = root / "repos/SoulX-Singer/pretrained_models/SoulX-Singer-Preprocess/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch"
    if not asr_dir.exists():
        print(f"[reroll] Paraformer model not found at {asr_dir}; scoring without ASR CER.")
        return None
    from funasr import AutoModel

    return AutoModel(model=str(asr_dir), disable_update=True, device="cpu")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cached segment-level SoulX-Singer vocal synthesis with F0 MAE & Best-of-N reroll.")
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
    parser.add_argument("--no-consonant-protect", action="store_true", help="Disable voiceless consonant onset F0=0 protection for --humanize-f0")
    parser.add_argument("--f0-profile", default="natural", choices=list(vh.PROFILES.keys()))
    parser.add_argument("--humanize-profile", default="none", choices=["none", "natural", "intimate_breathy", "chest_power"])
    parser.add_argument("--falsetto-mode", default="auto", choices=["auto", "manual", "off"])
    parser.add_argument("--humanized-out-wav", default=None)
    parser.add_argument("--breath-dir", default=None, help="Optional directory of extracted same-voice breath WAVs")
    parser.add_argument("--no-breaths", action="store_true")
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--mae-threshold", type=float, default=0.45)
    parser.add_argument("--reroll-indices", default="", help="Comma-separated segment indices (e.g. v1_b,ch2_a) to force Best-of-N reroll")
    parser.add_argument("--takes", type=int, default=1, help="Number of seeded takes per segment in --reroll-indices")
    parser.add_argument("--seed", type=int, default=1000, help="Base seed for Best-of-N multi-take reroll")
    parser.add_argument("--audition-dir", default=None, help="Directory to export blind-audition multi-take strips and reroll_report.json")
    parser.add_argument("--no-asr-score", action="store_true", help="Skip Paraformer ASR CER scoring during Best-of-N reroll")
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
                    seg["f0"] = vh.build_expressive_f0_for_segment(
                        seg,
                        sr=SR,
                        hop=vh.HOP,
                        profile=args.f0_profile,
                        protect_unvoiced_consonants=not args.no_consonant_protect,
                    )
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

    reroll_req = [x.strip() for x in args.reroll_indices.split(",") if x.strip()]
    reroll_indices: list[int] = []
    if reroll_req:
        idx_map = {seg.get("index", ""): i for i, seg in enumerate(target_meta)}
        for name in reroll_req:
            if name in idx_map:
                reroll_indices.append(idx_map[name])
            else:
                print(f"[reroll] Warning: requested segment index '{name}' not found in {target_meta_p.name}")
        if not reroll_indices:
            raise ValueError(f"None of --reroll-indices {reroll_req} matched any segment in {target_meta_p}")

    reroll_set = set(reroll_indices)
    miss_indices = [i for i, k in enumerate(keys) if (i not in reroll_set) and not (cache_dir / f"{k}.wav").exists()]
    hits = len(target_meta) - len(miss_indices) - len(reroll_indices)
    print(
        f"[cache-synth] role={args.role} control={args.control}: total={len(target_meta)}, "
        f"hits={hits}, misses={len(miss_indices)}, rerolls={len(reroll_indices)} (takes={max(1, args.takes)}), dual_prompt={use_climax}"
    )

    try:
        # 1. Targeted Multi-Take Best-of-N Reroll (if requested)
        if reroll_indices:
            n_takes = max(1, int(args.takes))
            audition_dir = Path(args.audition_dir) if args.audition_dir else (song_dir / "outputs/auditions" / f"{args.role}_reroll")
            audition_dir.mkdir(parents=True, exist_ok=True)

            # Reference 100-350 Hz energy % from other cached singing segments (fallback to per-segment take median)
            ref_los: list[float] = []
            for i, k in enumerate(keys):
                cf = cache_dir / f"{k}.wav"
                if i not in reroll_set and cf.exists():
                    cy, _ = sf.read(cf, dtype="float32")
                    if cy.ndim > 1:
                        cy = cy.mean(axis=1)
                    ref_los.append(compute_lo_energy_pct(cy, sr=SR))
            cached_ref_lo_pct: float | None = float(np.median(ref_los)) if ref_los else None

            asr_model = None if args.no_asr_score else _load_paraformer_if_available(root)
            takes_dir = audition_dir / "takes"
            takes_dir.mkdir(parents=True, exist_ok=True)
            reroll_report: dict[str, Any] = {
                "role": args.role,
                "control": args.control,
                "takes": n_takes,
                "base_seed": int(args.seed),
                "ref_lo_energy_pct": round(cached_ref_lo_pct, 1) if cached_ref_lo_pct is not None else "per_segment_take_median",
                "segments": [],
            }

            for ptag in ("base", "climax"):
                group_indices = [idx for idx in reroll_indices if seg_prompts[idx][0] == ptag]
                if not group_indices:
                    continue
                _, p_wav, p_meta_p, _, _ = seg_prompts[group_indices[0]]
                take_waves_by_pos = run_cli_multitake(
                    root,
                    args.device,
                    p_wav,
                    p_meta_p,
                    [target_meta[idx] for idx in group_indices],
                    work_root / f"multitake_{ptag}",
                    control=args.control,
                    takes=n_takes,
                    base_seed=int(args.seed),
                )
                for seg_pos, seg_idx in enumerate(group_indices):
                    seg = target_meta[seg_idx]
                    seg_name = seg.get("index", f"seg_{seg_idx}")
                    takes_y = take_waves_by_pos[seg_pos]
                    seg_ref_lo = (
                        cached_ref_lo_pct
                        if cached_ref_lo_pct is not None
                        else float(np.median([compute_lo_energy_pct(ty, sr=SR) for ty in takes_y]))
                    )
                    scored_takes: list[dict[str, Any]] = []
                    best_i = 0
                    best_score = -1e9
                    for t_i, ty in enumerate(takes_y):
                        sf.write(takes_dir / f"{seg_name}_take{t_i}.wav", ty, SR)
                        metrics = score_reroll_take(ty, seg, sr=SR, ref_lo_pct=seg_ref_lo, asr_model=asr_model)
                        metrics["take"] = t_i
                        metrics["seed"] = int(args.seed) + t_i * 1009 + seg_pos
                        scored_takes.append(metrics)
                        print(
                            f"  [reroll {seg_name} take={t_i}] score={metrics['score']:.2f} | "
                            f"f0_MAE={metrics['f0_mae']:.2f}st | CER={metrics['cer_pct']}% | "
                            f"100-350={metrics['lo_energy_pct']:.1f}% | dyn={metrics['dyn_std_db']:.2f}dB"
                        )
                        if metrics["score"] > best_score:
                            best_score = metrics["score"]
                            best_i = t_i

                    cache_file = cache_dir / f"{keys[seg_idx]}.wav"
                    sf.write(cache_file, takes_y[best_i], SR)
                    aud_wav = audition_dir / f"audition_{seg_name}_takes.wav"
                    _export_audition_strip(takes_y, aud_wav, sr=SR)
                    print(f"  [reroll winner] {seg_name}: take={best_i} (score={best_score:.2f}) -> {cache_file.name} | audition={aud_wav}")
                    reroll_report["segments"].append(
                        {
                            "seg_index": seg_name,
                            "cache_key": keys[seg_idx],
                            "ref_lo_energy_pct": round(seg_ref_lo, 1),
                            "winner_take": best_i,
                            "winner_score": best_score,
                            "audition_wav": str(aud_wav),
                            "takes": scored_takes,
                        }
                    )

            (audition_dir / "reroll_report.json").write_text(
                json.dumps(reroll_report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        # 2. Normal cached miss synthesis with F0 MAE retry
        best_takes: dict[int, tuple[float, np.ndarray]] = {}
        pending = list(miss_indices)

        for attempt in range(1 + max(0, args.max_retries)):
            if not pending:
                break

            next_pending = []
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
            default_bdir = song_dir / "outputs" / ("01_harmony_breaths" if args.role == "harmony" else "01_lead_breaths")
            breath_dir = Path(args.breath_dir) if args.breath_dir else (default_bdir if default_bdir.is_dir() else None)
            hum_y, report = vh.humanize_vocal(
                assembled,
                SR,
                target_meta,
                profile=args.humanize_profile,
                falsetto_mode=args.falsetto_mode,
                enable_breaths=not args.no_breaths,
                breath_samples_dir=breath_dir,
            )
            hum_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(hum_path, hum_y, SR)
            a = report["after"]
            print(
                f"[cache-synth] Wrote humanized {hum_path} (profile={args.humanize_profile}, falsetto={len(report['falsetto_notes'])}, "
                f"breaths={report['breaths_added']} [{report['breath_source']}], "
                f"Arch={a['long_attack_rel_db']:+.2f}/{a['long_mid_rel_db']:+.2f}/{a['long_tail_rel_db']:+.2f} dB)"
            )
    finally:
        shutil.rmtree(work_root, ignore_errors=True)


if __name__ == "__main__":
    main()
