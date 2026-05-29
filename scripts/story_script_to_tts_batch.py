#!/usr/bin/env python3
"""Emit tts_batch.jsonl from script.json (supports shots)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def iter_lines(script: dict):
    for scene in script.get("scenes", []):
        shots = scene.get("shots")
        if shots:
            for shot in shots:
                for line in shot.get("lines", []):
                    yield line
        else:
            for line in scene.get("lines", []):
                yield line


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("script", type=Path)
    p.add_argument("-o", "--output", type=Path, default=None)
    args = p.parse_args()

    script = json.loads(args.script.read_text(encoding="utf-8"))
    voices = script["voices"]
    root = args.script.parent
    out = args.output or root / "tts_batch.jsonl"

    rows = []
    for line in iter_lines(script):
        cid = line["character_id"]
        v = voices[cid]
        rows.append(
            {
                "text": line["text"],
                "output": str(root / line["audio"]),
                "voice": v["voice"],
                "language": v["language"],
                "speaking_rate": v["speaking_rate"],
                "pitch": v.get("pitch", 0),
                "volume_gain_db": v.get("volume_gain_db", 0),
            }
        )

    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} lines → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
