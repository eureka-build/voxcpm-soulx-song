#!/usr/bin/env python3
"""Objective QA verification for VoxCPM2 + SoulX-Singer + GarageBand songs."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
import pyloudnorm as pyln
import pyworld as pw
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vocal_humanizer as vh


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
    """Compute character edit distance and reference length."""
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


def measure_audio(path: Path) -> tuple[np.ndarray, int, float, float, float, float]:
    y, sr = sf.read(path)
    y2 = np.stack([y, y], axis=1) if y.ndim == 1 else y
    meter = pyln.Meter(sr)
    lufs = float(meter.integrated_loudness(y2))
    peak_db = float(20.0 * np.log10(np.max(np.abs(y2)) + 1e-12))
    # 4x oversampled True Peak (dBTP)
    y_4x = resample_poly(y2.astype(np.float64), 4, 1, axis=0)
    true_peak_db = float(20.0 * np.log10(np.max(np.abs(y_4x)) + 1e-12))
    rms = float(np.sqrt(np.mean(y2 ** 2)))
    return y2, sr, lufs, peak_db, true_peak_db, rms


def stereo_correlation(y: np.ndarray, sr: int) -> None:
    def corr(arr: np.ndarray) -> float:
        l, r = arr[:, 0], arr[:, 1]
        denom = float(np.sqrt(np.sum(l * l) * np.sum(r * r)))
        return float(np.sum(l * r) / denom) if denom > 1e-12 else 1.0

    y_low = np.stack([
        sosfiltfilt(butter(2, 250.0, btype="lowpass", fs=sr, output="sos"), y[:, 0]),
        sosfiltfilt(butter(2, 250.0, btype="lowpass", fs=sr, output="sos"), y[:, 1]),
    ], axis=1)
    y_hi = np.stack([
        sosfiltfilt(butter(2, 2000.0, btype="highpass", fs=sr, output="sos"), y[:, 0]),
        sosfiltfilt(butter(2, 2000.0, btype="highpass", fs=sr, output="sos"), y[:, 1]),
    ], axis=1)

    c_full, c_low, c_hi = corr(y), corr(y_low), corr(y_hi)
    print("\n=== STEREO PHASE CORRELATION ===")
    print(f"  Full-Band: {c_full:+.3f} | Low (<250 Hz): {c_low:+.3f} | High (>2 kHz): {c_hi:+.3f}")
    if c_full < 0.2 or c_low < 0.2:
        print("  [WARN] Correlation < 0.2 detected: mono compatibility risk!")


def run_ffprobe(path: Path, label: str) -> None:
    print(f"=== FFPROBE ({label}: {path.name}) ===")
    res = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,bit_rate,size",
            "-show_entries", "stream=codec_name,sample_rate,channels",
            "-of", "default=noprint_wrappers=1",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    print(res.stdout.strip())


def eval_f0_mae(wav_path: Path, meta_path: Path, label: str) -> None:
    if not wav_path.exists() or not meta_path.exists():
        print(f"[skip] F0 MAE for {label}: missing {wav_path.name} or {meta_path.name}")
        return
    y, sr = sf.read(wav_path)
    if y.ndim > 1:
        y = y.mean(axis=1)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    expected_ms = meta[-1]["time"][1]
    all_errs: list[float] = []
    print(f"\n=== F0 PITCH ACCURACY ({label}) === sr={sr}, dur={len(y)/sr:.3f}s (expected {expected_ms/1000:.3f}s), finite={np.all(np.isfinite(y))}")
    for idx, seg in enumerate(meta):
        t0, t1 = seg["time"]
        durs = [float(x) for x in seg["duration"].split()]
        pitches = [int(x) for x in seg["note_pitch"].split()]
        s0, s1 = int(t0 / 1000.0 * sr), min(len(y), int(t1 / 1000.0 * sr))
        seg_y = y[s0:s1]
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
        all_errs.extend(errs)
        mae = float(np.mean(errs)) if errs else float("nan")
        print(f"  [{idx:02d}] {seg.get('index',''):12s} rms={np.sqrt(np.mean(seg_y**2)):.4f} f0_MAE={mae:.2f} st ({len(errs)} notes)")
    overall = float(np.mean(all_errs)) if all_errs else float("nan")
    print(f"Overall {label} f0_MAE = {overall:.2f} st ({len(all_errs)} notes)")


def eval_sections_from_arrangement(master_y: np.ndarray, band_y: np.ndarray, sr: int, arr_path: Path) -> None:
    if not arr_path.exists():
        print("[skip] Section RMS: missing 02_arrangement.json")
        return
    arr = json.loads(arr_path.read_text(encoding="utf-8"))
    bars = arr.get("bars", [])
    beat_sec = 60.0 / float(arr["bpm"])
    spans: list[tuple[str, float, float]] = []
    cur = 0.0
    for bar in bars:
        dur = float(bar["beats"]) * beat_sec
        sec = bar.get("section", "Unknown")
        if spans and spans[-1][0] == sec:
            spans[-1] = (sec, spans[-1][1], cur + dur)
        else:
            spans.append((sec, cur, cur + dur))
        cur += dur

    print("\n=== SECTION RMS & VOCAL LIFT ===")
    for name, t0, t1 in spans:
        a, b = int(round(t0 * sr)), min(len(master_y), int(round(t1 * sr)))
        if b <= a:
            continue
        m_sec = float(np.sqrt(np.mean(master_y[a:b] ** 2)))
        b_sec = float(np.sqrt(np.mean(band_y[a:b] ** 2)))
        lift_db = 20.0 * np.log10((m_sec + 1e-12) / (b_sec + 1e-12))
        print(f"  {name:14s} [{t0:6.2f}s-{t1:6.2f}s]: MasterRMS={m_sec:.4f}, BandRMS={b_sec:.4f}, VocalLift={lift_db:+.2f} dB")


def eval_spectrum(master_y: np.ndarray, sr: int) -> None:
    print("\n=== SPECTRAL ENERGY % (Master) ===")
    mono = master_y.mean(axis=1)
    S = np.abs(np.fft.rfft(mono)) ** 2
    freqs = np.fft.rfftfreq(len(mono), d=1.0 / sr)
    total_e = np.sum(S) + 1e-18
    bands = [
        ("Sub(20-60)", 20, 60),
        ("Bass(60-250)", 60, 250),
        ("LowMid(250-500)", 250, 500),
        ("Mid(500-2k)", 500, 2000),
        ("Pres(2k-5k)", 2000, 5000),
        ("Brill(5k-10k)", 5000, 10000),
        ("Air(10k-20k)", 10000, 20000),
    ]
    for bname, f0, f1 in bands:
        mask = (freqs >= f0) & (freqs < f1)
        pct = 100.0 * float(np.sum(S[mask])) / total_e
        print(f"  {bname:16s}: {pct:5.2f}%")


def eval_asr(root: Path, song_dir: Path, keys: list[str] | None, lead_wav: Path | None = None) -> None:
    asr_model_dir = root / "repos/SoulX-Singer/pretrained_models/SoulX-Singer-Preprocess/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch"
    if not asr_model_dir.exists():
        print(f"[skip] ASR check: Paraformer model directory not found at {asr_model_dir}")
        return

    from funasr import AutoModel

    if lead_wav is None:
        hum = song_dir / "outputs/03_lead_vocal_humanized.wav"
        dry = song_dir / "outputs/03_lead_vocal_dry.wav"
        lead_wav = hum if hum.exists() else dry
    lead_meta_p = song_dir / "outputs/02_lead_target_metadata.json"
    if not lead_wav.exists() or not lead_meta_p.exists():
        print("[skip] ASR check: missing lead vocal or target metadata")
        return
    lead_meta = json.loads(lead_meta_p.read_text(encoding="utf-8"))
    raw_lead, raw_sr = sf.read(lead_wav)
    if raw_lead.ndim > 1:
        raw_lead = raw_lead.mean(axis=1)

    target_segs = lead_meta if keys is None else [s for s in lead_meta if s.get("index") in set(keys)]
    print(f"\n=== PARAFORMER CHINESE ASR ({lead_wav.name}: {len(target_segs)} segments) ===")
    asr = AutoModel(
        model=str(asr_model_dir),
        disable_update=True,
        device="cpu",
    )
    tot_err, tot_ref = 0, 0
    for seg in target_segs:
        t0, t1 = seg["time"]
        sy = raw_lead[int(t0 / 1000.0 * raw_sr) : int(t1 / 1000.0 * raw_sr)]
        sy16 = librosa.resample(sy.astype(np.float32), orig_sr=raw_sr, target_sr=16000)
        res = asr.generate(input=sy16, batch_size_s=300)
        hyp = res[0]["text"] if res else ""
        ref_c, hyp_c = clean_zh(seg["text"]), clean_zh(hyp)
        edits, nref = levenshtein_chars(ref_c, hyp_c)
        tot_err += edits
        tot_ref += nref
        cer = (100.0 * edits / nref) if nref else 0.0
        flag = " [WARN CER>20%]" if cer > 20.0 else ""
        print(f"  [{seg['index']:6s}] CER={cer:5.1f}%{flag} | target={ref_c} | ASR={hyp_c}")
    overall_cer = (100.0 * tot_err / tot_ref) if tot_ref else 0.0
    print(f"Overall Mandarin CER = {overall_cer:.2f}% ({tot_err}/{tot_ref} char edits)")


def eval_vocal_expression(lead_wav: Path, meta_path: Path) -> None:
    if not lead_wav.exists() or not meta_path.exists():
        return
    y, sr = sf.read(lead_wav, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    m = vh.analyze_vocal_expression(y, sr, meta)
    print(f"\n=== VOCAL EXPRESSION METRICS ({lead_wav.name}) ===")
    print(
        f"  Long-Note Arch ({m['long_notes_count']} notes >= 0.48s): "
        f"Attack={m['long_attack_rel_db']:+.2f} dB | Mid={m['long_mid_rel_db']:+.2f} dB | Tail={m['long_tail_rel_db']:+.2f} dB"
    )
    print(
        f"  Chorus vs Verse: RMS={m['chorus_vs_verse_rms_db']:+.2f} dB | "
        f"MidPres(1.1-3.6k/Low)={m['chorus_vs_verse_pres_tilt_db']:+.2f} dB"
    )


def eval_timbre_consistency(lead_wav: Path, meta_path: Path) -> None:
    """Detect per-segment spectral timbre or gender collapse (e.g., sudden low-fundamental drop)."""
    if not lead_wav.exists() or not meta_path.exists():
        return
    y, sr = sf.read(lead_wav, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    rows: list[tuple[str, float, float, float]] = []
    for seg in meta:
        t0, t1 = seg["time"]
        sy = y[int(t0 / 1000.0 * sr) : min(len(y), int(t1 / 1000.0 * sr))]
        if len(sy) < int(0.3 * sr):
            continue
        cent = float(np.mean(librosa.feature.spectral_centroid(y=sy, sr=sr)))
        S = np.abs(np.fft.rfft(sy.astype(np.float64))) ** 2
        freqs = np.fft.rfftfreq(len(sy), d=1.0 / sr)
        tot = float(np.sum(S) + 1e-18)
        lo_pct = 100.0 * float(np.sum(S[(freqs >= 100.0) & (freqs < 350.0)])) / tot
        hi_pct = 100.0 * float(np.sum(S[(freqs >= 2500.0) & (freqs < 6000.0)])) / tot
        rows.append((seg.get("index", ""), cent, lo_pct, hi_pct))
    if not rows:
        return
    med_lo = float(np.median([r[2] for r in rows]))
    med_hi = max(float(np.median([r[3] for r in rows])), 0.1)
    warns = 0
    print(f"\n=== TIMBRE & GENDER CONSISTENCY ({lead_wav.name}) ===")
    print(f"  Median 100-350 Hz share: {med_lo:.1f}% | Median 2.5-6 kHz share: {med_hi:.2f}%")
    for idx, cent, lo_pct, hi_pct in rows:
        drop_flag = lo_pct < med_lo * 0.78
        spike_flag = (hi_pct >= med_hi * 1.8) and (lo_pct < med_lo * 0.85)
        if drop_flag or spike_flag:
            warns += 1
            print(f"  [WARN TIMBRE/GENDER DRIFT] {idx:8s}: centroid={cent:6.1f} Hz | 100-350={lo_pct:4.1f}% | 2.5k-6k={hi_pct:4.1f}%")
    if warns == 0:
        min_lo = min(r[2] for r in rows)
        max_lo = max(r[2] for r in rows)
        print(f"  All {len(rows)} segments consistent (100-350 Hz range: {min_lo:.1f}%-{max_lo:.1f}%, 0 drift warnings)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify mastered AI song outputs and metrics.")
    parser.add_argument("--root", default=str(default_workspace_root()))
    parser.add_argument("--song-dir", required=True)
    parser.add_argument("--master-wav", required=True)
    parser.add_argument("--band-wav", required=True)
    parser.add_argument("--master-mp3", default=None)
    parser.add_argument("--lead-wav", default=None, help="Optional lead vocal path (auto-detects 03_lead_vocal_humanized.wav or 03_lead_vocal_dry.wav)")
    parser.add_argument("--asr-keys", default="v1_a,ch1_a,v2_a,br_b,out_b")
    parser.add_argument("--asr-all", action="store_true")
    parser.add_argument("--skip-asr", action="store_true")
    args = parser.parse_args()

    root = Path(args.root)
    song_dir = Path(args.song_dir)
    master_wav = Path(args.master_wav) if Path(args.master_wav).is_absolute() else song_dir / args.master_wav
    band_wav = Path(args.band_wav) if Path(args.band_wav).is_absolute() else song_dir / args.band_wav

    if args.lead_wav:
        active_lead_wav = Path(args.lead_wav) if Path(args.lead_wav).is_absolute() else song_dir / args.lead_wav
    else:
        hum_lead = song_dir / "outputs/03_lead_vocal_humanized.wav"
        active_lead_wav = hum_lead if hum_lead.exists() else (song_dir / "outputs/03_lead_vocal_dry.wav")

    run_ffprobe(master_wav, "Master WAV")
    if args.master_mp3:
        master_mp3 = Path(args.master_mp3) if Path(args.master_mp3).is_absolute() else song_dir / args.master_mp3
        run_ffprobe(master_mp3, "Master MP3")

    print("\n=== LUFS & LEVELS ===")
    master_y, sr, m_lufs, m_peak, m_tp, m_rms = measure_audio(master_wav)
    band_y, _, b_lufs, b_peak, b_tp, b_rms = measure_audio(band_wav)
    print(f"Master:  LUFS={m_lufs:.2f}, Peak={m_peak:.2f} dBFS, TruePeak={m_tp:.2f} dBTP, RMS={m_rms:.4f}, sr={sr}, dur={len(master_y)/sr:.3f}s")
    print(f"Band:    LUFS={b_lufs:.2f}, Peak={b_peak:.2f} dBFS, TruePeak={b_tp:.2f} dBTP, RMS={b_rms:.4f}")

    vcfg_p = song_dir / "outputs/00_vocal_config.json"
    v_mode = json.loads(vcfg_p.read_text(encoding="utf-8")).get("vocal_mode", "unknown") if vcfg_p.exists() else "legacy/unspecified"
    harm_dry = song_dir / "outputs/03_harmony_vocal_dry.wav"
    print(f"Arrangement Mode: {v_mode} ({'Solo - no harmony track' if not harm_dry.exists() else 'With harmony track'})")

    for label, fn in (
        ("LeadDry", "outputs/03_lead_vocal_dry.wav"),
        ("LeadHum", "outputs/03_lead_vocal_humanized.wav"),
        ("HarmDry", "outputs/03_harmony_vocal_dry.wav"),
    ):
        p = song_dir / fn
        if p.exists():
            _, _, v_lufs, v_peak, _, v_rms = measure_audio(p)
            print(f"{label:8s}: LUFS={v_lufs:.2f}, Peak={v_peak:.2f} dBFS, RMS={v_rms:.4f}")

    stereo_correlation(master_y, sr)
    eval_sections_from_arrangement(master_y, band_y, sr, song_dir / "outputs/02_arrangement.json")
    eval_spectrum(master_y, sr)
    eval_vocal_expression(active_lead_wav, song_dir / "outputs/02_lead_target_metadata.json")
    eval_timbre_consistency(active_lead_wav, song_dir / "outputs/02_lead_target_metadata.json")
    eval_f0_mae(active_lead_wav, song_dir / "outputs/02_lead_target_metadata.json", f"lead ({active_lead_wav.name})")
    if harm_dry.exists():
        eval_f0_mae(harm_dry, song_dir / "outputs/02_harmony_target_metadata.json", "harmony")

    if not args.skip_asr:
        if args.asr_all:
            eval_asr(root, song_dir, None, lead_wav=active_lead_wav)
        elif args.asr_keys.strip():
            keys = [k.strip() for k in args.asr_keys.split(",") if k.strip()]
            eval_asr(root, song_dir, keys, lead_wav=active_lead_wav)

    print("\n=== DISK USAGE ===")
    hf_cache = Path.home() / ".cache/huggingface"
    du_targets = [str(p) for p in (song_dir, root, hf_cache) if p.exists()]
    if du_targets:
        du = subprocess.run(["du", "-sh", *du_targets], capture_output=True, text=True)
        if du.stdout.strip():
            print(du.stdout.strip())
    if not hf_cache.exists():
        print(f"0B\t{hf_cache} (not present)")


if __name__ == "__main__":
    main()
