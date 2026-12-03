#!/usr/bin/env python3
"""Cross-platform unit & synthetic-audio smoke tests for voxcpm-soulx-song."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "skills" / "voxcpm-soulx-song" / "scripts"
EXAMPLE_DIR = REPO_ROOT / "examples" / "minimal_8bar"

sys.path.insert(0, str(SCRIPTS_DIR))

import band_renderer as br  # noqa: E402
import check_mandarin_tones as cmt  # noqa: E402
import dsp_utils as dsp  # noqa: E402
import export_lrc  # noqa: E402
import vocal_humanizer as vh  # noqa: E402


def _make_harmonic_vocal(meta: list[dict], sr: int = 24000) -> np.ndarray:
    """Synthesize a continuous-phase multi-harmonic voiced test waveform matching segment durations & pitches."""
    total_ms = int(meta[-1]["time"][1])
    total_samples = int(round(total_ms / 1000.0 * sr))
    f0_arr = np.zeros(total_samples, dtype=np.float64)
    amp_arr = np.zeros(total_samples, dtype=np.float64)

    for seg in meta:
        t_cur = float(seg["time"][0]) / 1000.0
        durs = [float(x) for x in seg["duration"].split()]
        pitches = [int(x) for x in seg["note_pitch"].split()]
        for d, p in zip(durs, pitches):
            a = max(0, int(round(t_cur * sr)))
            b = min(total_samples, int(round((t_cur + d) * sr)))
            if p > 0 and b > a:
                f0_arr[a:b] = 440.0 * (2.0 ** ((p - 69.0) / 12.0))
                amp_arr[a:b] = 1.0
                fade = min(int(0.01 * sr), (b - a) // 4)
                if fade > 1 and (a == 0 or f0_arr[a - 1] == 0.0):
                    amp_arr[a : a + fade] *= np.linspace(0.0, 1.0, fade)
            t_cur += d

    # Smooth F0 transitions lightly where consecutive voiced notes meet
    phase = 2.0 * np.pi * np.cumsum(f0_arr / float(sr))
    wave = amp_arr * (0.22 * np.sin(phase) + 0.11 * np.sin(2.0 * phase) + 0.05 * np.sin(3.0 * phase))
    return wave.astype(np.float32)


class PipelineSmokeTests(unittest.TestCase):
    def test_minimal_8bar_schema_and_alignment(self) -> None:
        arr = json.loads((EXAMPLE_DIR / "outputs/02_arrangement.json").read_text(encoding="utf-8"))
        meta = json.loads((EXAMPLE_DIR / "outputs/02_lead_target_metadata.json").read_text(encoding="utf-8"))
        vcfg = json.loads((EXAMPLE_DIR / "outputs/00_vocal_config.json").read_text(encoding="utf-8"))

        self.assertEqual(vcfg["vocal_mode"], "solo")
        self.assertEqual(len(arr["bars"]), 8)
        self.assertAlmostEqual(sum(b["beats"] for b in arr["bars"]), 32.0, places=3)

        for seg in meta:
            durs = [float(x) for x in seg["duration"].split()]
            toks = seg["text"].split()
            phs = seg["phoneme"].split()
            pitches = [int(x) for x in seg["note_pitch"].split()]
            ntypes = seg["note_type"].split()
            self.assertEqual(len(durs), len(toks))
            self.assertEqual(len(durs), len(phs))
            self.assertEqual(len(durs), len(pitches))
            self.assertEqual(len(durs), len(ntypes))
            self.assertTrue(all(d >= 0.13 for d in durs))
            self.assertAlmostEqual(sum(durs), (seg["time"][1] - seg["time"][0]) / 1000.0, places=2)

    def test_mandarin_tone_checker(self) -> None:
        meta = json.loads((EXAMPLE_DIR / "outputs/02_lead_target_metadata.json").read_text(encoding="utf-8"))
        report = cmt.analyze_metadata(meta, min_risk=0.08)
        self.assertGreater(report["total_adjacent_pairs"], 10)
        self.assertIn("findings", report)
        self.assertLessEqual(report["high_count"], 2)

    def test_export_lrc_alignment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_lrc = Path(td) / "demo.lrc"
            res = export_lrc.export_lrc_file(EXAMPLE_DIR, out_lrc, title="Minimal 8-Bar")
            txt = res.read_text(encoding="utf-8")
            self.assertIn("[ti:Minimal 8-Bar]", txt)
            self.assertIn("[00:11.00]风轻轻吹过", txt)
            lyric_lines = [ln for ln in txt.splitlines() if ln.startswith("[00:")]
            self.assertEqual(len(lyric_lines), 4)

    def test_vocal_humanizer_synthetic_waveform_and_f0(self) -> None:
        meta = json.loads((EXAMPLE_DIR / "outputs/02_lead_target_metadata.json").read_text(encoding="utf-8"))
        dry = _make_harmonic_vocal(meta, sr=vh.SR)

        hum, report = vh.humanize_vocal(
            dry,
            vh.SR,
            meta,
            profile="natural",
            falsetto_mode="manual",
            enable_breaths=True,
        )
        self.assertEqual(hum.shape, dry.shape)
        self.assertTrue(np.all(np.isfinite(hum)))
        self.assertGreaterEqual(report["after"]["long_notes_count"], 4)
        self.assertGreater(report["after"]["long_mid_rel_db"], report["after"]["long_attack_rel_db"])
        self.assertGreater(report["after"]["long_mid_rel_db"], report["after"]["long_tail_rel_db"])
        self.assertEqual(len(report["falsetto_notes"]), 1)
        self.assertGreaterEqual(report["breaths_added"], 1)

        # Verify adjacent manual falsetto stability (immutable source prevents double-vocode)
        adj_meta = [
            {
                "index": "pre1_a",
                "time": [0, 1500],
                "text": "风 吹 过",
                "phoneme": "zh_feng1 zh_chui1 zh_guo4",
                "note_pitch": "64 67 69",
                "duration": "0.50 0.50 0.50",
                "falsetto": "1 1 0",
            }
        ]
        adj_dry = _make_harmonic_vocal(adj_meta, sr=vh.SR)
        adj_notes = vh._parse_notes(adj_meta, falsetto_mode="manual", profile_cfg=vh.PROFILES["natural"])
        adj_out, adj_log = vh.apply_falsetto_zones(adj_dry, vh.SR, adj_notes, vh.PROFILES["natural"])
        self.assertEqual(len(adj_log), 2)
        self.assertTrue(np.all(np.isfinite(adj_out)))

        # Verify 50 Hz expressive F0 curve builder
        f0_str = vh.build_expressive_f0_for_segment(meta[0], sr=vh.SR, hop=vh.HOP, profile="natural")
        f0_vals = [float(x) for x in f0_str.split()]
        self.assertGreater(len(f0_vals), 500)
        self.assertTrue(any(v > 100.0 for v in f0_vals))

    def test_band_renderer_midi_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            mid_p = td_p / "test.mid"
            evs = [{"start": 0.0, "dur": 0.5, "note": 60, "vel": 90}, {"start": 0.5, "dur": 0.5, "note": 64, "vel": 85}]
            cc = [{"time": 0.0, "cc": 64, "val": 127}, {"time": 0.9, "cc": 64, "val": 0}]
            pb = [{"time": 0.25, "val": 9000}]
            br.write_smf_midi(evs, mid_p, program=0, channel=0, cc_events=cc, pitch_bend_events=pb, bpm=90.0)
            raw = mid_p.read_bytes()
            self.assertTrue(raw.startswith(b"MThd"))
            self.assertIn(b"MTrk", raw)

            self.assertEqual(br.detect_backend("fluidsynth"), "fluidsynth")
            self.assertEqual(br.detect_backend("garageband"), "garageband")

            rep = br.render_arrangement(
                EXAMPLE_DIR / "outputs/02_arrangement.json",
                td_p / "stems",
                backend="fluidsynth",
                dry_run=True,
            )
            self.assertEqual(rep["backend"], "fluidsynth")
            self.assertEqual(set(rep["stems"].keys()), {"piano", "bass", "strings", "drums"})
            self.assertAlmostEqual(rep["duration_sec"], 8 * 4 * (60.0 / 90.0), places=3)

    def test_dsp_utils_and_non_macos_fx_fallback(self) -> None:
        sr = dsp.SR
        t = np.linspace(0, 1.0, sr, endpoint=False)
        mono = (0.25 * np.sin(2.0 * np.pi * 220.0 * t) + 0.08 * np.sin(2.0 * np.pi * 7000.0 * t)).astype(np.float32)
        stereo = np.stack([mono, mono], axis=1)

        comp = dsp.rms_compress_fast(stereo)
        de_essed = dsp.de_ess(mono)
        excited = dsp.add_air_exciter(mono)
        ducked = dsp.duck_band_by_vocal(stereo, mono)
        for arr in (comp, de_essed, excited, ducked):
            self.assertTrue(np.all(np.isfinite(arr)))

        fx_out = dsp.apply_apple_au_fx(
            stereo,
            {
                "reverb2": {"dryWetMix": 22.0},
                "multiband": {"pregain": 0.5},
                "limiter": {"preGain": 0.0},
            },
            tail_sec=0.5,
            gb_bin=Path("/nonexistent/gb_render"),
        )
        self.assertEqual(fx_out.shape, (int(round(1.5 * sr)), 2))
        self.assertTrue(np.all(np.isfinite(fx_out)))
        self.assertLessEqual(float(np.max(np.abs(fx_out))), 0.90)


if __name__ == "__main__":
    unittest.main()
