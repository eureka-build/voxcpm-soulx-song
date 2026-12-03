#!/usr/bin/env python3
"""Native macOS GarageBand Studio EXS/CAF & Alchemy Offline Renderer (No FluidR3).

Renders 48 kHz stereo stems directly from installed GarageBand / Logic libraries:
  1. Steinway D-274 Grand Piano (Steinway Grand Piano 2.exs + Steinway Piano_consolidated.caf)
  2. SoCal Live Studio Drum Kit (SoCal Kit.exs + 6 SoCal Kit *_consolidated.caf)
  3. Studio Acoustic Guitar (patched Acoustic Guitar.exs via gb_render, with CAF fallback)
  4. Rhodes Electric Piano Mrk II (Alchemy Samples/Keys/Electric Pianos/EPiano Mrk II/*.wav)
"""

from __future__ import annotations

import argparse
import os
import struct
import subprocess
from collections import defaultdict
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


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
NATIVE_SR = 44100

STEINWAY_EXS = Path("/Library/Application Support/Logic/Sampler Instruments/01 Acoustic Pianos/Steinway Grand Piano 2.exs")
STEINWAY_CAF = Path("/Library/Application Support/Logic/EXS Factory Samples/01 Acoustic Pianos/Steinway Piano_consolidated.caf")

SOCAL_EXS = Path("/Library/Application Support/Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer/Stereo/SoCal Kit.exs")
SOCAL_CAF_DIR = Path("/Library/Application Support/Logic/EXS Factory Samples/Drum Kit Designer Consolidated/Drum Kit Designer/Stereo")

ACOUSTIC_EXS = Path("/Library/Application Support/Logic/Sampler Instruments/08 Guitars/Acoustic Guitar.exs")
ACOUSTIC_CAF = Path("/Library/Application Support/Logic/EXS Factory Samples/07 Guitars/02 Acoustic Guitars/Acoustic Guitar_consolidated.caf")

EPIANO_DIR = Path("/Library/Application Support/Logic/Alchemy Samples/Keys/Electric Pianos/EPiano Mrk II")

DEFAULT_CACHE = default_workspace_root() / "cache" / "gb_samples"


def _ensure_wav_from_caf(caf_path: Path, cache_dir: Path, sr: int = NATIVE_SR) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    wav_path = cache_dir / f"{caf_path.stem}_{sr}.wav"
    if not wav_path.exists() or wav_path.stat().st_size < 4096:
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", f"LEF32@{sr}", str(caf_path), str(wav_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    return wav_path


def _parse_exs_chunks(exs_path: Path) -> tuple[list[dict], list[dict], list[str]]:
    data = exs_path.read_bytes()
    pos = 0
    groups: list[dict] = []
    zones: list[dict] = []
    samples: list[str] = []
    while pos + 84 <= len(data):
        ct, cs, cid = struct.unpack_from("<III", data, pos)
        name = data[pos + 20 : pos + 84].split(b"\x00")[0].decode("latin1", "ignore")
        body = data[pos + 84 : pos + 84 + cs]
        kind = ct & 0x0F000000
        if kind == 0x02000000:
            groups.append(
                {
                    "id": cid,
                    "name": name,
                    "lo_vel": body[5] if len(body) > 6 else 0,
                    "hi_vel": body[6] if len(body) > 6 else 127,
                    "lo_key": body[88] if len(body) > 89 else 0,
                    "hi_key": body[89] if len(body) > 89 else 127,
                }
            )
        elif kind == 0x01000000 and len(body) >= 96:
            s_start, s_end = struct.unpack_from("<II", body, 12)
            zones.append(
                {
                    "id": cid,
                    "name": name,
                    "root_key": body[1],
                    "fine_cents": struct.unpack_from("b", body, 2)[0],
                    "vol_db": struct.unpack_from("b", body, 4)[0],
                    "lo_key": body[6],
                    "hi_key": body[7],
                    "lo_vel": body[9],
                    "hi_vel": body[10],
                    "s_start": s_start,
                    "s_end": s_end,
                    "group_idx": struct.unpack_from("<i", body, 88)[0],
                    "sample_idx": struct.unpack_from("<i", body, 92)[0],
                }
            )
        elif kind == 0x03000000:
            fn = body[336:592].split(b"\x00")[0].decode("latin1", "ignore") if len(body) >= 592 else name
            samples.append(fn)
        pos += 84 + cs
    return groups, zones, samples


def _pitch_shift_slice(pcm: np.ndarray, semitones: float) -> np.ndarray:
    if abs(semitones) < 1e-4:
        return pcm
    ratio = 2.0 ** (semitones / 12.0)
    n_in = len(pcm)
    n_out = max(16, int(round(n_in / ratio)))
    x_out = np.arange(n_out, dtype=np.float64) * ratio
    x_out = np.clip(x_out, 0.0, max(0.0, n_in - 1.0001))
    x_in = np.arange(n_in, dtype=np.float64)
    if pcm.ndim == 1:
        return np.interp(x_out, x_in, pcm).astype(np.float32)
    return np.stack([np.interp(x_out, x_in, pcm[:, ch]) for ch in range(pcm.shape[1])], axis=1).astype(np.float32)


def _apply_release(slice_pcm: np.ndarray, hold_samples: int, release_samples: int) -> np.ndarray:
    if hold_samples >= len(slice_pcm):
        return slice_pcm
    end_idx = min(len(slice_pcm), hold_samples + release_samples)
    out = slice_pcm[:end_idx].copy()
    fade_len = end_idx - hold_samples
    if fade_len > 1:
        ramp = 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, fade_len, dtype=np.float32)))
        if out.ndim == 1:
            out[hold_samples:end_idx] *= ramp
        else:
            out[hold_samples:end_idx] *= ramp[:, None]
    return out


def _apply_attack_fade(slice_pcm: np.ndarray, fade_ms: float = 2.5, sr: int = NATIVE_SR) -> np.ndarray:
    n = min(int(round(fade_ms * 0.001 * sr)), len(slice_pcm) // 4)
    if n <= 1:
        return slice_pcm
    out = slice_pcm.copy()
    ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)
    if out.ndim == 1:
        out[:n] *= ramp
    else:
        out[:n] *= ramp[:, None]
    return out


def _compute_sustain_release_times(events: list[dict], cc_events: list[dict] | None) -> list[float]:
    cc64 = sorted([(float(c["time"]), int(c["val"]) >= 64) for c in (cc_events or []) if int(c.get("cc", 0)) == 64])
    rel_times: list[float] = []
    for ev in events:
        t0 = float(ev["start"])
        t_off = t0 + float(ev["dur"])
        # Was pedal down at or right around note-off?
        pedal_down_at_off = False
        for ct, is_down in cc64:
            if ct <= t_off + 1e-4:
                pedal_down_at_off = is_down
            else:
                break
        if not pedal_down_at_off:
            rel_times.append(t_off)
            continue
        next_up = None
        for ct, is_down in cc64:
            if ct > t_off and not is_down:
                next_up = ct
                break
        rel_times.append(next_up if next_up is not None else t_off + 1.8)
    return rel_times


def _to_48k_stereo(pcm_44k: np.ndarray, out_wav: Path, target_peak: float = 0.88) -> dict:
    if pcm_44k.ndim == 1:
        pcm_44k = np.stack([pcm_44k, pcm_44k], axis=1)
    pcm_48k = resample_poly(pcm_44k, 160, 147, axis=0).astype(np.float32)
    pk = float(np.max(np.abs(pcm_48k)))
    if pk > target_peak:
        pcm_48k = np.tanh(pcm_48k / target_peak * 0.90) * target_peak / np.tanh(0.90)
        pk2 = float(np.max(np.abs(pcm_48k)))
        if pk2 > 0.96:
            pcm_48k *= 0.96 / pk2
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, pcm_48k, SR)
    rms = float(np.sqrt(np.mean(pcm_48k ** 2)))
    return {"rms": rms, "peak": float(np.max(np.abs(pcm_48k))), "dur": len(pcm_48k) / SR}


def render_gb_steinway(
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    cc_events: list[dict] | None = None,
    cache_dir: Path = DEFAULT_CACHE,
) -> dict:
    """Render 48 kHz Stereo Steinway D-274 Concert Grand from GarageBand EXS + CAF."""
    if not STEINWAY_EXS.exists():
        raise FileNotFoundError(f"GarageBand Steinway EXS not found: {STEINWAY_EXS}")
    if not STEINWAY_CAF.exists():
        raise FileNotFoundError(f"GarageBand Steinway CAF not found: {STEINWAY_CAF}")
    groups, zones, _ = _parse_exs_chunks(STEINWAY_EXS)
    wav_path = _ensure_wav_from_caf(STEINWAY_CAF, cache_dir, sr=NATIVE_SR)
    pcm_bank, _ = sf.read(wav_path, dtype="float32")

    # Map groups by pedal mode (up: 0..15, down: 16..19)
    def pick_zone(note: int, vel: int, pedal_down: bool) -> dict | None:
        g_range = range(16, 20) if pedal_down else range(0, 16)
        cand = []
        for z in zones:
            gi = z["group_idx"]
            if gi not in g_range or not (0 <= gi < len(groups)):
                continue
            grp = groups[gi]
            if not (grp["lo_vel"] <= vel <= grp["hi_vel"] and grp["lo_key"] <= note <= grp["hi_key"]):
                continue
            if z["lo_key"] <= note <= z["hi_key"] and z["lo_vel"] <= vel <= z["hi_vel"]:
                cand.append(z)
        if not cand:
            # Fallback to any matching key in pedal-up groups
            cand = [z for z in zones if z["lo_key"] <= note <= z["hi_key"] and z["group_idx"] < 16]
        if not cand:
            return None
        cand.sort(key=lambda z: abs(int(z["root_key"]) - note))
        return cand[0]

    cc64 = sorted([(float(c["time"]), int(c["val"]) >= 64) for c in (cc_events or []) if int(c.get("cc", 0)) == 64])
    rel_times = _compute_sustain_release_times(events, cc_events)
    out = np.zeros((int(round(duration_sec * NATIVE_SR)), 2), dtype=np.float32)
    rel_samples = int(round(0.110 * NATIVE_SR))

    for idx, ev in enumerate(events):
        t0 = float(ev["start"])
        note = int(ev["note"])
        vel = max(1, min(127, int(ev["vel"])))
        pedal_at_attack = False
        for ct, is_down in cc64:
            if ct <= t0 + 1e-4:
                pedal_at_attack = is_down
            else:
                break
        z = pick_zone(note, vel, pedal_at_attack)
        if z is None:
            continue
        raw = pcm_bank[z["s_start"] : z["s_end"]]
        semis = (note - z["root_key"]) - (z["fine_cents"] / 100.0)
        pitched = _pitch_shift_slice(raw, semis)
        pitched = _apply_attack_fade(pitched, fade_ms=2.0, sr=NATIVE_SR)
        hold_samples = max(int(round(0.05 * NATIVE_SR)), int(round((rel_times[idx] - t0) * NATIVE_SR)))
        env = _apply_release(pitched, hold_samples, rel_samples)
        gain = ((vel / 127.0) ** 1.35) * (10.0 ** (z["vol_db"] / 20.0)) * 0.55
        s0 = int(round(t0 * NATIVE_SR))
        m = min(len(env), len(out) - s0)
        if m > 0 and s0 >= 0:
            out[s0 : s0 + m] += env[:m] * gain

    return _to_48k_stereo(out, out_wav, target_peak=0.88)


def render_gb_socal_kit(
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    cache_dir: Path = DEFAULT_CACHE,
) -> dict:
    """Render 48 kHz Stereo SoCal Live Studio Drum Kit from GarageBand EXS + 6 CAFs."""
    if not SOCAL_EXS.exists():
        raise FileNotFoundError(f"GarageBand SoCal Kit EXS not found: {SOCAL_EXS}")
    groups, zones, samples = _parse_exs_chunks(SOCAL_EXS)
    banks: list[np.ndarray] = []
    for smp_name in samples:
        caf_p = SOCAL_CAF_DIR / smp_name
        if not caf_p.exists():
            raise FileNotFoundError(f"GarageBand SoCal Kit CAF sample missing: {caf_p}")
        wav_p = _ensure_wav_from_caf(caf_p, cache_dir, sr=NATIVE_SR)
        pcm, _ = sf.read(wav_p, dtype="float32")
        banks.append(pcm)

    # Map common GM drums not natively mapped in SoCal
    gm_map = {35: 36, 39: 40, 41: 43, 45: 43, 50: 48, 55: 49, 57: 57}
    # Preferred Hi-Hat groups per note (HH:o1 tight closed=8, HH:foot=15, HH:o6 loose open=13)
    hh_group_pref = {42: {8}, 44: {15, 9}, 46: {13, 12}}

    by_note: dict[int, list[dict]] = defaultdict(list)
    for z in zones:
        for k in range(z["lo_key"], z["hi_key"] + 1):
            by_note[k].append(z)

    # Sort events chronologically for Hi-Hat open/close choke tracking
    ev_sorted = sorted(events, key=lambda e: float(e["start"]))
    out = np.zeros((int(round(duration_sec * NATIVE_SR)), 2), dtype=np.float32)
    rr_counter: dict[tuple[int, int], int] = defaultdict(int)

    # Pre-collect choke times for open hi-hat (46) terminated by closed/pedal hat (42/44)
    closed_times = [float(e["start"]) for e in ev_sorted if gm_map.get(int(e["note"]), int(e["note"])) in (42, 44)]
    choke_idx = 0

    for ev in ev_sorted:
        t0 = float(ev["start"])
        raw_note = int(ev["note"])
        note = gm_map.get(raw_note, raw_note)
        vel = max(1, min(127, int(ev["vel"])))

        cand = by_note.get(note, [])
        if note in hh_group_pref:
            pref = [z for z in cand if z["group_idx"] in hh_group_pref[note]]
            if pref:
                cand = pref
        vel_cand = [z for z in cand if z["lo_vel"] <= vel <= z["hi_vel"]]
        if not vel_cand and cand:
            cand_sorted = sorted(cand, key=lambda z: min(abs(vel - z["lo_vel"]), abs(vel - z["hi_vel"])))
            vel_cand = [cand_sorted[0]]
        if not vel_cand:
            continue

        vel_cand.sort(key=lambda z: z["s_start"])
        rr_key = (note, vel_cand[0]["lo_vel"])
        z = vel_cand[rr_counter[rr_key] % len(vel_cand)]
        rr_counter[rr_key] += 1

        smp_idx = z["sample_idx"]
        if not (0 <= smp_idx < len(banks)):
            continue
        hit = banks[smp_idx][z["s_start"] : z["s_end"]].copy()
        hit = _apply_attack_fade(hit, fade_ms=1.0, sr=NATIVE_SR)

        if note == 46:
            while choke_idx < len(closed_times) and closed_times[choke_idx] <= t0 + 0.005:
                choke_idx += 1
            if choke_idx < len(closed_times):
                choke_dur = closed_times[choke_idx] - t0
                if choke_dur < len(hit) / NATIVE_SR:
                    hold_s = max(int(round(0.03 * NATIVE_SR)), int(round(choke_dur * NATIVE_SR)))
                    hit = _apply_release(hit, hold_s, int(round(0.025 * NATIVE_SR)))

        # Velocity scaling calibrated across kit pieces
        vel_scale = (vel / 127.0) ** 0.85
        piece_gain = 1.15 if note in (36, 37, 38) else (0.78 if note in (42, 44, 46, 51) else 0.90)
        s0 = int(round(t0 * NATIVE_SR))
        m = min(len(hit), len(out) - s0)
        if m > 0 and s0 >= 0:
            out[s0 : s0 + m] += hit[:m] * (vel_scale * piece_gain)

    return _to_48k_stereo(out, out_wav, target_peak=0.88)


def render_gb_epiano_mk2(
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    cc_events: list[dict] | None = None,
    cache_dir: Path = DEFAULT_CACHE,
) -> dict:
    """Render 48 kHz Stereo GarageBand Rhodes Mark II with verified YIN root tuning & tremolo."""
    # Map filename note names -> chromatic offset and auto-verify C3 octave via YIN
    note_map = {"C1": 36, "F#1": 42, "C2": 48, "F#2": 54, "C3": 60, "F#3": 66}
    samples: list[tuple[int, np.ndarray]] = []
    c3_path = EPIANO_DIR / "EPiano Mrk II C3.wav"
    octave_shift = 0
    if c3_path.exists():
        y_c3, sr_c3 = sf.read(c3_path, dtype="float32")
        if y_c3.ndim > 1:
            y_c3 = np.mean(y_c3, axis=1)
        f0 = librosa.yin(y_c3[: int(1.0 * sr_c3)], fmin=55.0, fmax=600.0, sr=sr_c3)
        med = float(np.median(f0[np.isfinite(f0)]))
        midi_c3 = int(round(float(librosa.hz_to_midi(med))))
        octave_shift = midi_c3 - 60

    for suffix, base_midi in note_map.items():
        p = EPIANO_DIR / f"EPiano Mrk II {suffix}.wav"
        if not p.exists():
            continue
        y, sr_y = sf.read(p, dtype="float32")
        if y.ndim > 1:
            y = np.mean(y, axis=1)
        if sr_y != NATIVE_SR:
            y = librosa.resample(y, orig_sr=sr_y, target_sr=NATIVE_SR).astype(np.float32)
        samples.append((base_midi + octave_shift, y.astype(np.float32)))

    if not samples:
        raise FileNotFoundError(f"No GarageBand EPiano Mrk II samples found under: {EPIANO_DIR}")

    rel_times = _compute_sustain_release_times(events, cc_events)
    out_mono = np.zeros(int(round(duration_sec * NATIVE_SR)), dtype=np.float32)
    rel_samples = int(round(0.140 * NATIVE_SR))

    for idx, ev in enumerate(events):
        t0 = float(ev["start"])
        note = int(ev["note"])
        vel = max(1, min(127, int(ev["vel"])))
        root_midi, src_pcm = min(samples, key=lambda x: abs(x[0] - note))
        pitched = _pitch_shift_slice(src_pcm, note - root_midi)
        pitched = _apply_attack_fade(pitched, fade_ms=2.5, sr=NATIVE_SR)
        hold_samples = max(int(round(0.06 * NATIVE_SR)), int(round((rel_times[idx] - t0) * NATIVE_SR)))
        env = _apply_release(pitched, hold_samples, rel_samples)
        gain = ((vel / 127.0) ** 1.20) * 0.42
        s0 = int(round(t0 * NATIVE_SR))
        m = min(len(env), len(out_mono) - s0)
        if m > 0 and s0 >= 0:
            out_mono[s0 : s0 + m] += env[:m] * gain

    # Subtle classic Rhodes stereo autopan tremolo (+/- 11% @ 3.1 Hz)
    t_ax = np.arange(len(out_mono), dtype=np.float32) / float(NATIVE_SR)
    lfo = 0.11 * np.sin(2.0 * np.pi * 3.1 * t_ax)
    out_st = np.stack([out_mono * (1.0 + lfo), out_mono * (1.0 - lfo)], axis=1)
    return _to_48k_stereo(out_st, out_wav, target_peak=0.86)


def ensure_patched_acoustic_guitar_exs(cache_dir: Path = DEFAULT_CACHE) -> Path:
    """Create a fixed copy of GarageBand Acoustic Guitar.exs repairing its truncated CAF name."""
    if not ACOUSTIC_EXS.exists():
        raise FileNotFoundError(f"GarageBand Acoustic Guitar EXS not found: {ACOUSTIC_EXS}")
    fixed_dir = cache_dir.parent / "gb_exs_fixed"
    fixed_dir.mkdir(parents=True, exist_ok=True)
    fixed_exs = fixed_dir / "Acoustic Guitar.exs"
    if not fixed_exs.exists():
        raw = bytearray(ACOUSTIC_EXS.read_bytes())
        old = b"Acoustic Guitar_conso#9FC40.caf"
        new = b"Acoustic Guitar_consolidated.caf"
        idx = raw.find(old)
        if idx >= 0:
            # Header name field is a 64-byte null-padded slot; pad replacement cleanly inside the same slot
            slot_end = idx + 64
            raw[idx : idx + len(new) + 1] = new + b"\x00"
            for k in range(idx + len(new) + 1, min(slot_end, len(raw))):
                if raw[k] == 0:
                    break
                raw[k] = 0
        fixed_exs.write_bytes(bytes(raw))
    return fixed_exs


def render_gb_acoustic_fallback(
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    cc_events: list[dict] | None = None,
    cache_dir: Path = DEFAULT_CACHE,
) -> dict:
    """Direct CAF fallback renderer for Studio Acoustic Guitar if AVAudioUnitSampler refuses patched EXS."""
    groups, zones, _ = _parse_exs_chunks(ACOUSTIC_EXS)
    wav_path = _ensure_wav_from_caf(ACOUSTIC_CAF, cache_dir, sr=NATIVE_SR)
    pcm_bank, _ = sf.read(wav_path, dtype="float32")
    main_zones = [z for z in zones if z["group_idx"] in (0, 1, 2, 3, 4, 5)]
    rel_times = _compute_sustain_release_times(events, cc_events)
    out = np.zeros(int(round(duration_sec * NATIVE_SR)), dtype=np.float32)
    rel_samples = int(round(0.110 * NATIVE_SR))

    for idx, ev in enumerate(events):
        t0 = float(ev["start"])
        note = int(ev["note"])
        vel = max(1, min(127, int(ev["vel"])))
        cand = [z for z in main_zones if z["lo_key"] <= note <= z["hi_key"] and z["lo_vel"] <= vel <= z["hi_vel"]]
        if not cand:
            cand = [z for z in main_zones if z["lo_key"] <= note <= z["hi_key"]]
        if not cand:
            cand = main_zones
        z = min(cand, key=lambda x: abs(x["root_key"] - note))
        raw = pcm_bank[z["s_start"] : z["s_end"]]
        if raw.ndim > 1:
            raw = np.mean(raw, axis=1)
        pitched = _pitch_shift_slice(raw, note - z["root_key"])
        pitched = _apply_attack_fade(pitched, fade_ms=2.0, sr=NATIVE_SR)
        hold_samples = max(int(round(0.05 * NATIVE_SR)), int(round((rel_times[idx] - t0) * NATIVE_SR)))
        env = _apply_release(pitched, hold_samples, rel_samples)
        gain = ((vel / 127.0) ** 1.15) * 0.48
        s0 = int(round(t0 * NATIVE_SR))
        m = min(len(env), len(out) - s0)
        if m > 0 and s0 >= 0:
            out[s0 : s0 + m] += env[:m] * gain

    return _to_48k_stereo(out, out_wav, target_peak=0.86)


def _run_smoke_test() -> None:
    tmp = DEFAULT_CACHE / "smoke_test"
    tmp.mkdir(parents=True, exist_ok=True)
    gb_bin = default_workspace_root() / "bin" / "gb_render"

    fixed_exs = ensure_patched_acoustic_guitar_exs(DEFAULT_CACHE)
    probe = subprocess.run([str(gb_bin), "--probe", str(fixed_exs), "48,55,60,64"], capture_output=True, text=True)
    print("Patched Acoustic Guitar probe:", probe.stdout.strip())

    chord = [{"start": 0.1 + i * 0.04, "dur": 1.4, "note": n, "vel": 82} for i, n in enumerate([41, 53, 57, 60, 64])]
    cc = [{"time": 0.0, "cc": 64, "val": 127}, {"time": 1.8, "cc": 64, "val": 0}]
    st_res = render_gb_steinway(chord, 2.5, tmp / "smoke_steinway.wav", cc_events=cc)
    ep_res = render_gb_epiano_mk2(chord, 2.5, tmp / "smoke_epiano.wav", cc_events=cc)
    drum_evs = [
        {"start": 0.1, "dur": 0.3, "note": 36, "vel": 92},
        {"start": 0.1, "dur": 0.3, "note": 42, "vel": 64},
        {"start": 0.6, "dur": 0.3, "note": 38, "vel": 88},
        {"start": 1.1, "dur": 0.5, "note": 46, "vel": 72},
        {"start": 1.5, "dur": 0.3, "note": 42, "vel": 64},
        {"start": 1.6, "dur": 1.0, "note": 49, "vel": 85},
    ]
    dr_res = render_gb_socal_kit(drum_evs, 2.8, tmp / "smoke_socal.wav")
    print("Steinway smoke:", st_res)
    print("EPiano   smoke:", ep_res)
    print("SoCal    smoke:", dr_res)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke-test", action="store_true")
    args = ap.parse_args()
    if args.smoke_test:
        _run_smoke_test()
