"""Settings saved as JSON in the user's folder. Values are type-checked on load."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from core.formats import FORMATS, PLACEMENTS, QUALITIES

SETTINGS_DIR = Path.home() / ".audio_editor_pro"
SETTINGS_FILE = SETTINGS_DIR / "settings.json"


@dataclass
class AppSettings:
    theme: str = "dark"

    # intro / outro
    placement: str = "Both"
    intro_path: str = ""
    outro_path: str = ""
    same_clip: bool = False
    gap_ms: int = 0

    # cover and metadata (applied to every file; "{name}" = original file name)
    cover_path: str = ""
    title: str = "{name}"
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    genre: str = ""
    year: str = ""
    composer: str = ""
    comment: str = ""
    track_start: int = 0

    # output
    output_format: str = "mp3"
    quality: str = "Medium"
    mono: bool = False
    name_prefix: str = ""
    name_suffix: str = "_final"
    output_dir: str = ""

    last_files: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.last_files is None:
            self.last_files = []

    def save(self, path: Path | str = SETTINGS_FILE) -> None:
        path = Path(path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass  # saving settings is optional

    @classmethod
    def load(cls, path: Path | str = SETTINGS_FILE) -> "AppSettings":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls.from_dict(data if isinstance(data, dict) else {})

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppSettings":
        defaults = cls()
        values: dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in data:
                continue
            default = getattr(defaults, f.name)
            value = data[f.name]
            try:
                if isinstance(default, bool):
                    value = bool(value)
                elif isinstance(default, int):
                    value = int(value)
                elif isinstance(default, str):
                    value = str(value)
                elif isinstance(default, list):
                    value = [p for p in value if isinstance(p, str)] if isinstance(value, list) else []
            except (TypeError, ValueError):
                value = default
            values[f.name] = value
        s = cls(**values)
        if s.placement not in PLACEMENTS:
            s.placement = defaults.placement
        if s.output_format not in FORMATS:
            s.output_format = defaults.output_format
        if s.quality not in QUALITIES:
            s.quality = defaults.quality
        if s.theme not in ("dark", "light"):
            s.theme = defaults.theme
        s.gap_ms = max(0, min(5000, s.gap_ms))
        s.track_start = max(0, min(9999, s.track_start))
        return s
