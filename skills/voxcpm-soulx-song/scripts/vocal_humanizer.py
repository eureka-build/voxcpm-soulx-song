#!/usr/bin/env python3
"""Human-like vocal expression engine for VoxCPM2 + SoulX-Singer vocals.

Implements four coordinated layers requested for realistic human singing:
1. Expressive continuous F0 contour generator (for SoulX-Singer `--control melody`):
   onset pitch scoops, legato glides, delayed natural vibrato on sustained notes,
   and phrase-end pitch releases.
2. Note-aware Long-Note Loudness Arch (sample domain, zero vocoder artifacts):
   gentle attack -> mid-note crescendo swell -> tapered tail fade, plus section balance.
3. Tension / Chest-Resonance Curve (sample domain parallel multi-band + warm harmonics):
   pushes chest body & vocal-fold adduction upward on choruses/climaxes for a firmer,
   thicker tone while keeping verses intimate and relaxed.
4. Targeted Falsetto / Breathy Head-Voice (`pyworld` spectral envelope + aperiodicity
   resynthesis strictly on selected delicate high notes, crossfaded cleanly) plus
   deterministic subtle pre-phrase organic breaths.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import re
from pathlib import Path
from typing import Any

import numpy as np
import pyworld as pw
import soundfile as sf
from scipy.ndimage import gaussian_filter1d
from scipy.signal import butter, resample_poly, sosfiltfilt

SR = 24000
HOP = 480  # 20 ms (50 Hz) frame rate matching SoulX-Singer DataProcessor


PROFILES: dict[str, dict[str, Any]] = {
    "natural": {
        "attack_dip_db": 2.8,
        "mid_swell_db": 1.6,
        "tail_drop_db": 4.0,
        "phrase_end_extra_db": 1.0,
        "min_long_dur": 0.48,
        "section_loudness_db": {
            "v1": -1.0,
            "v2": -0.8,
            "pre": -0.2,
            "ch1": 0.7,
            "ch2": 1.1,
            "ch3": 1.3,
            "br": 1.0,
            "out": -1.3,
        },
        "section_tension": {
            "v1": 0.28,
            "v2": 0.34,
            "pre": 0.48,
            "ch1": 0.78,
            "ch2": 0.84,
            "ch3": 0.88,
            "br": 0.86,
            "out": 0.24,
        },
        "falsetto_h1_db": 2.8,
        "falsetto_bite_cut_db": -3.8,
        "falsetto_ap_boost": 0.24,
        "falsetto_gain_db": -1.4,
        "falsetto_max_auto": 8,
        "vibrato_depth_st": 0.20,
        "vibrato_rate_hz": 5.3,
        "breath_db": -36.0,
    },
    "intimate_breathy": {
        "attack_dip_db": 3.2,
        "mid_swell_db": 1.3,
        "tail_drop_db": 4.8,
        "phrase_end_extra_db": 1.2,
        "min_long_dur": 0.45,
        "section_loudness_db": {
            "v1": -1.4,
            "v2": -1.1,
            "pre": -0.4,
            "ch1": 0.4,
            "ch2": 0.7,
            "ch3": 0.8,
            "br": 0.6,
            "out": -1.8,
        },
        "section_tension": {
            "v1": 0.18,
            "v2": 0.22,
            "pre": 0.34,
            "ch1": 0.56,
            "ch2": 0.62,
            "ch3": 0.65,
            "br": 0.60,
            "out": 0.16,
        },
        "falsetto_h1_db": 3.4,
        "falsetto_bite_cut_db": -4.6,
        "falsetto_ap_boost": 0.30,
        "falsetto_gain_db": -1.8,
        "falsetto_max_auto": 12,
        "vibrato_depth_st": 0.16,
        "vibrato_rate_hz": 5.1,
        "breath_db": -34.0,
    },
    "chest_power": {
        "attack_dip_db": 2.2,
        "mid_swell_db": 2.0,
        "tail_drop_db": 3.2,
        "phrase_end_extra_db": 0.8,
        "min_long_dur": 0.50,
        "section_loudness_db": {
            "v1": -0.8,
            "v2": -0.5,
            "pre": 0.0,
            "ch1": 1.0,
            "ch2": 1.4,
            "ch3": 1.6,
            "br": 1.5,
            "out": -1.0,
        },
        "section_tension": {
            "v1": 0.42,
            "v2": 0.48,
            "pre": 0.62,
            "ch1": 0.90,
            "ch2": 0.94,
            "ch3": 0.96,
            "br": 0.95,
            "out": 0.36,
        },
        "falsetto_h1_db": 2.4,
        "falsetto_bite_cut_db": -3.2,
        "falsetto_ap_boost": 0.18,
        "falsetto_gain_db": -1.0,
        "falsetto_max_auto": 5,
        "vibrato_depth_st": 0.24,
        "vibrato_rate_hz": 5.5,
        "breath_db": -38.0,
    },
    "raw": {},
}


def midi_to_hz(midi: float) -> float:
    return float(440.0 * (2.0 ** ((midi - 69.0) / 12.0)))


def _infer_section_kind(seg_index: str) -> str:
    idx = (seg_index or "").lower()
    if idx.startswith("pre"):
        return "pre"
    if idx.startswith("ch3") or idx.startswith("chorus3"):
        return "ch3"
    if idx.startswith("ch2") or idx.startswith("chorus2"):
        return "ch2"
    if idx.startswith("ch") or idx.startswith("chorus"):
        return "ch1"
    if idx.startswith("br"):
        return "br"
    if idx.startswith("out"):
        return "out"
    if idx.startswith("v2"):
        return "v2"
    return "v1"


def _apply_sos(audio: np.ndarray, sos: np.ndarray) -> np.ndarray:
    return sosfiltfilt(sos, audio.astype(np.float64)).astype(np.float64)


def _smooth_1d(arr: np.ndarray, sr: int, win_ms: float) -> np.ndarray:
    sigma = max(1.0, (win_ms * 0.001 * sr) / 3.0)
    return gaussian_filter1d(arr.astype(np.float64), sigma=sigma, mode="nearest")


def _split_optional_floats(seg: dict, key: str, n_tokens: int) -> list[float | None]:
    raw = seg.get(key)
    if raw is None:
        return [None] * n_tokens
    if isinstance(raw, str):
        vals = raw.split()
    elif isinstance(raw, list):
        vals = raw
    else:
        return [None] * n_tokens
    out: list[float | None] = []
    for i in range(n_tokens):
        if i < len(vals):
            try:
                out.append(float(vals[i]))
            except (TypeError, ValueError):
                out.append(None)
        else:
            out.append(None)
    return out


def _parse_notes(meta: list[dict], falsetto_mode: str = "auto", profile_cfg: dict | None = None) -> list[dict[str, Any]]:
    """Flatten segment metadata into sample-agnostic note events with context & expression flags."""
    notes: list[dict[str, Any]] = []
    voiced_midis: list[int] = []

    for seg_i, seg in enumerate(meta):
        t0_seg = float(seg["time"][0]) / 1000.0
        durs = [float(x) for x in seg["duration"].split()]
        pitches = [int(x) for x in seg["note_pitch"].split()]
        texts = seg.get("text", "").split()
        sec_kind = _infer_section_kind(seg.get("index", ""))
        opt_tension = _split_optional_floats(seg, "tension", len(durs))
        opt_loud = _split_optional_floats(seg, "loudness_db", len(durs))
        opt_fal = _split_optional_floats(seg, "falsetto", len(durs))

        cur = t0_seg
        for i, (d, p) in enumerate(zip(durs, pitches)):
            if p > 0:
                voiced_midis.append(p)
            notes.append(
                {
                    "seg_i": seg_i,
                    "seg_index": seg.get("index", f"seg_{seg_i}"),
                    "section": sec_kind,
                    "t0": cur,
                    "t1": cur + d,
                    "dur": d,
                    "pitch": p,
                    "text": texts[i] if i < len(texts) else "",
                    "explicit_tension": opt_tension[i],
                    "explicit_loudness_db": opt_loud[i],
                    "explicit_falsetto": opt_fal[i],
                    "falsetto": False,
                }
            )
            cur += d

    # Annotate phrase boundaries and neighboring pitches
    for idx, n in enumerate(notes):
        prev_p = notes[idx - 1]["pitch"] if idx > 0 else 0
        next_p = notes[idx + 1]["pitch"] if idx + 1 < len(notes) else 0
        prev_rest = notes[idx - 1]["dur"] if (idx > 0 and prev_p == 0) else 0.0
        n["prev_pitch"] = prev_p
        n["next_pitch"] = next_p
        n["is_phrase_start"] = n["pitch"] > 0 and prev_p == 0
        n["is_major_phrase_start"] = n["pitch"] > 0 and (idx == 0 or (prev_p == 0 and prev_rest >= 0.30))
        n["is_phrase_end"] = n["pitch"] > 0 and next_p == 0

    # Resolve falsetto targets
    if falsetto_mode != "off" and voiced_midis:
        med_midi = float(np.median(voiced_midis))
        tender_midis = [n["pitch"] for n in notes if n["pitch"] > 0 and n["section"] in {"pre", "v1", "v2", "out"}]
        tender_p90 = int(round(np.percentile(tender_midis, 90))) if tender_midis else int(round(np.percentile(voiced_midis, 85)))
        auto_thresh = max(int(round(med_midi)) + 2, tender_p90)
        max_auto = int((profile_cfg or PROFILES["natural"]).get("falsetto_max_auto", 8))

        auto_candidates: list[tuple[int, float, int]] = []
        for idx, n in enumerate(notes):
            if n["pitch"] <= 0:
                continue
            exp_f = n["explicit_falsetto"]
            if exp_f is not None:
                n["falsetto"] = exp_f > 0.5
                continue
            if falsetto_mode == "auto":
                # Target delicate sustained top notes in tender sections (Pre-Chorus / Verse / Outro),
                # leaving Chorus/Bridge main belts full chest unless explicitly marked.
                if n["section"] in {"pre", "v1", "v2", "out"} and n["pitch"] >= auto_thresh and n["dur"] >= 0.42:
                    sec_bonus = 0.8 if n["section"] in {"pre", "out"} else 0.0
                    score = (n["pitch"] - auto_thresh) * 2.0 + min(n["dur"], 1.5) + sec_bonus + (0.6 if n["is_phrase_end"] else 0.0)
                    auto_candidates.append((idx, score, n["seg_i"]))

        # Select top candidates spread cleanly without consecutive collisions
        auto_candidates.sort(key=lambda x: x[1], reverse=True)
        chosen: list[int] = []
        for idx, _sc, _si in auto_candidates:
            if any(abs(idx - c) <= 2 for c in chosen):
                continue
            chosen.append(idx)
            notes[idx]["falsetto"] = True
            if len(chosen) >= max_auto:
                break

    return notes


_STRONG_UNVOICED_2 = ("ch", "sh", "zh")
_STRONG_UNVOICED_1 = set("csxqfhkp t".replace(" ", ""))
_UNASPIRATED_PLOSIVE_1 = set("bdgjz")


def _unvoiced_onset_ms(phoneme_tok: str) -> float:
    """Return initial consonant unvoiced protection window (ms) for Mandarin phonemes."""
    if not phoneme_tok.startswith("zh_"):
        return 0.0
    body = re.sub(r"[1-5]$", "", phoneme_tok[3:].lower())
    if not body:
        return 0.0
    if body.startswith(_STRONG_UNVOICED_2):
        return 60.0
    if body[0] in _STRONG_UNVOICED_1:
        return 60.0
    if body[0] in _UNASPIRATED_PLOSIVE_1:
        return 40.0
    return 0.0


def build_expressive_f0_for_segment(
    seg: dict,
    sr: int = SR,
    hop: int = HOP,
    profile: str = "natural",
    protect_unvoiced_consonants: bool = True,
) -> str:
    """Build frame-level expressive F0 contour (Hz, 20 ms hop) matching SoulX-Singer DataProcessor.

    Adds voiceless consonant onset protection (`0.0 Hz` unvoiced guard), human onset pitch scoops,
    short legato glides, delayed vibrato on sustained notes (>= 0.65s), and phrase-end releases.
    """
    cfg = PROFILES.get(profile, PROFILES["natural"])
    vib_depth = float(cfg.get("vibrato_depth_st", 0.20))
    vib_rate = float(cfg.get("vibrato_rate_hz", 5.3))

    durs = [float(x) for x in seg["duration"].split()]
    pitches = [int(x) for x in seg["note_pitch"].split()]
    phonemes = seg.get("phoneme", "").split()
    opt_fal = _split_optional_floats(seg, "falsetto", len(durs))

    total_dur = float(sum(durs))
    # Guarantee >= DataProcessor int(total_dur * sr / hop) frames so mel2note is never truncated
    n_frames = max(1, int(np.ceil(total_dur * sr / hop)) + 1)
    f0_midi = np.zeros(n_frames, dtype=np.float64)
    voiced = np.zeros(n_frames, dtype=bool)

    dt = hop / float(sr)  # 0.02s per frame
    t_cur = 0.0
    note_spans: list[tuple[int, int, int, bool, bool, bool, int]] = []

    for i, (d, p) in enumerate(zip(durs, pitches)):
        a = int(np.round(t_cur / dt))
        b = int(np.round((t_cur + d) / dt))
        a = max(0, min(a, n_frames))
        b = max(a, min(b, n_frames))
        prev_p = pitches[i - 1] if i > 0 else 0
        next_p = pitches[i + 1] if i + 1 < len(pitches) else 0
        is_fal = opt_fal[i] is not None and opt_fal[i] > 0.5
        if p > 0 and b > a:
            n_tot = b - a
            uv_frames = 0
            if protect_unvoiced_consonants and i < len(phonemes):
                uv_ms = _unvoiced_onset_ms(phonemes[i])
                if uv_ms > 0.0:
                    uv_frames = int(round((uv_ms / 1000.0) / dt))
                    uv_frames = min(uv_frames, max(0, int(0.30 * n_tot)), max(0, n_tot - 3))
            v_a = a + uv_frames
            f0_midi[v_a:b] = float(p)
            voiced[v_a:b] = True
            is_start = prev_p == 0 or (p - prev_p >= 3)
            is_end = next_p == 0
            note_spans.append((v_a, b, p, is_start, is_end, is_fal, uv_frames))
        t_cur += d

    # Apply human pitch inflections note by note strictly inside voiced vowel span [v_a, b)
    for span_i, (a, b, p, is_start, is_end, is_fal, uv_frames) in enumerate(note_spans):
        n_len = b - a
        dur_note = n_len * dt

        # 1. Onset pitch scoop (phrase starts & upward leaps >= 3 st)
        if is_start and n_len >= 4:
            scoop_frames = min(max(3, int(round(0.08 / dt))), max(2, int(0.28 * n_len)))
            scoop_st = -0.65 if is_fal else -0.55
            k = np.arange(scoop_frames, dtype=np.float64) / float(scoop_frames)
            f0_midi[a : a + scoop_frames] += scoop_st * 0.5 * (1.0 + np.cos(np.pi * k))

        # 2. Legato glide across consecutive voiced notes (only when onset is not unvoiced consonant)
        if span_i > 0 and uv_frames == 0:
            pa, pb, pp, _, _, _, _ = note_spans[span_i - 1]
            if pb == a and 1 <= abs(p - pp) <= 7 and (pb - pa) >= 4 and n_len >= 4:
                # 1 frame pre-slide, 1 frame post-slide
                f0_midi[pb - 1] = 0.72 * pp + 0.28 * p
                f0_midi[a] = 0.35 * pp + 0.65 * p

        # 3. Delayed natural vibrato on sustained notes (>= 0.65s)
        if dur_note >= 0.65:
            onset_delay = min(int(round(0.28 / dt)), int(0.42 * n_len))
            tail_taper = min(int(round(0.12 / dt)), max(2, int(0.20 * n_len)))
            if n_len - onset_delay > tail_taper + 2:
                idx = np.arange(n_len, dtype=np.float64)
                t_rel = idx * dt
                ramp_in = np.clip((idx - onset_delay) / max(4.0, 0.14 / dt), 0.0, 1.0)
                ramp_out = np.clip((n_len - 1 - idx) / max(2.0, tail_taper), 0.0, 1.0)
                env = np.sin(0.5 * np.pi * ramp_in) * np.sin(0.5 * np.pi * ramp_out)
                depth = (vib_depth * 0.70) if is_fal else vib_depth
                f0_midi[a:b] += depth * env * np.sin(2.0 * np.pi * vib_rate * t_rel)

        # 4. Phrase-end release pitch dip on long ending notes
        if is_end and dur_note >= 0.45 and n_len >= 6:
            rel_frames = min(4, max(2, int(0.14 * n_len)))
            k = np.linspace(0.0, 1.0, rel_frames)
            f0_midi[b - rel_frames : b] -= 0.16 * (k ** 1.5)

    hz = np.zeros(n_frames, dtype=np.float64)
    hz[voiced] = 440.0 * (2.0 ** ((f0_midi[voiced] - 69.0) / 12.0))
    return " ".join(f"{v:.1f}" if v > 0 else "0.0" for v in hz)


def build_expressive_f0_for_meta(
    meta: list[dict],
    sr: int = SR,
    hop: int = HOP,
    profile: str = "natural",
    protect_unvoiced_consonants: bool = True,
) -> list[dict]:
    out = copy.deepcopy(meta)
    for seg in out:
        seg["f0"] = build_expressive_f0_for_segment(
            seg,
            sr=sr,
            hop=hop,
            profile=profile,
            protect_unvoiced_consonants=protect_unvoiced_consonants,
        )
    return out


def apply_loudness_contour(
    y: np.ndarray,
    sr: int,
    notes: list[dict[str, Any]],
    profile_cfg: dict[str, Any],
) -> np.ndarray:
    """Shape note-level dynamics: soft attack -> mid-note swell -> tail fade + section arc."""
    n_samp = len(y)
    gain_db = np.zeros(n_samp, dtype=np.float64)

    sec_db_map: dict[str, float] = profile_cfg["section_loudness_db"]
    attack_dip = float(profile_cfg["attack_dip_db"])
    mid_swell = float(profile_cfg["mid_swell_db"])
    tail_drop = float(profile_cfg["tail_drop_db"])
    end_extra = float(profile_cfg["phrase_end_extra_db"])
    min_long = float(profile_cfg["min_long_dur"])

    for note in notes:
        a = max(0, int(round(note["t0"] * sr)))
        b = min(n_samp, int(round(note["t1"] * sr)))
        if b <= a:
            continue
        sec_offset = float(sec_db_map.get(note["section"], 0.0))
        if note["pitch"] <= 0:
            gain_db[a:b] = sec_offset - 2.0
            continue

        if note["explicit_loudness_db"] is not None:
            gain_db[a:b] = float(note["explicit_loudness_db"])
            continue

        dur = note["dur"]
        m = b - a
        u = np.linspace(0.0, 1.0, m, dtype=np.float64)
        note_curve = np.full(m, sec_offset, dtype=np.float64)

        if dur >= min_long:
            # Smoothly scale dynamic depth with sustain length
            depth = min(1.0, max(0.35, (dur - 0.35) / 0.65))
            a_dip = attack_dip * depth
            m_swell = mid_swell * depth
            t_drop = (tail_drop + (end_extra if note["is_phrase_end"] else 0.0)) * depth

            atk_mask = u < 0.20
            mid_mask = (u >= 0.20) & (u < 0.62)
            tail_mask = u >= 0.62

            if np.any(atk_mask):
                p = u[atk_mask] / 0.20
                note_curve[atk_mask] += -a_dip * 0.5 * (1.0 + np.cos(np.pi * p))
            if np.any(mid_mask):
                p = (u[mid_mask] - 0.20) / 0.42
                note_curve[mid_mask] += m_swell * np.sin(np.pi * p)
            if np.any(tail_mask):
                p = (u[tail_mask] - 0.62) / 0.38
                note_curve[tail_mask] += -t_drop * 0.5 * (1.0 - np.cos(np.pi * p))
        else:
            # Subtle breath-like ease on short phrase starts/ends
            if note["is_phrase_start"] and m >= int(0.03 * sr):
                k = np.linspace(0.0, 1.0, min(m, int(0.035 * sr)))
                note_curve[: len(k)] += -1.5 * (1.0 - k)
            if note["is_phrase_end"] and m >= int(0.06 * sr):
                k = np.linspace(0.0, 1.0, min(m, int(0.065 * sr)))
                note_curve[-len(k) :] += -1.6 * k

        gain_db[a:b] = note_curve

    gain_db = _smooth_1d(gain_db, sr, win_ms=34.0)
    gain_lin = 10.0 ** (gain_db / 20.0)
    out = y.astype(np.float64) * gain_lin

    # Keep total integrated dry RMS matched to input so mix targets remain predictable
    in_rms = float(np.sqrt(np.mean(y.astype(np.float64) ** 2)) + 1e-12)
    out_rms = float(np.sqrt(np.mean(out ** 2)) + 1e-12)
    out *= in_rms / out_rms
    return out.astype(np.float32)


def apply_tension_curve(
    y: np.ndarray,
    sr: int,
    notes: list[dict[str, Any]],
    profile_cfg: dict[str, Any],
) -> np.ndarray:
    """Apply continuous vocal Tension & Chest-Resonance sculpting without touching consonants."""
    n_samp = len(y)
    sec_t_map: dict[str, float] = profile_cfg["section_tension"]

    voiced_midis = [n["pitch"] for n in notes if n["pitch"] > 0]
    med_midi = float(np.median(voiced_midis)) if voiced_midis else 60.0

    tension = np.full(n_samp, 0.35, dtype=np.float64)
    for note in notes:
        a = max(0, int(round(note["t0"] * sr)))
        b = min(n_samp, int(round(note["t1"] * sr)))
        if b <= a:
            continue
        base_t = float(sec_t_map.get(note["section"], 0.40))
        if note["pitch"] <= 0:
            tension[a:b] = base_t
            continue
        if note["explicit_tension"] is not None:
            tension[a:b] = float(np.clip(note["explicit_tension"], 0.0, 1.0))
            continue

        # Falsetto relaxes chest tension; high chest notes in chorus/bridge lift tension
        if note["falsetto"]:
            val = max(0.10, base_t - 0.30)
            tension[a:b] = val
        else:
            pitch_lift = np.clip((note["pitch"] - med_midi) * 0.025, -0.05, 0.14)
            m = b - a
            u = np.linspace(0.0, 1.0, m, dtype=np.float64)
            swell = 0.08 * np.sin(np.pi * u) if note["dur"] >= 0.45 else 0.0
            tension[a:b] = np.clip(base_t + pitch_lift + swell, 0.05, 1.0)

    tension = np.clip(_smooth_1d(tension, sr, win_ms=55.0), 0.0, 1.0)

    x = y.astype(np.float64)
    # Parallel zero-phase chest & adduction bands
    chest_band = _apply_sos(x, butter(2, [145.0, 320.0], btype="bandpass", fs=sr, output="sos"))
    adduct_band = _apply_sos(x, butter(2, [1100.0, 3600.0], btype="bandpass", fs=sr, output="sos"))
    sat_src = _apply_sos(x, butter(2, [180.0, 4200.0], btype="bandpass", fs=sr, output="sos"))

    # Soft asymmetric tube-like chest harmonic saturation normalized to sat_src RMS
    src_rms = float(np.sqrt(np.mean(sat_src ** 2)) + 1e-9)
    norm = sat_src / (2.5 * src_rms)
    sat = np.tanh(norm * 2.2) + 0.12 * (norm ** 2)
    sat -= float(np.mean(sat))
    sat_rms = float(np.sqrt(np.mean(sat ** 2)) + 1e-9)
    sat_harm = (sat * (src_rms / sat_rms)) - sat_src

    # Map tension [0..1] to dB deltas and harmonic saturation blend
    chest_db = -0.6 + 2.9 * tension       # -0.6 dB (relaxed) -> +2.3 dB (chest push)
    adduct_db = -1.8 + 4.4 * tension      # -1.8 dB (soft) -> +2.6 dB (focused firm core)
    chest_delta = (10.0 ** (chest_db / 20.0)) - 1.0
    adduct_delta = (10.0 ** (adduct_db / 20.0)) - 1.0
    sat_mix = 0.42 * (np.maximum(0.0, (tension - 0.35) / 0.65) ** 1.35)

    out = x + chest_delta * chest_band + adduct_delta * adduct_band + sat_mix * sat_harm

    in_rms = float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    out_rms = float(np.sqrt(np.mean(out ** 2)) + 1e-12)
    out *= in_rms / out_rms
    return out.astype(np.float32)


def apply_falsetto_zones(
    y: np.ndarray,
    sr: int,
    notes: list[dict[str, Any]],
    profile_cfg: dict[str, Any],
) -> tuple[np.ndarray, list[dict[str, Any]]]:
    """Resynthesize selected delicate high notes into airy, floating falsetto via pyworld."""
    src = y.astype(np.float64)
    out = src.copy()
    falsetto_log: list[dict[str, Any]] = []

    h1_pow = 10.0 ** (float(profile_cfg["falsetto_h1_db"]) / 10.0)
    bite_pow = 10.0 ** (float(profile_cfg["falsetto_bite_cut_db"]) / 10.0)
    ap_boost = float(profile_cfg["falsetto_ap_boost"])
    gain_lin = 10.0 ** (float(profile_cfg["falsetto_gain_db"]) / 20.0)

    pad_sec = 0.045
    fade_sec = 0.032

    for note in notes:
        if not note.get("falsetto"):
            continue
        a_core = max(0, int(round(note["t0"] * sr)))
        b_core = min(len(out), int(round(note["t1"] * sr)))
        a = max(0, int(round((note["t0"] - pad_sec) * sr)))
        b = min(len(out), int(round((note["t1"] + pad_sec) * sr)))
        if b - a < int(0.18 * sr):
            continue

        # Always read from the immutable dry source so adjacent falsetto windows never double-vocode
        seg_x = src[a:b]
        f0, t = pw.harvest(seg_x, sr, frame_period=10.0)
        if np.sum(f0 > 0) < 4:
            continue

        sp = pw.cheaptrick(seg_x, f0, t, sr)
        ap = pw.d4c(seg_x, f0, t, sr)
        freqs = np.linspace(0.0, sr * 0.5, sp.shape[1])

        sp_mod = sp.copy()
        ap_mod = ap.copy()
        for fi, f_val in enumerate(f0):
            if f_val <= 0:
                continue
            # Smooth fundamental weight around H1
            h1_w = np.exp(-0.5 * ((freqs - f_val) / max(35.0, 0.35 * f_val)) ** 2)
            # Soften upper chest harmonic bite (2*F0 .. 3.8 kHz)
            bite_w = np.where(
                (freqs >= 1.6 * f_val) & (freqs <= 4200.0),
                np.sin(np.pi * np.clip((freqs - 1.6 * f_val) / max(200.0, 4200.0 - 1.6 * f_val), 0.0, 1.0)),
                0.0,
            )
            sp_mod[fi] *= (1.0 + (h1_pow - 1.0) * h1_w) * (1.0 + (bite_pow - 1.0) * bite_w)

            # Raise glottal breathiness in 2.2 - 9 kHz
            air_w = np.where(
                (freqs >= 2000.0) & (freqs <= 9500.0),
                np.sin(np.pi * np.clip((freqs - 2000.0) / 7500.0, 0.0, 1.0)),
                0.0,
            )
            ap_mod[fi] = np.clip(ap_mod[fi] + ap_boost * air_w, 0.0, 0.78)

        y_fal = pw.synthesize(f0, sp_mod, ap_mod, sr, frame_period=10.0)
        if len(y_fal) < len(seg_x):
            y_fal = np.pad(y_fal, (0, len(seg_x) - len(y_fal)))
        else:
            y_fal = y_fal[: len(seg_x)]

        if not np.all(np.isfinite(y_fal)):
            continue

        rms_in = float(np.sqrt(np.mean(seg_x ** 2)) + 1e-12)
        rms_out = float(np.sqrt(np.mean(y_fal ** 2)) + 1e-12)
        y_fal = y_fal * (rms_in / rms_out) * gain_lin

        # Gentle airy onset bloom inside the note core
        onset_n = min(b_core - a_core, int(0.025 * sr))
        core_off = a_core - a
        if onset_n > 8 and core_off >= 0:
            y_fal[core_off : core_off + onset_n] *= np.linspace(0.76, 1.0, onset_n)

        # Raised-cosine crossfade mask across padded slice
        n_fade = min(int(round(fade_sec * sr)), len(seg_x) // 3)
        blend = np.ones(len(seg_x), dtype=np.float64)
        if n_fade > 1:
            ramp = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, n_fade)))
            blend[:n_fade] = ramp
            blend[-n_fade:] = ramp[::-1]

        out[a:b] = blend * y_fal + (1.0 - blend) * out[a:b]
        falsetto_log.append(
            {
                "seg_index": note["seg_index"],
                "text": note["text"],
                "pitch": note["pitch"],
                "t0": round(note["t0"], 3),
                "t1": round(note["t1"], 3),
            }
        )

    return out.astype(np.float32), falsetto_log


def _load_real_breath_clips(breath_samples_dir: Path | None, target_sr: int) -> list[np.ndarray]:
    if not breath_samples_dir:
        return []
    bdir = Path(breath_samples_dir)
    if not bdir.is_dir():
        return []
    clips: list[np.ndarray] = []
    for wav_p in sorted(bdir.glob("*.wav")):
        try:
            clip, b_sr = sf.read(wav_p, dtype="float32")
        except Exception:
            continue
        if clip.ndim > 1:
            clip = clip.mean(axis=1)
        if len(clip) < int(0.06 * b_sr):
            continue
        if b_sr != target_sr:
            g = math.gcd(int(target_sr), int(b_sr))
            clip = resample_poly(clip.astype(np.float64), int(target_sr) // g, int(b_sr) // g)
        else:
            clip = clip.astype(np.float64)
        clips.append(clip)
    return clips


def add_subtle_breaths(
    y: np.ndarray,
    sr: int,
    notes: list[dict[str, Any]],
    breath_db: float = -36.0,
    breath_samples_dir: Path | None = None,
) -> tuple[np.ndarray, int, str]:
    """Inject quiet natural pre-phrase breath inhales strictly inside rests before phrase starts."""
    if breath_db <= -60.0:
        return y, 0, "disabled"

    out = y.astype(np.float64).copy()
    voiced_mask = np.zeros(len(out), dtype=bool)
    for n in notes:
        if n["pitch"] > 0:
            a = max(0, int(round(n["t0"] * sr)))
            b = min(len(out), int(round(n["t1"] * sr)))
            voiced_mask[a:b] = True

    vocal_rms = float(np.sqrt(np.mean(out[voiced_mask] ** 2))) if np.any(voiced_mask) else float(np.sqrt(np.mean(out ** 2)))
    target_rms = vocal_rms * (10.0 ** (breath_db / 20.0))

    real_clips = _load_real_breath_clips(breath_samples_dir, sr)
    breath_source = "real_samples" if real_clips else "synthetic_noise"

    sos_bp = butter(2, [850.0, 4200.0], btype="bandpass", fs=sr, output="sos")
    sos_form = butter(2, [1500.0, 2200.0], btype="bandpass", fs=sr, output="sos")
    rng = np.random.default_rng(42)

    count = 0
    for n in notes:
        if not n["is_major_phrase_start"]:
            continue
        gap = 0.018
        if real_clips:
            base_clip = real_clips[count % len(real_clips)].copy()
            m = len(base_clip)
            b_end = int(round((n["t0"] - gap) * sr))
            b_start = b_end - m
            if b_start < 0 or b_end > len(out):
                continue
            pre_rms = float(np.sqrt(np.mean(out[b_start:b_end] ** 2)))
            if pre_rms > target_rms * 2.5:
                continue
            fade = min(int(round(0.015 * sr)), m // 4)
            if fade > 1:
                ramp = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, fade)))
                base_clip[:fade] *= ramp
                base_clip[-fade:] *= ramp[::-1]
            jitter_db = float(rng.uniform(-1.5, 1.5))
            b_rms = float(np.sqrt(np.mean(base_clip ** 2)) + 1e-12)
            out[b_start:b_end] += base_clip * ((target_rms * (10.0 ** (jitter_db / 20.0))) / b_rms)
        else:
            dur_b = 0.145
            b_end = int(round((n["t0"] - gap) * sr))
            b_start = b_end - int(round(dur_b * sr))
            if b_start < 0 or b_end > len(out):
                continue
            # Only insert if preceding space is genuinely quiet so we never step on vocal tails
            pre_rms = float(np.sqrt(np.mean(out[b_start:b_end] ** 2)))
            if pre_rms > target_rms * 2.5:
                continue

            m = b_end - b_start
            noise = rng.standard_normal(m)
            filtered = _apply_sos(noise, sos_bp) + 0.65 * _apply_sos(noise, sos_form)
            u = np.linspace(0.0, 1.0, m, dtype=np.float64)
            # Asymmetric inhale swell (soft start, gentle peak ~65%, fast quiet close before consonant)
            env = np.where(u < 0.65, np.sin(0.5 * np.pi * (u / 0.65)), np.cos(0.5 * np.pi * ((u - 0.65) / 0.35)))
            breath = filtered * env
            b_rms = float(np.sqrt(np.mean(breath ** 2)) + 1e-12)
            out[b_start:b_end] += breath * (target_rms / b_rms)
        count += 1

    return out.astype(np.float32), count, breath_source


def analyze_vocal_expression(y: np.ndarray, sr: int, meta: list[dict]) -> dict[str, Any]:
    """Measure long-note attack/mid/tail loudness arch and chorus-vs-verse tension shift."""
    notes = _parse_notes(meta, falsetto_mode="off")
    atk_vals, mid_vals, tail_vals = [], [], []
    verse_rms, chorus_rms = [], []
    verse_spec_ratio, chorus_spec_ratio = [], []

    for n in notes:
        if n["pitch"] <= 0:
            continue
        a = max(0, int(round(n["t0"] * sr)))
        b = min(len(y), int(round(n["t1"] * sr)))
        if b - a < int(0.08 * sr):
            continue
        seg = y[a:b].astype(np.float64)
        note_rms = float(np.sqrt(np.mean(seg ** 2)) + 1e-12)

        if n["section"] in {"v1", "v2", "out"}:
            verse_rms.append(note_rms)
        elif n["section"] in {"ch1", "ch2", "ch3", "br"}:
            chorus_rms.append(note_rms)

        if n["dur"] >= 0.48:
            m = len(seg)
            r_atk = float(np.sqrt(np.mean(seg[: max(1, int(0.20 * m))] ** 2)) + 1e-12)
            r_mid = float(np.sqrt(np.mean(seg[int(0.25 * m) : max(int(0.25 * m) + 1, int(0.60 * m))] ** 2)) + 1e-12)
            r_tail = float(np.sqrt(np.mean(seg[int(0.68 * m) :] ** 2)) + 1e-12)
            atk_vals.append(20.0 * np.log10(r_atk / note_rms))
            mid_vals.append(20.0 * np.log10(r_mid / note_rms))
            tail_vals.append(20.0 * np.log10(r_tail / note_rms))

    # Spectral presence ratio (1.1-3.6 kHz vs 80-500 Hz) for verse vs chorus
    for seg in meta:
        a = max(0, int(round(seg["time"][0] / 1000.0 * sr)))
        b = min(len(y), int(round(seg["time"][1] / 1000.0 * sr)))
        if b - a < int(0.5 * sr):
            continue
        sy = y[a:b].astype(np.float64)
        S = np.abs(np.fft.rfft(sy)) ** 2
        freqs = np.fft.rfftfreq(len(sy), d=1.0 / sr)
        low_e = float(np.sum(S[(freqs >= 80) & (freqs < 500)]) + 1e-18)
        hi_e = float(np.sum(S[(freqs >= 1100) & (freqs < 3600)]) + 1e-18)
        ratio_db = 10.0 * np.log10(hi_e / low_e)
        sec = _infer_section_kind(seg.get("index", ""))
        if sec in {"v1", "v2", "out"}:
            verse_spec_ratio.append(ratio_db)
        elif sec in {"ch1", "ch2", "ch3", "br"}:
            chorus_spec_ratio.append(ratio_db)

    v_rms_mean = float(np.mean(verse_rms)) if verse_rms else 0.0
    c_rms_mean = float(np.mean(chorus_rms)) if chorus_rms else 0.0
    vc_rms_db = 20.0 * np.log10((c_rms_mean + 1e-12) / (v_rms_mean + 1e-12)) if (verse_rms and chorus_rms) else 0.0
    vc_spec_shift = (float(np.mean(chorus_spec_ratio)) - float(np.mean(verse_spec_ratio))) if (verse_spec_ratio and chorus_spec_ratio) else 0.0

    return {
        "long_notes_count": len(atk_vals),
        "long_attack_rel_db": round(float(np.mean(atk_vals)), 2) if atk_vals else 0.0,
        "long_mid_rel_db": round(float(np.mean(mid_vals)), 2) if mid_vals else 0.0,
        "long_tail_rel_db": round(float(np.mean(tail_vals)), 2) if tail_vals else 0.0,
        "chorus_vs_verse_rms_db": round(float(vc_rms_db), 2),
        "chorus_vs_verse_pres_tilt_db": round(float(vc_spec_shift), 2),
        "peak_dbfs": round(float(20.0 * np.log10(np.max(np.abs(y)) + 1e-12)), 2),
        "all_finite": bool(np.all(np.isfinite(y))),
    }


def humanize_vocal(
    y: np.ndarray,
    sr: int,
    meta: list[dict],
    profile: str = "natural",
    falsetto_mode: str = "auto",
    breath_db: float | None = None,
    enable_breaths: bool = True,
    breath_samples_dir: Path | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Run full humanization pipeline on a mono dry vocal signal."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown humanize profile '{profile}'. Choices: {list(PROFILES.keys())}")

    before_metrics = analyze_vocal_expression(y, sr, meta)
    if profile == "raw":
        return y.astype(np.float32), {
            "profile": "raw",
            "before": before_metrics,
            "after": before_metrics,
            "falsetto_notes": [],
            "breaths_added": 0,
            "breath_source": "disabled",
        }

    cfg = PROFILES[profile]
    notes = _parse_notes(meta, falsetto_mode=falsetto_mode, profile_cfg=cfg)

    # 1. Targeted Falsetto / Head-Voice (spectral envelope + aperiodicity on delicate high notes)
    work, falsetto_log = apply_falsetto_zones(y, sr, notes, cfg) if falsetto_mode != "off" else (y.astype(np.float32), [])

    # 2. Tension / Chest-Resonance Curve (warm chest body + vocal fold adduction + harmonic density)
    work = apply_tension_curve(work, sr, notes, cfg)

    # 3. Note-Aware Long-Note Loudness Arch (soft attack -> mid swell -> tail taper)
    work = apply_loudness_contour(work, sr, notes, cfg)

    # 4. Subtle Organic Pre-Phrase Breaths (prefer same-voice extracted breath samples)
    b_level = float(cfg["breath_db"]) if breath_db is None else float(breath_db)
    n_breaths = 0
    breath_source = "disabled"
    if enable_breaths and b_level > -60.0:
        work, n_breaths, breath_source = add_subtle_breaths(
            work,
            sr,
            notes,
            breath_db=b_level,
            breath_samples_dir=breath_samples_dir,
        )

    # Soft safety ceiling below 0 dBFS so intermediate WAV never clips
    pk = float(np.max(np.abs(work)))
    if pk > 0.94:
        work = (work * (0.94 / pk)).astype(np.float32)

    after_metrics = analyze_vocal_expression(work, sr, meta)
    report = {
        "profile": profile,
        "falsetto_mode": falsetto_mode,
        "before": before_metrics,
        "after": after_metrics,
        "falsetto_notes": falsetto_log,
        "breaths_added": n_breaths,
        "breath_source": breath_source,
    }
    return work.astype(np.float32), report


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply human-like expression (dynamics, tension, falsetto, breaths) to SoulX dry vocals.")
    parser.add_argument("--in-wav", required=False, help="Input 24 kHz dry vocal WAV")
    parser.add_argument("--target-meta", required=True, help="Target metadata JSON (02_*_target_metadata.json)")
    parser.add_argument("--out-wav", required=False, help="Output humanized WAV")
    parser.add_argument("--profile", default="natural", choices=list(PROFILES.keys()))
    parser.add_argument("--falsetto-mode", default="auto", choices=["auto", "manual", "off"])
    parser.add_argument("--breath-db", type=float, default=None)
    parser.add_argument("--breath-dir", default=None, help="Directory of real extracted breath WAVs (auto-checks <in_wav_dir>/01_lead_breaths)")
    parser.add_argument("--no-breaths", action="store_true")
    parser.add_argument("--report-json", default=None)
    parser.add_argument("--emit-f0-meta", default=None, help="Write metadata JSON populated with expressive 50 Hz F0 curves for --control melody")
    parser.add_argument("--no-consonant-protect", action="store_true", help="Disable voiceless consonant onset F0=0 protection in --emit-f0-meta")
    args = parser.parse_args()

    meta = json.loads(Path(args.target_meta).read_text(encoding="utf-8"))

    if args.emit_f0_meta:
        f0_meta = build_expressive_f0_for_meta(
            meta,
            profile=args.profile,
            protect_unvoiced_consonants=not args.no_consonant_protect,
        )
        out_meta_p = Path(args.emit_f0_meta)
        out_meta_p.parent.mkdir(parents=True, exist_ok=True)
        out_meta_p.write_text(json.dumps(f0_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[humanizer] Wrote expressive F0 metadata -> {out_meta_p} ({len(f0_meta)} segments, consonant_protect={not args.no_consonant_protect})")

    if not args.in_wav or not args.out_wav:
        if args.emit_f0_meta:
            return
        parser.error("--in-wav and --out-wav are required unless only --emit-f0-meta is used")

    y, sr = sf.read(args.in_wav, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)

    breath_dir: Path | None = Path(args.breath_dir) if args.breath_dir else (Path(args.in_wav).resolve().parent / "01_lead_breaths")
    if not breath_dir.is_dir():
        breath_dir = None

    out, report = humanize_vocal(
        y,
        sr,
        meta,
        profile=args.profile,
        falsetto_mode=args.falsetto_mode,
        breath_db=args.breath_db,
        enable_breaths=not args.no_breaths,
        breath_samples_dir=breath_dir,
    )

    out_p = Path(args.out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_p, out, sr)

    b = report["before"]
    a = report["after"]
    print(f"=== VOCAL HUMANIZER ({args.profile}, falsetto={args.falsetto_mode}) ===")
    print(f"Input : {args.in_wav} -> Output: {out_p} (sr={sr}, finite={a['all_finite']}, peak={a['peak_dbfs']:.2f} dBFS)")
    print(f"Long-Note Arch ({a['long_notes_count']} notes >= 0.48s):")
    print(f"  Before: Attack={b['long_attack_rel_db']:+.2f} dB | Mid={b['long_mid_rel_db']:+.2f} dB | Tail={b['long_tail_rel_db']:+.2f} dB")
    print(f"  After : Attack={a['long_attack_rel_db']:+.2f} dB | Mid={a['long_mid_rel_db']:+.2f} dB | Tail={a['long_tail_rel_db']:+.2f} dB")
    print(f"Chorus vs Verse Shift:")
    print(f"  Before: RMS={b['chorus_vs_verse_rms_db']:+.2f} dB | MidPres(1.1-3.6k/Low)={b['chorus_vs_verse_pres_tilt_db']:+.2f} dB")
    print(f"  After : RMS={a['chorus_vs_verse_rms_db']:+.2f} dB | MidPres(1.1-3.6k/Low)={a['chorus_vs_verse_pres_tilt_db']:+.2f} dB")
    print(f"Falsetto Notes ({len(report['falsetto_notes'])}):")
    for fn in report["falsetto_notes"]:
        print(f"  - [{fn['seg_index']}] '{fn['text']}' MIDI={fn['pitch']} ({fn['t0']:.2f}s-{fn['t1']:.2f}s)")
    print(f"Organic Pre-Phrase Breaths Added: {report['breaths_added']} (source={report['breath_source']})")

    if args.report_json:
        rp = Path(args.report_json)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
