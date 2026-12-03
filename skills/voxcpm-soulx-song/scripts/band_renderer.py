#!/usr/bin/env python3
"""Cross-platform Stage 3 accompaniment renderer (`garageband` on macOS, `fluidsynth` fallback on Linux/Windows)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

SR = 48000

LOGIC_SAMPLER_DIR = Path("/Library/Application Support/Logic/Sampler Instruments")

INSTRUMENT_SPECS: dict[str, dict[str, Any]] = {
    "piano": {
        "description": "Concert Grand Piano (Steinway D-274 CAF on macOS / GM 0)",
        "gb_mode": "caf_steinway",
        "gm_program": 0,
        "channel": 0,
        "gain": 1.0,
    },
    "epiano": {
        "description": "Electric Piano (Rhodes EPiano Mrk II Alchemy on macOS / GM 4)",
        "gb_mode": "caf_epiano",
        "gm_program": 4,
        "channel": 0,
        "gain": 1.0,
    },
    "acoustic_guitar": {
        "description": "Steel Acoustic Guitar (Patched EXS/CAF on macOS / GM 25)",
        "gb_mode": "caf_acoustic",
        "gm_program": 25,
        "channel": 0,
        "gain": 1.0,
    },
    "drums": {
        "description": "Live Studio Drum Kit (SoCal Kit CAF on macOS / GM ch 9)",
        "gb_mode": "caf_socal",
        "gm_program": 0,
        "channel": 9,
        "gain": 1.0,
    },
    "electric_guitar": {
        "description": "Clean Electric Guitar (Vintage Strat.exs / GM 27)",
        "gb_mode": "exs",
        "exs_rel": "08 Guitars/Vintage Strat.exs",
        "gm_program": 27,
        "channel": 0,
        "gain": 1.0,
    },
    "bass": {
        "description": "Fingerstyle Electric Bass (Fingerstyle Electric Bass.exs / GM 33)",
        "gb_mode": "exs",
        "exs_rel": "02 Bass/02 Electric Bass/Fingerstyle Electric Bass.exs",
        "gm_program": 33,
        "channel": 0,
        "gain": 1.0,
    },
    "upright_bass": {
        "description": "Upright Acoustic Bass (Upright Jazz Bass.exs / GM 32)",
        "gb_mode": "exs",
        "exs_rel": "02 Bass/01 Acoustic Bass/Upright Jazz Bass.exs",
        "gm_program": 32,
        "channel": 0,
        "gain": 1.0,
    },
    "strings": {
        "description": "String Ensemble (String Ensemble.exs / GM 48)",
        "gb_mode": "exs",
        "exs_rel": "09 Orchestral/09 Strings/String Ensemble.exs",
        "gm_program": 48,
        "channel": 0,
        "gain": 1.0,
    },
    "synth_pad": {
        "description": "Warm Synth Pad (FluidSynth GM 89)",
        "gb_mode": "fluidsynth_only",
        "gm_program": 89,
        "channel": 0,
        "gain": 1.0,
    },
    "flute": {
        "description": "Flute Solo Legato (Flute Solo Legato.exs / GM 73)",
        "gb_mode": "exs",
        "exs_rel": "09 Orchestral/01 Woodwinds/Flute Solo Legato.exs",
        "gm_program": 73,
        "channel": 0,
        "gain": 1.0,
    },
    "clarinet": {
        "description": "Clarinet Solo Legato (Clarinet Solo Legato.exs / GM 71)",
        "gb_mode": "exs",
        "exs_rel": "09 Orchestral/01 Woodwinds/Clarinet Solo Legato.exs",
        "gm_program": 71,
        "channel": 0,
        "gain": 1.0,
    },
    "alto_sax": {
        "description": "Alto Saxophone (Alto Sax.exs / GM 65)",
        "gb_mode": "exs",
        "exs_rel": "09 Orchestral/01 Woodwinds/Alto Sax.exs",
        "gm_program": 65,
        "channel": 0,
        "gain": 1.0,
    },
    "brass": {
        "description": "Full Brass Legato (Full Brass Legato.exs / GM 61)",
        "gb_mode": "exs",
        "exs_rel": "09 Orchestral/02 Brass/Full Brass Legato.exs",
        "gm_program": 61,
        "channel": 0,
        "gain": 1.0,
    },
}

CHORD_TEMPLATES: dict[str, tuple[int, list[int]]] = {
    "Fmaj7": (41, [53, 57, 60, 64]),
    "F/A": (45, [53, 57, 60, 65]),
    "F": (41, [53, 57, 60, 65]),
    "C/E": (40, [52, 55, 60, 64]),
    "C": (36, [48, 55, 60, 64]),
    "C7sus4": (36, [53, 55, 58, 60]),
    "C7": (36, [52, 55, 58, 60]),
    "Dm7": (38, [53, 57, 60, 62]),
    "Dm": (38, [50, 57, 62, 65]),
    "Am7": (45, [52, 55, 60, 64]),
    "Am": (45, [52, 57, 60, 64]),
    "Bbmaj7": (46, [53, 57, 58, 62]),
    "Bb": (46, [53, 58, 62, 65]),
    "Gm7": (43, [53, 55, 58, 62]),
    "Gm": (43, [55, 58, 62, 67]),
}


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


def detect_backend(preferred: str = "auto", root: Path | None = None) -> str:
    pref = (preferred or "auto").strip().lower()
    if pref in ("garageband", "fluidsynth"):
        return pref
    if pref != "auto":
        raise ValueError(f"Unsupported backend '{preferred}' (expected: auto, garageband, fluidsynth)")
    ws = root or default_workspace_root()
    gb_bin = ws / "bin" / "gb_render"
    if sys.platform == "darwin" and gb_bin.exists() and LOGIC_SAMPLER_DIR.exists():
        return "garageband"
    return "fluidsynth"


def find_soundfont(explicit: str | Path | None = None, root: Path | None = None) -> Path | None:
    ws = root or default_workspace_root()
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env_sf2 = os.environ.get("VOXCPM_SOULX_SF2")
    if env_sf2:
        candidates.append(Path(env_sf2))
    candidates.extend(
        [
            ws / "models" / "soundfonts" / "FluidR3_GM.sf2",
            Path("/usr/share/sounds/sf2/FluidR3_GM.sf2"),
            Path("/usr/share/soundfonts/FluidR3_GM.sf2"),
            Path("/usr/share/sounds/sf2/default-GM.sf2"),
            Path("/opt/homebrew/share/soundfonts/default.sf2"),
        ]
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def _encode_vlq(value: int) -> bytes:
    value = max(0, int(value))
    buf = [value & 0x7F]
    value >>= 7
    while value:
        buf.append((value & 0x7F) | 0x80)
        value >>= 7
    buf.reverse()
    return bytes(buf)


def write_smf_midi(
    events: list[dict],
    out_mid: Path,
    *,
    program: int = 0,
    channel: int = 0,
    cc_events: list[dict] | None = None,
    pitch_bend_events: list[dict] | None = None,
    bpm: float = 120.0,
) -> Path:
    """Write a Standard MIDI File (Format 0, 480 TPQN) using Python stdlib only."""
    tpqn = 480
    sec_per_tick = 60.0 / (max(float(bpm), 1.0) * tpqn)
    us_per_quarter = int(round(60_000_000.0 / max(float(bpm), 1.0)))

    def sec_to_tick(t: float) -> int:
        return max(0, int(round(float(t) / sec_per_tick)))

    ch = int(channel) & 0x0F
    raw_msgs: list[tuple[int, int, bytes]] = [
        (0, 0, b"\xFF\x51\x03" + us_per_quarter.to_bytes(3, "big")),
    ]
    if ch != 9:
        raw_msgs.append((0, 1, bytes([0xC0 | ch, int(program) & 0x7F])))

    for c in cc_events or []:
        t_tick = sec_to_tick(float(c["time"]))
        c_ch = int(c.get("ch", ch)) & 0x0F
        raw_msgs.append((t_tick, 2, bytes([0xB0 | c_ch, int(c["cc"]) & 0x7F, int(c["val"]) & 0x7F])))

    for pb in pitch_bend_events or []:
        t_tick = sec_to_tick(float(pb["time"]))
        p_ch = int(pb.get("ch", ch)) & 0x0F
        val = max(0, min(16383, int(pb["val"])))
        lsb = val & 0x7F
        msb = (val >> 7) & 0x7F
        raw_msgs.append((t_tick, 2, bytes([0xE0 | p_ch, lsb, msb])))

    for ev in events:
        t0 = float(ev["start"])
        dur = max(0.02, float(ev["dur"]))
        note = max(0, min(127, int(ev["note"])))
        vel = max(1, min(127, int(ev.get("vel", 90))))
        ev_ch = int(ev.get("ch", ch)) & 0x0F
        on_tick = sec_to_tick(t0)
        off_tick = max(on_tick + 1, sec_to_tick(t0 + dur))
        raw_msgs.append((on_tick, 3, bytes([0x90 | ev_ch, note, vel])))
        raw_msgs.append((off_tick, 1, bytes([0x80 | ev_ch, note, 0])))

    raw_msgs.sort(key=lambda x: (x[0], x[1]))

    track_bytes = bytearray()
    prev_tick = 0
    for tick, _prio, msg in raw_msgs:
        delta = max(0, tick - prev_tick)
        track_bytes.extend(_encode_vlq(delta))
        track_bytes.extend(msg)
        prev_tick = tick
    track_bytes.extend(b"\x00\xFF\x2F\x00")  # End of Track

    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpqn)
    track = b"MTrk" + struct.pack(">I", len(track_bytes)) + bytes(track_bytes)

    out_mid.parent.mkdir(parents=True, exist_ok=True)
    out_mid.write_bytes(header + track)
    return out_mid


def _finalize_wav_duration(in_wav: Path, out_wav: Path, duration_sec: float, target_sr: int = SR) -> dict[str, Any]:
    y, sr = sf.read(in_wav, dtype="float32")
    if y.ndim == 1:
        y = np.stack([y, y], axis=1)
    if sr != target_sr:
        y = resample_poly(y, target_sr, sr, axis=0).astype(np.float32)

    n_target = max(1, int(round(float(duration_sec) * target_sr)))
    out = np.zeros((n_target, 2), dtype=np.float32)
    m = min(len(y), n_target)
    out[:m] = y[:m]

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out_wav, out, target_sr)
    rms = float(np.sqrt(np.mean(out ** 2)))
    peak = float(np.max(np.abs(out)))
    return {"rms": rms, "peak": peak, "dur": len(out) / float(target_sr)}


def _render_via_fluidsynth(
    spec: dict[str, Any],
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    *,
    cc_events: list[dict] | None = None,
    pitch_bend_events: list[dict] | None = None,
    soundfont: str | Path | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    fs_bin = shutil.which("fluidsynth")
    if not fs_bin:
        raise RuntimeError("fluidsynth executable not found in PATH. Install fluidsynth to use the fluidsynth backend.")
    sf2 = find_soundfont(soundfont, root=root)
    if sf2 is None:
        raise FileNotFoundError(
            "No GM SoundFont (.sf2) found. Pass --soundfont, set VOXCPM_SOULX_SF2, or place FluidR3_GM.sf2 under models/soundfonts/."
        )

    ws = root or default_workspace_root()
    tmp_dir = Path(os.environ.get("TMPDIR") or (ws / "cache" / "tmp"))
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:10]
    tmp_mid = tmp_dir / f"fs_{tag}.mid"
    tmp_wav = tmp_dir / f"fs_{tag}.wav"

    try:
        write_smf_midi(
            events,
            tmp_mid,
            program=int(spec["gm_program"]),
            channel=int(spec["channel"]),
            cc_events=cc_events,
            pitch_bend_events=pitch_bend_events,
            bpm=120.0,
        )
        subprocess.run(
            [fs_bin, "-ni", "-g", "0.9", "-R", "0", "-C", "0", "-r", str(SR), "-F", str(tmp_wav), str(sf2), str(tmp_mid)],
            check=True,
            capture_output=True,
            text=True,
        )
        stats = _finalize_wav_duration(tmp_wav, out_wav, duration_sec, target_sr=SR)
    finally:
        tmp_mid.unlink(missing_ok=True)
        tmp_wav.unlink(missing_ok=True)

    return {"backend": "fluidsynth", "soundfont": str(sf2), **stats}


def _render_via_garageband(
    instrument: str,
    spec: dict[str, Any],
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    *,
    cc_events: list[dict] | None = None,
    pitch_bend_events: list[dict] | None = None,
    fx_cfg: dict | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gb_caf_sampler as gcs

    ws = root or default_workspace_root()
    cache_dir = ws / "cache" / "gb_samples"
    gb_mode = spec["gb_mode"]

    if gb_mode == "caf_steinway":
        stats = gcs.render_gb_steinway(events, duration_sec, out_wav, cc_events=cc_events, cache_dir=cache_dir)
        return {"backend": "garageband", "engine": "gb_caf_sampler", **stats}
    if gb_mode == "caf_epiano":
        stats = gcs.render_gb_epiano_mk2(events, duration_sec, out_wav, cc_events=cc_events, cache_dir=cache_dir)
        return {"backend": "garageband", "engine": "gb_caf_sampler", **stats}
    if gb_mode == "caf_socal":
        stats = gcs.render_gb_socal_kit(events, duration_sec, out_wav, cache_dir=cache_dir)
        return {"backend": "garageband", "engine": "gb_caf_sampler", **stats}

    gb_bin = ws / "bin" / "gb_render"
    if gb_mode == "caf_acoustic":
        exs_path = gcs.ensure_patched_acoustic_guitar_exs(cache_dir=cache_dir)
    else:
        exs_path = LOGIC_SAMPLER_DIR / spec["exs_rel"]

    if not gb_bin.exists() or not exs_path.exists():
        if gb_mode == "caf_acoustic" and gcs.ACOUSTIC_CAF.exists():
            stats = gcs.render_gb_acoustic_fallback(events, duration_sec, out_wav, cc_events=cc_events, cache_dir=cache_dir)
            return {"backend": "garageband", "engine": "gb_caf_sampler_fallback", **stats}
        raise FileNotFoundError(f"GarageBand binary or EXS missing: gb_bin={gb_bin.exists()}, exs={exs_path}")

    tmp_dir = Path(os.environ.get("TMPDIR") or (ws / "cache" / "tmp"))
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:10]
    spec_json = tmp_dir / f"gb_spec_{tag}.json"
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "exsPath": str(exs_path),
        "outWav": str(out_wav),
        "duration": float(duration_sec),
        "events": events,
    }
    if cc_events:
        payload["ccEvents"] = cc_events
    if pitch_bend_events:
        payload["pitchBendEvents"] = pitch_bend_events
    if fx_cfg:
        payload["fx"] = fx_cfg

    spec_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        subprocess.run([str(gb_bin), str(spec_json)], check=True, capture_output=True, text=True)
        y, sr = sf.read(out_wav, dtype="float32")
        stats = {
            "rms": float(np.sqrt(np.mean(y ** 2))),
            "peak": float(np.max(np.abs(y))),
            "dur": len(y) / float(sr),
        }
        return {"backend": "garageband", "engine": "gb_render", "exs": str(exs_path), **stats}
    except Exception:
        if gb_mode == "caf_acoustic" and gcs.ACOUSTIC_CAF.exists():
            stats = gcs.render_gb_acoustic_fallback(events, duration_sec, out_wav, cc_events=cc_events, cache_dir=cache_dir)
            return {"backend": "garageband", "engine": "gb_caf_sampler_fallback", **stats}
        raise
    finally:
        spec_json.unlink(missing_ok=True)


def render_instrument(
    instrument: str,
    events: list[dict],
    duration_sec: float,
    out_wav: Path,
    *,
    backend: str = "auto",
    cc_events: list[dict] | None = None,
    pitch_bend_events: list[dict] | None = None,
    fx_cfg: dict | None = None,
    soundfont: str | Path | None = None,
    root: Path | None = None,
    allow_fallback: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Render a logical instrument stem using GarageBand (macOS) or FluidSynth (cross-platform)."""
    if instrument not in INSTRUMENT_SPECS:
        raise ValueError(f"Unknown instrument '{instrument}'. Choices: {sorted(INSTRUMENT_SPECS.keys())}")

    spec = INSTRUMENT_SPECS[instrument]
    chosen = detect_backend(backend, root=root)
    if chosen == "garageband" and spec["gb_mode"] == "fluidsynth_only":
        chosen = "fluidsynth"

    if dry_run:
        return {
            "backend": chosen,
            "instrument": instrument,
            "dry_run": True,
            "event_count": len(events),
            "cc_count": len(cc_events or []),
            "duration_sec": float(duration_sec),
            "out_wav": str(out_wav),
        }

    if chosen == "garageband":
        try:
            res = _render_via_garageband(
                instrument,
                spec,
                events,
                duration_sec,
                out_wav,
                cc_events=cc_events,
                pitch_bend_events=pitch_bend_events,
                fx_cfg=fx_cfg,
                root=root,
            )
            return {"instrument": instrument, **res}
        except Exception as exc:
            if not allow_fallback:
                raise
            print(f"[band-renderer] GarageBand failed for '{instrument}' ({exc}); falling back to fluidsynth...")
            chosen = "fluidsynth"

    res = _render_via_fluidsynth(
        spec,
        events,
        duration_sec,
        out_wav,
        cc_events=cc_events,
        pitch_bend_events=pitch_bend_events,
        soundfont=soundfont,
        root=root,
    )
    return {"instrument": instrument, **res}


def build_events_from_arrangement(arr: dict[str, Any]) -> dict[str, Any]:
    """Generate clean piano, bass, strings, and drum events from a `02_arrangement.json` bar list."""
    bpm = float(arr["bpm"])
    beat_sec = 60.0 / bpm
    bars = arr.get("bars", [])

    piano_evs: list[dict] = []
    piano_cc: list[dict] = []
    bass_evs: list[dict] = []
    string_evs: list[dict] = []
    drum_evs: list[dict] = []

    t = 0.0
    for bar in bars:
        beats = float(bar.get("beats", 4.0))
        bar_dur = beats * beat_sec
        chord_name = bar.get("chord", "Fmaj7")
        section = (bar.get("section") or "").lower()
        root_note, notes = CHORD_TEMPLATES.get(chord_name, CHORD_TEMPLATES["Fmaj7"])

        # Gentle piano arpeggio + sustain pedal per bar
        piano_cc.append({"time": max(0.0, t - 0.015), "cc": 64, "val": 0})
        piano_cc.append({"time": t + 0.005, "cc": 64, "val": 127})
        for i, n in enumerate(notes):
            piano_evs.append({"start": t + i * 0.5 * beat_sec, "dur": max(0.4, (beats - i * 0.5) * beat_sec - 0.08), "note": n, "vel": 76 if "intro" in section else 84})

        # Bass root + fifth
        bass_evs.append({"start": t, "dur": min(bar_dur - 0.05, 2.0 * beat_sec - 0.04), "note": root_note, "vel": 82})
        if beats >= 3.0:
            bass_evs.append({"start": t + 2.0 * beat_sec, "dur": max(0.25, (beats - 2.0) * beat_sec - 0.06), "note": root_note + 7, "vel": 74})

        # Soft string pad from verse/chorus onward
        if "intro" not in section:
            for n in notes[1:3]:
                string_evs.append({"start": t, "dur": max(0.4, bar_dur - 0.08), "note": n + 12, "vel": 64})

        # Light drum groove after intro
        if "intro" not in section:
            for b in range(int(beats)):
                bt = t + b * beat_sec
                drum_evs.append({"start": bt, "dur": 0.18, "note": 42, "vel": 62})
                if b % 2 == 0:
                    drum_evs.append({"start": bt, "dur": 0.25, "note": 36, "vel": 86})
                else:
                    drum_evs.append({"start": bt, "dur": 0.25, "note": 38, "vel": 78})

        t += bar_dur

    return {
        "duration_sec": t,
        "stems": {
            "piano": (piano_evs, piano_cc),
            "bass": (bass_evs, None),
            "strings": (string_evs, None),
            "drums": (drum_evs, None),
        },
    }


def render_arrangement(
    arr_path: Path,
    out_dir: Path,
    *,
    backend: str = "auto",
    soundfont: str | Path | None = None,
    root: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    arr = json.loads(Path(arr_path).read_text(encoding="utf-8"))
    plan = build_events_from_arrangement(arr)
    dur_sec = float(plan["duration_sec"])
    active_backend = detect_backend(backend, root=root)
    results: dict[str, Any] = {}

    for inst, (evs, cc) in plan["stems"].items():
        if not evs:
            continue
        wav_p = out_dir / f"stem_{inst}.wav"
        results[inst] = render_instrument(
            inst,
            evs,
            dur_sec,
            wav_p,
            backend=active_backend,
            cc_events=cc,
            soundfont=soundfont,
            root=root,
            dry_run=dry_run,
        )

    return {"backend": active_backend, "duration_sec": dur_sec, "stems": results}


def main() -> None:
    parser = argparse.ArgumentParser(description="Cross-platform Stage 3 band renderer (GarageBand / FluidSynth).")
    parser.add_argument("--backend", default="auto", choices=["auto", "garageband", "fluidsynth"])
    parser.add_argument("--arrangement", default=None, help="Path to 02_arrangement.json")
    parser.add_argument("--out-dir", default=None, help="Output directory for rendered stem WAVs")
    parser.add_argument("--soundfont", default=None, help="Optional path to .sf2 SoundFont for FluidSynth")
    parser.add_argument("--root", default=None, help="Workspace root override")
    parser.add_argument("--dry-run", action="store_true", help="Validate arrangement and backend without writing WAVs")
    parser.add_argument("--list-instruments", action="store_true", help="List supported logical instruments")
    args = parser.parse_args()

    if args.list_instruments:
        for name, spec in INSTRUMENT_SPECS.items():
            print(f"{name:16s} | GM={spec['gm_program']:3d} ch={spec['channel']} | {spec['description']}")
        return

    if not args.arrangement or not args.out_dir:
        parser.error("--arrangement and --out-dir are required unless --list-instruments is specified.")

    ws = Path(args.root) if args.root else default_workspace_root()
    report = render_arrangement(
        Path(args.arrangement),
        Path(args.out_dir),
        backend=args.backend,
        soundfont=args.soundfont,
        root=ws,
        dry_run=args.dry_run,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
