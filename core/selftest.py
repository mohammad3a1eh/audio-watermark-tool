"""End-to-end check of the FFmpeg pipeline (used by the build scripts and `main.py --selftest`)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from core.audio_engine import CREATE_NO_WINDOW, EditPlan, JobSpec, build_command, find_tool, probe_duration


def run() -> int:
    ffmpeg, ffprobe = find_tool("ffmpeg"), find_tool("ffprobe")
    if not ffmpeg or not ffprobe:
        print("[FAIL] FFmpeg / FFprobe not found.")
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        tone = d / "tone.wav"
        cover = d / "cover.png"
        for cmd in (
            [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=2", str(tone)],
            [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:s=300x300:d=1",
             "-frames:v", "1", str(cover)],
        ):
            subprocess.run(cmd, check=True, creationflags=CREATE_NO_WINDOW)

        for fmt in ("mp3", "m4a", "flac", "wav"):
            out = d / f"out.{fmt}"
            plan = EditPlan(intro=str(tone), outro=str(tone), gap_ms=200, cover=str(cover),
                            tags={"title": "{name}"}, output_format=fmt, quality="Small Size")
            job = JobSpec(source=str(tone), output=str(out), index=0)
            result = subprocess.run(build_command(ffmpeg, plan, job), capture_output=True,
                                    text=True, creationflags=CREATE_NO_WINDOW)
            duration = probe_duration(ffprobe, str(out)) if result.returncode == 0 else None
            # intro 2 s + gap 0.2 + main 2 s + gap 0.2 + outro 2 s = about 6.4 s
            if duration is None or abs(duration - 6.4) > 0.3:
                print(f"[FAIL] {fmt}: {result.stderr.strip() or 'wrong duration ' + str(duration)}")
                return 1
            print(f"[OK] {fmt}: {duration:.2f} s")
    print("Self-test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(run())
