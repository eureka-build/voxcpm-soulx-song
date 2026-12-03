#!/usr/bin/env python3
"""Batch-probe all macOS GarageBand/Logic .exs instruments via `bin/gb_render`."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path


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


SKILL_DIR = Path(__file__).resolve().parent.parent
GB_RENDER = default_workspace_root() / "bin" / "gb_render"
SCAN_ROOTS = [
    Path("/Library/Application Support/Logic"),
    Path("/Library/Application Support/GarageBand"),
]
OUT_JSON = SKILL_DIR / "references" / "exs_inventory.json"
OUT_MD = SKILL_DIR / "references" / "garageband-exs-inventory.md"


def classify_category(path: Path) -> str:
    s = str(path)
    if "iOS Instruments" in s:
        return "iOS Instruments"
    if "01 Acoustic Pianos" in s:
        return "Acoustic Pianos"
    if "02 Bass" in s:
        return "Bass"
    if "03 Drums & Percussion" in s:
        return "Drums & Percussion"
    if "08 Guitars" in s:
        return "Guitars"
    if "01 Woodwinds" in s:
        return "Woodwinds"
    if "02 Brass" in s:
        return "Brass"
    if "09 Strings" in s:
        return "Strings"
    return "Other"


def probe_notes_for(path: Path, category: str) -> str:
    name = path.name.lower()
    if category == "Bass" or "tuba" in name:
        return "36,41,45,48"
    if category == "Drums & Percussion":
        return "36,37,38,39,40,42,44,46,48,49,54,56,60,69,70"
    return "48,55,60,64,67,72"


def probe_one(gb_render: Path, exs_path: Path, notes_csv: str) -> dict:
    proc = subprocess.run(
        [str(gb_render), "--probe", str(exs_path), notes_csv],
        capture_output=True,
        text=True,
    )
    lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith("{")]
    if not lines:
        return {
            "ok": False,
            "exsPath": str(exs_path),
            "code": proc.returncode,
            "domain": "Subprocess",
            "error": proc.stderr.strip() or "No JSON output from gb_render --probe",
        }
    return json.loads(lines[-1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe macOS GarageBand/Logic .exs instruments via gb_render --probe.")
    parser.add_argument("--gb-render", default=str(GB_RENDER), help="Path to compiled gb_render binary")
    parser.add_argument("--out-json", default=str(OUT_JSON), help="Output JSON inventory path")
    parser.add_argument("--out-md", default=str(OUT_MD), help="Output Markdown inventory path")
    args = parser.parse_args()

    gb_render = Path(args.gb_render)
    out_json = Path(args.out_json)
    out_md = Path(args.out_md)
    if not gb_render.exists():
        raise FileNotFoundError(f"gb_render binary not found at {gb_render}. Build it via scripts/build_gb_render.sh.")

    exs_files: list[Path] = []
    for root in SCAN_ROOTS:
        if root.exists():
            exs_files.extend(root.rglob("*.exs"))
    exs_files = sorted(set(exs_files), key=lambda p: str(p))

    records: list[dict] = []
    counts = defaultdict(int)

    for p in exs_files:
        cat = classify_category(p)
        notes = probe_notes_for(p, cat)
        res = probe_one(gb_render, p, notes)
        if not res.get("ok"):
            status = "FAILED"
            rec_gain = None
        elif res.get("audible"):
            status = "WORKING_AUDIBLE"
            rec_gain = round(min(2.0, 0.05 / max(float(res.get("rms", 0.0)), 1e-4)), 2)
        else:
            status = "LOAD_OK_SILENT"
            rec_gain = None

        counts[status] += 1
        rec = {
            "name": p.stem,
            "category": cat,
            "path": str(p),
            "status": status,
            "bestNote": res.get("bestNote"),
            "rms": res.get("rms"),
            "peak": res.get("peak"),
            "recommendedGain": rec_gain,
            "errorCode": res.get("code"),
            "errorDomain": res.get("domain"),
            "error": res.get("error"),
        }
        records.append(rec)

    payload = {
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "gbRender": str(gb_render),
        "totalCount": len(records),
        "counts": dict(counts),
        "instruments": records,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build Markdown inventory grouped by category
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_cat[r["category"]].append(r)

    cat_order = [
        "Acoustic Pianos",
        "Guitars",
        "Bass",
        "Strings",
        "Woodwinds",
        "Brass",
        "Drums & Percussion",
        "iOS Instruments",
        "Other",
    ]
    md = [
        "# GarageBand / Logic EXS Offline Instrument Inventory",
        "",
        f"Probed automatically on `{datetime.now().strftime('%Y-%m-%d %H:%M')}` using `gb_render --probe`.",
        "",
        "> **100% Native GarageBand Upgrade (`scripts/gb_caf_sampler.py`)**: Even when `AVAudioUnitSampler` fails with `-10868` / `-43` on consolidated `.caf` patches, `scripts/gb_caf_sampler.py` reads the installed GarageBand / Logic EXS zone maps and `.caf` / `.wav` studio sample banks directly (`afconvert` + polyphase `44.1 -> 48 kHz` resampling) to render **Steinway D-274 Grand Piano** (`Steinway Piano_consolidated.caf`), **SoCal Live Studio Drum Kit** (6 `SoCal Kit *_consolidated.caf` banks with Hi-Hat choke & round-robin), **Studio Acoustic Guitar** (`Acoustic Guitar_consolidated.caf`), and **Rhodes EPiano Mrk II** (`Alchemy Samples/.../EPiano Mrk II/*.wav`) with **0% FluidR3 GM dependency**.",
        "",
        "## Summary",
        f"- **Total `.exs` files discovered**: `{len(records)}`",
        f"- **`WORKING_AUDIBLE`** (load OK & produce audio): `{counts['WORKING_AUDIBLE']}`",
        f"- **`LOAD_OK_SILENT`** (load OK, silent across probed MIDI notes): `{counts['LOAD_OK_SILENT']}`",
        f"- **`FAILED`** (e.g., `-43` missing sound-library samples / `-10868`): `{counts['FAILED']}`",
        "",
        "> Tip: If you open GarageBand → *Sound Library → Download All Available Sounds*, re-run `scripts/probe_exs_inventory.py` to refresh this inventory.",
        "",
    ]

    for cat in cat_order:
        items = by_cat.get(cat, [])
        if not items:
            continue
        md.append(f"## {cat} ({len(items)})")
        md.append("| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in items:
            rel_path = r["path"].replace("/Library/Application Support/", "")
            if r["status"] == "WORKING_AUDIBLE":
                note_info = f"`{r['bestNote']}`"
                rms_s = f"`{r['rms']:.4f}`"
                peak_s = f"`{r['peak']:.4f}`"
                extra = f"`gain ~{r['recommendedGain']}`"
            elif r["status"] == "LOAD_OK_SILENT":
                note_info = "—"
                rms_s = "`0.0000`"
                peak_s = "`0.0000`"
                extra = "Silent on probed notes"
            else:
                note_info = "—"
                rms_s = "—"
                peak_s = "—"
                extra = f"`code={r['errorCode']}` ({r['error']})"
            md.append(f"| `{r['status']}` | {r['name']} | `{rel_path}` | {note_info} | {rms_s} | {peak_s} | {extra} |")
        md.append("")

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(md), encoding="utf-8")
    print(f"Probed {len(records)} EXS files -> WORKING_AUDIBLE={counts['WORKING_AUDIBLE']}, LOAD_OK_SILENT={counts['LOAD_OK_SILENT']}, FAILED={counts['FAILED']}")
    print("Working audible instruments:")
    for r in records:
        if r["status"] == "WORKING_AUDIBLE":
            print(f"  [{r['category']}] {r['name']} | bestNote={r['bestNote']} rms={r['rms']:.4f} gain~{r['recommendedGain']}")


if __name__ == "__main__":
    main()
