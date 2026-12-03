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
import check_phrasing_gate as cpg  # noqa: E402
import dsp_utils as dsp  # noqa: E402
import export_lrc  # noqa: E402
import register_voice as rv  # noqa: E402
import synthesize_vocals_cached as svc  # noqa: E402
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

        # Verify 50 Hz expressive F0 curve builder + voiceless consonant protection
        f0_str = vh.build_expressive_f0_for_segment(meta[0], sr=vh.SR, hop=vh.HOP, profile="natural", protect_unvoiced_consonants=True)
        f0_vals = [float(x) for x in f0_str.split()]
        self.assertGreater(len(f0_vals), 500)
        self.assertTrue(any(v > 100.0 for v in f0_vals))

        # Check specific onset protection: zh_qing1 (60ms -> 3 frames == 0.0) vs voiced zh_man4 (0ms -> >0.0)
        seg_cons = {
            "index": "v1_test",
            "duration": "0.50 0.50",
            "text": "晴 慢",
            "phoneme": "zh_qing1 zh_man4",
            "note_pitch": "60 62",
        }
        f0_prot = [float(x) for x in vh.build_expressive_f0_for_segment(seg_cons, protect_unvoiced_consonants=True).split()]
        self.assertEqual(f0_prot[0], 0.0)
        self.assertEqual(f0_prot[1], 0.0)
        self.assertEqual(f0_prot[2], 0.0)
        self.assertGreater(f0_prot[3], 200.0)
        # Note 2 starts at frame 25 (0.50s / 0.02s) with voiced initial 'm' -> not zeroed
        self.assertGreater(f0_prot[25], 200.0)

    def test_register_voice_health_audit_and_real_breaths(self) -> None:
        import soundfile as sf

        sr = 24000
        t = np.linspace(0, 2.0, 2 * sr, endpoint=False)
        # Healthy male chest prompt (130 Hz fundamental dominant in 80-200 Hz)
        y_male = (0.35 * np.sin(2.0 * np.pi * 130.0 * t) + 0.08 * np.sin(2.0 * np.pi * 260.0 * t)).astype(np.float32)
        meta_good = [{"time": [0, 2000], "text": "<SP> 你 好", "duration": "0.40 0.80 0.80", "note_pitch": "0 48 50"}]
        h_pass = rv.audit_voice_health(y_male, sr, meta_good, "male")
        self.assertTrue(h_pass["passed"])
        self.assertGreater(h_pass["fund_energy_pct"], 80.0)

        # Risky male prompt (min_note_pitch=35 < 40 and thin high-harmonic energy)
        y_thin = (0.05 * np.sin(2.0 * np.pi * 130.0 * t) + 0.30 * np.sin(2.0 * np.pi * 450.0 * t)).astype(np.float32)
        meta_bad = [{"time": [0, 2000], "text": "<SP> 你 好", "duration": "0.40 0.80 0.80", "note_pitch": "0 35 50"}]
        h_fail = rv.audit_voice_health(y_thin, sr, meta_bad, "male")
        self.assertFalse(h_fail["passed"])
        self.assertEqual(len(h_fail["warnings"]), 2)

        # Healthy female prompt
        y_fem = (0.35 * np.sin(2.0 * np.pi * 260.0 * t)).astype(np.float32)
        meta_fem = [{"time": [0, 2000], "text": "<SP> 你 好", "duration": "0.40 0.80 0.80", "note_pitch": "0 60 62"}]
        self.assertTrue(rv.audit_voice_health(y_fem, sr, meta_fem, "female")["passed"])

        # Real breath extraction + injection into humanize_vocal
        rng = np.random.default_rng(7)
        y_with_breath = y_male.copy()
        # Put a natural bandlimited breath sound inside the 0.40s <SP> gap [0.05s..0.35s]
        b_sl = rng.standard_normal(int(0.30 * sr))
        from scipy.signal import butter, sosfiltfilt
        b_filt = sosfiltfilt(butter(2, [900.0, 3800.0], btype="bandpass", fs=sr, output="sos"), b_sl)
        b_filt = (b_filt / (np.sqrt(np.mean(b_filt ** 2)) + 1e-12) * 0.015).astype(np.float32)
        y_with_breath[int(0.05 * sr) : int(0.05 * sr) + len(b_filt)] = b_filt

        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "breaths"
            saved = rv.extract_breath_samples(y_with_breath, sr, meta_good, bdir, max_samples=2)
            self.assertGreaterEqual(len(saved), 1)
            self.assertTrue(Path(saved[0]).exists())

            ex_meta = json.loads((EXAMPLE_DIR / "outputs/02_lead_target_metadata.json").read_text(encoding="utf-8"))
            dry = _make_harmonic_vocal(ex_meta, sr=vh.SR)
            hum, rep = vh.humanize_vocal(dry, vh.SR, ex_meta, breath_samples_dir=bdir)
            self.assertEqual(rep["breath_source"], "real_samples")
            self.assertGreaterEqual(rep["breaths_added"], 1)
            self.assertTrue(np.all(np.isfinite(hum)))

    def test_synthesize_reroll_scoring(self) -> None:
        meta = json.loads((EXAMPLE_DIR / "outputs/02_lead_target_metadata.json").read_text(encoding="utf-8"))
        dry = _make_harmonic_vocal(meta, sr=svc.SR)
        sc = svc.score_reroll_take(dry, meta[0], sr=svc.SR, ref_lo_pct=svc.compute_lo_energy_pct(dry, sr=svc.SR), asr_model=None)
        self.assertLess(sc["f0_mae"], 0.20)
        self.assertGreater(sc["score"], 85.0)
        with tempfile.TemporaryDirectory() as td:
            aud_p = Path(td) / "audition.wav"
            svc._export_audition_strip([dry[:12000], dry[:12000]], aud_p, sr=svc.SR)
            self.assertTrue(aud_p.exists())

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

    def test_phrasing_gate_classic_mandopop_and_antipatterns(self) -> None:
        def make_seg(idx: str, items: list[tuple[str, str, int, float]]) -> dict:
            tot_ms = int(round(sum(d for _, _, _, d in items) * 1000))
            return {
                "index": idx,
                "language": "Mandarin",
                "time": [0, tot_ms],
                "duration": " ".join(f"{d:.4f}" for _, _, _, d in items),
                "text": " ".join(t for t, _, _, _ in items),
                "phoneme": " ".join(ph for _, ph, _, _ in items),
                "note_pitch": " ".join(str(p) for _, _, p, _ in items),
                "note_type": " ".join("1" if t == "<SP>" else "2" for t, _, _, _ in items),
            }

        # Case 1: Classic "Dense Verse -> Spacious Chorus" (密主疏副) ballad @ 90 BPM (10.667s per 4 bars)
        classic_meta = [
            make_seg(
                "v1_a",
                [("<SP>", "<SP>", 0, 0.45)]
                + [("风", "zh_feng1", 57, 0.45)] * 8
                + [("<SP>", "<SP>", 0, 0.75)]
                + [("走", "zh_zou3", 58, 0.45)] * 8
                + [("口", "zh_kou3", 57, 0.75), ("<SP>", "<SP>", 0, 1.517)],
            ),
            make_seg(
                "v1_b",
                [("<SP>", "<SP>", 0, 0.50)]
                + [("夜", "zh_ye4", 58, 0.42)] * 8
                + [("<SP>", "<SP>", 0, 0.80)]
                + [("头", "zh_tou2", 58, 0.42)] * 7
                + [("留", "zh_liu2", 57, 1.20), ("<SP>", "<SP>", 0, 1.867)],
            ),
            make_seg(
                "pre1",
                [("<SP>", "<SP>", 0, 0.50)]
                + [("等", "zh_deng3", 60, 0.46)] * 7
                + [("<SP>", "<SP>", 0, 1.20)]
                + [("手", "zh_shou3", 60, 0.46)] * 6
                + [("走", "zh_zou3", 62, 1.10), ("<SP>", "<SP>", 0, 1.887)],
            ),
            make_seg(
                "ch1_a",
                [("<SP>", "<SP>", 0, 0.40)]
                + [("爱", "zh_ai4", 62, 0.45)] * 5
                + [("口", "zh_kou3", 64, 1.40), ("<SP>", "<SP>", 0, 1.40)]
                + [("梦", "zh_meng4", 62, 0.45)] * 5
                + [("头", "zh_tou2", 65, 1.50), ("<SP>", "<SP>", 0, 1.467)],
            ),
            make_seg(
                "ch1_b",
                [("<SP>", "<SP>", 0, 0.40)]
                + [("光", "zh_guang1", 61, 0.46)] * 6
                + [("<SP>", "<SP>", 0, 1.50)]
                + [("柔", "zh_rou2", 62, 0.46)] * 6
                + [("够", "zh_gou4", 60, 1.55), ("<SP>", "<SP>", 0, 1.697)],
            ),
            make_seg(
                "out_a",
                [("<SP>", "<SP>", 0, 0.50)]
                + [("记", "zh_ji4", 58, 0.42)] * 5
                + [("<SP>", "<SP>", 0, 2.00)]
                + [("久", "zh_jiu3", 57, 0.42)] * 4
                + [("安", "zh_an1", 57, 1.80), ("<SP>", "<SP>", 0, 2.587)],
            ),
        ]
        rep_classic = cpg.analyze_phrasing(classic_meta, bpm=90.0)
        self.assertEqual(rep_classic["error_count"], 0, rep_classic["errors"])
        self.assertEqual(rep_classic["warning_count"], 0, rep_classic["warnings"])
        self.assertIn("密主疏副", rep_classic["archetype"])

        # Case 2: Over-sustained monotonous template across Verses & Choruses
        uniform_seg = lambda idx: make_seg(
            idx,
            [("<SP>", "<SP>", 0, 0.50)]
            + [("风", "zh_feng1", 60, 0.40)] * 5
            + [("口", "zh_kou3", 60, 1.50), ("<SP>", "<SP>", 0, 1.60)]
            + [("夜", "zh_ye4", 60, 0.40)] * 5
            + [("头", "zh_tou2", 60, 1.50), ("<SP>", "<SP>", 0, 1.567)],
        )
        rep_mono = cpg.analyze_phrasing(
            [uniform_seg("v1_a"), uniform_seg("v1_b"), uniform_seg("ch1_a"), uniform_seg("ch1_b")],
            bpm=90.0,
        )
        self.assertEqual(rep_mono["error_count"], 0)
        warn_codes = {w["code"] for w in rep_mono["warnings"]}
        self.assertIn("OVER_SUSTAINED_VERSE", warn_codes)
        self.assertIn("MONOTONOUS_PHRASING", warn_codes)
        self.assertIn("LOW_VC_CONTRAST", warn_codes)

        # Case 3: Rapid-fire syllable wall + no breath rest + closed-vowel high long note
        bad_meta = [
            make_seg(
                "v1_a",
                [("<SP>", "<SP>", 0, 0.25)]
                + [("快", "zh_kuai4", 58, 0.18)] * 6
                + [("慢", "zh_man4", 58, 0.50)] * 10
                + [("<SP>", "<SP>", 0, 0.25)],
            ),
            make_seg(
                "ch1_a",
                [("<SP>", "<SP>", 0, 1.00)]
                + [("意", "zh_yi4", 65, 1.50)]
                + [("口", "zh_kou3", 62, 0.50)] * 10
                + [("<SP>", "<SP>", 0, 1.50)],
            ),
        ]
        rep_bad = cpg.analyze_phrasing(bad_meta, bpm=90.0)
        err_codes = {e["code"] for e in rep_bad["errors"]}
        warn_codes_bad = {w["code"] for w in rep_bad["warnings"]}
        self.assertIn("RAPID_FIRE_RUN", err_codes)
        self.assertIn("NO_BREATH_REST", err_codes)
        self.assertIn("CLOSED_VOWEL_HIGH_LONG", warn_codes_bad)
        self.assertTrue(cpg.is_closed_mandarin_vowel("zh_yi4"))
        self.assertTrue(cpg.is_closed_mandarin_vowel("zh_yu3"))
        self.assertFalse(cpg.is_closed_mandarin_vowel("zh_kou3"))
        self.assertFalse(cpg.is_closed_mandarin_vowel("zh_jiu3"))


if __name__ == "__main__":
    unittest.main()
