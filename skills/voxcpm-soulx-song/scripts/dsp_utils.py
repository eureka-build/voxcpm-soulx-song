#!/usr/bin/env python3
"""Reusable 48 kHz studio DSP, De-esser, dynamic vocal ducking, and Apple AU wrapper."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import librosa
import numpy as np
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


SR = 48000
DEFAULT_GB_RENDER = default_workspace_root() / "bin" / "gb_render"


def biquad_peaking_sos(f0: float, db_gain: float, q: float = 1.0, fs: int = SR) -> np.ndarray:
    a = 10.0 ** (db_gain / 40.0)
    w0 = 2.0 * np.pi * f0 / fs
    alpha = np.sin(w0) / (2.0 * q)
    b0, b1, b2 = 1.0 + alpha * a, -2.0 * np.cos(w0), 1.0 - alpha * a
    a0, a1, a2 = 1.0 + alpha / a, -2.0 * np.cos(w0), 1.0 - alpha / a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def biquad_highshelf_sos(f0: float, db_gain: float, slope: float = 0.8, fs: int = SR) -> np.ndarray:
    a = 10.0 ** (db_gain / 40.0)
    w0 = 2.0 * np.pi * f0 / fs
    cos_w0, sin_w0 = np.cos(w0), np.sin(w0)
    alpha = sin_w0 / 2.0 * np.sqrt((a + 1.0 / a) * (1.0 / slope - 1.0) + 2.0)
    sq_a = 2.0 * np.sqrt(a) * alpha
    b0 = a * ((a + 1.0) + (a - 1.0) * cos_w0 + sq_a)
    b1 = -2.0 * a * ((a - 1.0) + (a + 1.0) * cos_w0)
    b2 = a * ((a + 1.0) + (a - 1.0) * cos_w0 - sq_a)
    a0 = (a + 1.0) - (a - 1.0) * cos_w0 + sq_a
    a1 = 2.0 * ((a - 1.0) - (a + 1.0) * cos_w0)
    a2 = (a + 1.0) - (a - 1.0) * cos_w0 - sq_a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def apply_sos(audio: np.ndarray, sos: np.ndarray) -> np.ndarray:
    if audio.ndim == 1:
        return sosfiltfilt(sos, audio.astype(np.float64)).astype(np.float32)
    out = np.empty_like(audio, dtype=np.float32)
    for ch in range(audio.shape[1]):
        out[:, ch] = sosfiltfilt(sos, audio[:, ch].astype(np.float64)).astype(np.float32)
    return out


def _block_rms_envelope(mono: np.ndarray, block_ms: float = 1.0, attack_ms: float = 10.0, release_ms: float = 100.0, fs: int = SR) -> np.ndarray:
    hop = max(int(round(block_ms * 0.001 * fs)), 1)
    n = len(mono)
    n_blocks = (n + hop - 1) // hop
    padded = np.zeros(n_blocks * hop, dtype=np.float64)
    padded[:n] = mono.astype(np.float64)
    block_rms_sq = np.mean(padded.reshape(n_blocks, hop) ** 2, axis=1)

    atk_c = float(np.exp(-block_ms / max(attack_ms, 0.1)))
    rel_c = float(np.exp(-block_ms / max(release_ms, 0.1)))
    env_sq = np.empty(n_blocks, dtype=np.float64)
    cur = 0.0
    for i in range(n_blocks):
        v = block_rms_sq[i]
        c = atk_c if v > cur else rel_c
        cur = c * cur + (1.0 - c) * v
        env_sq[i] = cur

    block_x = np.arange(n_blocks, dtype=np.float64) * hop + hop * 0.5
    return np.interp(np.arange(n, dtype=np.float64), block_x, env_sq)


def rms_compress_fast(sig: np.ndarray, threshold_db: float = -19.0, ratio: float = 3.0, attack_ms: float = 12.0, release_ms: float = 110.0, fs: int = SR) -> np.ndarray:
    """Block-smoothed RMS compressor (~100x faster than sample-wise Python loop)."""
    mono = np.mean(sig, axis=1) if sig.ndim > 1 else sig
    env_sq = _block_rms_envelope(mono, block_ms=1.0, attack_ms=attack_ms, release_ms=release_ms, fs=fs)
    env_db = 10.0 * np.log10(np.maximum(env_sq, 1e-12))
    gain_db = -np.maximum(env_db - threshold_db, 0.0) * (1.0 - 1.0 / ratio)
    gain_lin = (10.0 ** (gain_db / 20.0)).astype(np.float32)
    return sig * gain_lin[:, None] if sig.ndim > 1 else sig * gain_lin


def de_ess(mono: np.ndarray, band_hz: tuple[float, float] = (6000.0, 8800.0), threshold_db: float = -24.0, max_reduction_db: float = 4.2, fs: int = SR) -> np.ndarray:
    """Split-band dynamic vocal de-esser attenuating only harsh sibilant bursts."""
    sos_sib = butter(2, list(band_hz), btype="bandpass", fs=fs, output="sos")
    sib = apply_sos(mono, sos_sib)
    rest = mono.astype(np.float32) - sib
    env_sq = _block_rms_envelope(sib, block_ms=1.0, attack_ms=3.0, release_ms=40.0, fs=fs)
    env_db = 10.0 * np.log10(np.maximum(env_sq, 1e-12))
    red_db = np.minimum(max_reduction_db, np.maximum(env_db - threshold_db, 0.0) * 0.65)
    gain_lin = (10.0 ** (-red_db / 20.0)).astype(np.float32)
    return (rest + sib * gain_lin).astype(np.float32)


def duck_band_by_vocal(band: np.ndarray, vocal_mono: np.ndarray, band_hz: tuple[float, float] = (1000.0, 4000.0), threshold_db: float = -32.0, max_duck_db: float = 2.0, fs: int = SR) -> np.ndarray:
    """Dynamically carve vocal-pocket frequencies out of the backing band only while vocals sing."""
    sos_mid = butter(2, list(band_hz), btype="bandpass", fs=fs, output="sos")
    band_mid = apply_sos(band, sos_mid)
    band_rest = band.astype(np.float32) - band_mid
    env_sq = _block_rms_envelope(vocal_mono, block_ms=2.0, attack_ms=25.0, release_ms=220.0, fs=fs)
    env_db = 10.0 * np.log10(np.maximum(env_sq, 1e-12))
    duck_db = np.minimum(max_duck_db, np.maximum(env_db - threshold_db, 0.0) * 0.22)
    gain_lin = (10.0 ** (-duck_db / 20.0)).astype(np.float32)
    return (band_rest + band_mid * gain_lin[:, None]).astype(np.float32)


def stereo_pan_width(stereo: np.ndarray, pan: float = 0.5, width: float = 1.0) -> np.ndarray:
    mid = 0.5 * (stereo[:, 0] + stereo[:, 1])
    side = 0.5 * (stereo[:, 0] - stereo[:, 1]) * width
    l, r = mid + side, mid - side
    ang = pan * np.pi * 0.5
    return np.stack([l * np.cos(ang) * np.sqrt(2.0), r * np.sin(ang) * np.sqrt(2.0)], axis=1).astype(np.float32)


def add_air_exciter(mono: np.ndarray, blend: float = 0.12, fs: int = SR) -> np.ndarray:
    hi = apply_sos(mono, butter(2, 4800, btype="highpass", fs=fs, output="sos"))
    excited = np.tanh(hi * 3.0 + 0.30 * (hi ** 2)) / 3.0
    excited = apply_sos(excited, butter(2, 6500, btype="highpass", fs=fs, output="sos"))
    return (mono + excited * blend).astype(np.float32)


def load_stem(path: Path, n_samples: int, target_sr: int = SR) -> np.ndarray:
    x, sr = sf.read(path, dtype="float32")
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    if sr != target_sr:
        x = np.stack([librosa.resample(x[:, 0], orig_sr=sr, target_sr=target_sr), librosa.resample(x[:, 1], orig_sr=sr, target_sr=target_sr)], axis=1)
    out = np.zeros((n_samples, 2), dtype=np.float32)
    m = min(len(x), n_samples)
    out[:m] = x[:m]
    return out


def _fallback_fx_chain(stereo: np.ndarray, fx_cfg: dict, tail_sec: float = 0.0, fs: int = SR) -> np.ndarray:
    """Pure-NumPy/SciPy fallback when Apple AU `gb_render` is unavailable (Linux/Windows)."""
    tail_n = max(0, int(round(float(tail_sec) * fs)))
    work = np.zeros((len(stereo) + tail_n, 2), dtype=np.float64)
    work[: len(stereo)] = stereo.astype(np.float64)

    if fx_cfg.get("reverb2"):
        r_cfg = fx_cfg["reverb2"]
        wet_mix = float(r_cfg.get("dryWetMix", 20.0)) / 100.0
        wet = np.zeros_like(work)
        for ch_idx, delays_ms in enumerate(([19.0, 31.0, 47.0, 71.0], [23.0, 37.0, 53.0, 79.0])):
            for d_ms in delays_ms:
                d_samp = max(1, int(round(d_ms * 0.001 * fs)))
                if d_samp < len(work):
                    wet[d_samp:, ch_idx] += work[:-d_samp, ch_idx] * 0.25
        wet = apply_sos(wet.astype(np.float32), butter(2, 5500.0, btype="lowpass", fs=fs, output="sos")).astype(np.float64)
        work = (1.0 - 0.35 * wet_mix) * work + (0.65 * wet_mix) * wet

    if fx_cfg.get("multiband") or fx_cfg.get("limiter"):
        work = rms_compress_fast(work.astype(np.float32), threshold_db=-16.0, ratio=2.5, fs=fs).astype(np.float64)
        pk = float(np.max(np.abs(work)))
        if pk > 0.891:
            work = np.tanh(work / 0.891 * 0.90) * 0.891 / np.tanh(0.90)

    return work.astype(np.float32)


def apply_apple_au_fx(audio: np.ndarray, fx_cfg: dict, tail_sec: float = 0.0, tmp_dir: Path | None = None, gb_bin: Path = DEFAULT_GB_RENDER) -> np.ndarray:
    """Process stereo or mono 48 kHz audio through `<workspace>/bin/gb_render --fx`, with pure-DSP fallback off macOS."""
    stereo = np.stack([audio, audio], axis=1) if audio.ndim == 1 else audio
    if sys.platform != "darwin" or not Path(gb_bin).exists():
        print(f"[dsp_utils] Apple AU gb_render unavailable (platform={sys.platform}, bin_exists={Path(gb_bin).exists()}); using pure-DSP fallback.")
        return _fallback_fx_chain(stereo, fx_cfg, tail_sec=tail_sec, fs=SR)

    if tmp_dir is None:
        tmp_dir = Path(os.environ.get("TMPDIR") or (default_workspace_root() / "cache" / "tmp"))
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:10]
    in_wav = tmp_dir / f"au_in_{tag}.wav"
    out_wav = tmp_dir / f"au_out_{tag}.wav"
    spec_json = tmp_dir / f"au_spec_{tag}.json"

    sf.write(in_wav, stereo.astype(np.float32), SR)
    spec_json.write_text(
        json.dumps({"inWav": str(in_wav), "outWav": str(out_wav), "tailSec": float(tail_sec), "fx": fx_cfg}, indent=2),
        encoding="utf-8",
    )
    try:
        subprocess.run([str(gb_bin), "--fx", str(spec_json)], check=True, capture_output=True, text=True)
        processed, _ = sf.read(out_wav, dtype="float32")
    finally:
        in_wav.unlink(missing_ok=True)
        out_wav.unlink(missing_ok=True)
        spec_json.unlink(missing_ok=True)
    if tail_sec == 0.0:
        if len(processed) >= len(stereo):
            return processed[: len(stereo)]
        padded = np.zeros_like(stereo)
        padded[: len(processed)] = processed
        return padded
    return processed.astype(np.float32)
