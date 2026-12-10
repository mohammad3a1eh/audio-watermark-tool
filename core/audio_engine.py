"""FFmpeg helpers and command building (no Qt, so it can be tested alone).

One job = one audio file:

    [intro] -> [gap] -> main -> [gap] -> [outro]   (concat, resampled to one format)
    -> encode (format, bitrate, mono/stereo) -> tags -> optional cover art
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from core.formats import BITRATES, CODECS, LOSSY

SAMPLE_RATE = 44100
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_tool(name: str) -> str | None:
    """ffmpeg / ffprobe: FFMPEG_PATH / FFPROBE_PATH env var, then the system PATH."""
    env = os.environ.get(f"{name.upper()}_PATH")
    if env and os.path.isfile(env):
        return env
    return shutil.which(name)


@dataclass
class EditPlan:
    intro: str = ""
    outro: str = ""
    gap_ms: int = 0
    cover: str = ""
    tags: dict[str, str] = field(default_factory=dict)  # may contain "{name}"
    track_start: int = 0
    output_format: str = "mp3"
    quality: str = "Medium"
    mono: bool = False
    preview_seconds: float = 0.0  # > 0: only the first N seconds of the main file


@dataclass
class JobSpec:
    source: str
    output: str
    index: int  # position in the queue (used for the track number)


def tags_for(plan: EditPlan, job: JobSpec) -> dict[str, str]:
    stem = Path(job.source).stem
    result: dict[str, str] = {}
    for key, value in plan.tags.items():
        value = value.replace("{name}", stem).strip()
        if value:
            result[key] = value
    if plan.track_start > 0:
        result["track"] = str(plan.track_start + job.index)
    return result


def build_command(ffmpeg: str, plan: EditPlan, job: JobSpec) -> list[str]:
    fmt = plan.output_format
    layout = "mono" if plan.mono else "stereo"
    channels = 1 if plan.mono else 2

    inputs: list[str] = [job.source]          # input 0 = main file
    seq: list[int] = []                       # play order (input indexes)
    if plan.intro:
        inputs.append(plan.intro)
        seq.append(len(inputs) - 1)
    seq.append(0)
    if plan.outro:
        inputs.append(plan.outro)
        seq.append(len(inputs) - 1)

    cover_index = None
    if plan.cover and fmt != "wav":           # WAV cannot hold cover art
        inputs.append(plan.cover)
        cover_index = len(inputs) - 1

    graph: list[str] = []
    labels: list[str] = []
    for pos, idx in enumerate(seq):
        filters = [f"aresample={SAMPLE_RATE}", f"aformat=sample_fmts=fltp:channel_layouts={layout}"]
        if idx == 0 and plan.preview_seconds > 0:
            filters = [f"atrim=0:{plan.preview_seconds:g}", "asetpts=PTS-STARTPTS"] + filters
        graph.append(f"[{idx}:a]{','.join(filters)}[a{pos}]")
        labels.append(f"a{pos}")
        if pos < len(seq) - 1 and plan.gap_ms > 0:
            graph.append(f"anullsrc=channel_layout={layout}:sample_rate={SAMPLE_RATE}"
                         f":duration={plan.gap_ms / 1000:.3f}[g{pos}]")
            labels.append(f"g{pos}")
    graph.append("".join(f"[{label}]" for label in labels)
                 + f"concat=n={len(labels)}:v=0:a=1[aout]")
    if cover_index is not None:
        # keep only the first frame of the picture; the audio keeps its full length
        graph.append(f"[{cover_index}:v]scale=800:800:force_original_aspect_ratio=decrease,"
                     "format=yuvj420p,trim=end_frame=1,setpts=PTS-STARTPTS[cov]")

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    for path in inputs:
        cmd += ["-i", path]
    cmd += ["-filter_complex", ";".join(graph), "-map", "[aout]"]
    if cover_index is not None:
        cmd += ["-map", "[cov]", "-c:v", "mjpeg", "-disposition:v:0", "attached_pic"]
    cmd += ["-c:a", CODECS[fmt]]
    if fmt in LOSSY:
        cmd += ["-b:a", BITRATES[plan.quality]]
    if fmt == "flac":
        cmd += ["-compression_level", "8"]
    cmd += ["-ar", str(SAMPLE_RATE), "-ac", str(channels), "-map_metadata", "-1"]
    for key, value in tags_for(plan, job).items():
        cmd += ["-metadata", f"{key}={value}"]
    if fmt == "mp3":
        cmd += ["-id3v2_version", "3"]
    cmd.append(job.output)
    return cmd


def probe_duration(ffprobe: str | None, path: str) -> float | None:
    if not ffprobe:
        return None
    try:
        out = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=60, creationflags=CREATE_NO_WINDOW,
        )
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
