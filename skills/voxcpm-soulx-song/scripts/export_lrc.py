#!/usr/bin/env python3
"""Generate synced .lrc lyrics aligned to Master audio (including intro_sec offset)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def fmt_lrc_time(sec: float) -> str:
    sec = max(0.0, float(sec))
    mins = int(sec // 60)
    rem = sec - mins * 60
    return f"[{mins:02d}:{rem:05.2f}]"


def export_lrc_file(song_dir: Path, out_lrc: Path, title: str | None = None, artist: str = "VoxCPM2 + SoulX-Singer") -> Path:
    outputs_dir = song_dir / "outputs"
    arr = json.loads((outputs_dir / "02_arrangement.json").read_text(encoding="utf-8"))
    lead_meta = json.loads((outputs_dir / "02_lead_target_metadata.json").read_text(encoding="utf-8"))
    intro_sec = float(arr.get("intro_sec", 0.0))
    bpm = arr.get("bpm", "")
    key = arr.get("key", "")

    lines = [
        f"[ti:{title or song_dir.name}]",
        f"[ar:{artist}]",
        f"[al:{bpm} BPM {key}]",
        "[by:voxcpm-soulx-song]",
        "",
    ]

    for seg in lead_meta:
        seg_start_s = intro_sec + float(seg["time"][0]) / 1000.0
        tokens = seg["text"].split()
        durs = [float(x) for x in seg["duration"].split()]
        cur_s = seg_start_s
        phrase_chars: list[str] = []
        phrase_start_s: float | None = None

        for tok, dur in zip(tokens, durs):
            if tok == "<SP>":
                if phrase_chars and phrase_start_s is not None:
                    lines.append(f"{fmt_lrc_time(phrase_start_s)}{''.join(phrase_chars)}")
                    phrase_chars = []
                    phrase_start_s = None
            else:
                if phrase_start_s is None:
                    phrase_start_s = cur_s
                phrase_chars.append(tok)
            cur_s += dur

        if phrase_chars and phrase_start_s is not None:
            lines.append(f"{fmt_lrc_time(phrase_start_s)}{''.join(phrase_chars)}")

    out_lrc.parent.mkdir(parents=True, exist_ok=True)
    out_lrc.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_lrc


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Master-synced .lrc lyrics from Song metadata.")
    parser.add_argument("--song-dir", required=True)
    parser.add_argument("--out-lrc", required=True)
    parser.add_argument("--title", default=None)
    parser.add_argument("--artist", default="VoxCPM2 + SoulX-Singer")
    args = parser.parse_args()

    song_dir = Path(args.song_dir)
    out_lrc = Path(args.out_lrc) if Path(args.out_lrc).is_absolute() else song_dir / args.out_lrc
    res = export_lrc_file(song_dir, out_lrc, title=args.title, artist=args.artist)
    print(f"[LRC] Exported synced lyrics -> {res}")


if __name__ == "__main__":
    main()
