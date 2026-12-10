"""Background worker: runs the queue one file after another (QThread)."""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from core.audio_engine import CREATE_NO_WINDOW, EditPlan, JobSpec, build_command, probe_duration


@dataclass
class JobResult:
    source: str
    output: str = ""
    ok: bool = False
    cancelled: bool = False
    seconds: float = 0.0
    error: str = ""


class AudioBatchWorker(QThread):
    job_started = Signal(int, int, str)            # row index, total, file name
    job_progress = Signal(float, float, str, str)  # percent, seconds done, fps, speed
    job_finished = Signal(object, int)             # JobResult, row index
    log_line = Signal(str, str)                    # text, colour kind
    batch_finished = Signal(bool)                  # cancelled?

    def __init__(self, jobs: list[JobSpec], plan: EditPlan, ffmpeg: str,
                 ffprobe: str | None, parent=None) -> None:
        super().__init__(parent)
        self._jobs = jobs
        self._plan = plan
        self._ffmpeg = ffmpeg
        self._ffprobe = ffprobe
        self._proc: subprocess.Popen | None = None
        self._cancel = False
        self._durations: dict[str, float | None] = {}

    def request_cancel(self) -> None:
        self._cancel = True
        proc = self._proc
        if proc is not None and proc.poll() is None:
            proc.terminate()

    def run(self) -> None:
        total = len(self._jobs)
        for index, job in enumerate(self._jobs):
            if self._cancel:
                self.job_finished.emit(JobResult(job.source, job.output, cancelled=True), index)
                continue
            self.job_started.emit(index, total, Path(job.output).name)
            result = self._run_job(job)
            if result.ok:
                self.log_line.emit(f"Done: {Path(result.output).name} ({result.seconds:.1f} s)", "success")
            elif result.cancelled:
                self.log_line.emit(f"Cancelled: {Path(job.source).name}", "warning")
            else:
                self.log_line.emit(f"Failed: {Path(job.source).name}\n{result.error}", "error")
            self.job_finished.emit(result, index)
        self.batch_finished.emit(self._cancel)

    # ----------------------------------------------------------- internals --
    def _duration(self, path: str) -> float | None:
        if path not in self._durations:
            self._durations[path] = probe_duration(self._ffprobe, path)
        return self._durations[path]

    def _expected_seconds(self, job: JobSpec) -> float | None:
        """Length of the finished file, used for the progress percentage."""
        main = self._duration(job.source)
        if main is None:
            return None
        if self._plan.preview_seconds > 0:
            main = min(main, self._plan.preview_seconds)
        total = main
        for path in (self._plan.intro, self._plan.outro):
            if path:
                total += self._duration(path) or 0.0
        boundaries = int(bool(self._plan.intro)) + int(bool(self._plan.outro))
        return total + boundaries * self._plan.gap_ms / 1000.0

    def _run_job(self, job: JobSpec) -> JobResult:
        started = time.monotonic()
        expected = self._expected_seconds(job)
        cmd = build_command(self._ffmpeg, self._plan, job)
        self.log_line.emit(f"Encoding {Path(job.source).name} ...", "command")
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            return JobResult(job.source, job.output, error=str(exc))
        self._proc = proc
        stats: dict[str, str] = {}
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key in ("out_time_us", "out_time_ms"):
                try:
                    seconds = float(value) / 1_000_000.0  # ffmpeg reports microseconds here
                except ValueError:
                    continue
                percent = min(100.0, seconds / expected * 100.0) if expected else 0.0
                self.job_progress.emit(percent, seconds, stats.get("fps", ""), stats.get("speed", ""))
            elif key in ("fps", "speed"):
                stats[key] = value
        stderr = proc.stderr.read()
        code = proc.wait()
        self._proc = None

        if self._cancel:
            if os.path.exists(job.output):
                try:
                    os.remove(job.output)
                except OSError:
                    pass
            return JobResult(job.source, job.output, cancelled=True)
        if code != 0:
            return JobResult(job.source, job.output,
                             error=stderr.strip() or f"FFmpeg exited with code {code}")
        return JobResult(job.source, job.output, ok=True, seconds=time.monotonic() - started)
