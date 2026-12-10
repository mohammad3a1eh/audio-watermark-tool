"""Main window (same layout as Video Creator Pro).

  left   : 1. audio queue and the selected file's details
  right  : tabs 2. Intro & Outro, 3. Cover & Metadata, 4. Output
  bottom : progress and log, with the action buttons
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QActionGroup, QCloseEvent, QDesktopServices, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QRadioButton,
    QScrollArea, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from core.audio_engine import EditPlan, JobSpec, find_tool
from core.formats import FORMATS, LOSSY, PLACEMENTS, QUALITIES
from core.settings import AppSettings
from core.utils import format_bytes, safe_name, unique_path
from ui.theme import theme_stylesheet
from widgets.audio_list import AudioListWidget
from widgets.drop_zone import DropZone
from widgets.progress_panel import ProgressPanel
from workers.audio_worker import AudioBatchWorker, JobResult

WINDOW_TITLE = "Audio Editor Pro"
PREVIEW_SECONDS = 20.0

HOW_TO_USE = """\
<h2>How to use</h2>
<ol>
<li><b>Add audio (1).</b> Click the list or drop several files at once. They are
exported in the order of the list (use Up / Down to change it).</li>
<li><b>Intro &amp; Outro (2).</b> Optional. Choose a clip for the start, the end or both.
The intro and the outro can be two different files, or the same file for both.</li>
<li><b>Cover &amp; Metadata (3).</b> Optional cover image and tags (title, artist, album...).
The same values are written to every file. <i>{name}</i> in the title is replaced by
each file's own name.</li>
<li><b>Output (4).</b> Format, quality, mono, and the file name prefix/suffix.</li>
<li>Press <b>Start Processing</b>. Use <b>Preview 20 Seconds</b> to check the result first.</li>
</ol>
<p>The original file names are kept; only the prefix and suffix are added. Existing
files are never overwritten (<i>name_1.mp3</i>, <i>name_2.mp3</i>...). The originals
are never changed.</p>
"""


class AudioEditorWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        self.setMinimumSize(1120, 780)
        self.resize(1300, 880)

        self._settings = AppSettings.load()
        self._ffmpeg = find_tool("ffmpeg")
        self._ffprobe = find_tool("ffprobe")
        self._batch: AudioBatchWorker | None = None
        self._results: list[JobResult] = []
        self._batch_total = 0
        self._batch_done = 0
        self._preview_mode = False
        self._last_output_dir = ""
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(400)
        self._save_timer.timeout.connect(self._save_settings)

        self._build_ui()
        self._build_menus()
        self._connect()
        self._restore()

        if not self._ffmpeg:
            QTimer.singleShot(200, self._warn_missing_ffmpeg)
        else:
            self.statusBar().showMessage(f"FFmpeg ready: {self._ffmpeg}", 8000)

    # ================================================================ UI ==
    def _build_menus(self) -> None:
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&File")
        add = file_menu.addAction("&Add Audio...")
        add.setShortcut(QKeySequence("Ctrl+O"))
        add.triggered.connect(self._on_add_files)
        remove = file_menu.addAction("&Remove Selected")
        remove.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        remove.triggered.connect(self.audio_list.remove_selected)
        file_menu.addAction("&Clear Queue").triggered.connect(self.audio_list.clear_all)
        file_menu.addSeparator()
        file_menu.addAction("&Quit", self.close, QKeySequence("Ctrl+Q"))

        view_menu = menubar.addMenu("&View")
        group = QActionGroup(self)
        self._theme_actions: dict[str, object] = {}
        for label, value in (("Dark theme", "dark"), ("Light theme", "light")):
            action = view_menu.addAction(label)
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _c=False, v=value: self._set_theme(v))
            self._theme_actions[value] = action

        help_menu = menubar.addMenu("&Help")
        how = help_menu.addAction("&How to Use")
        how.setShortcut(QKeySequence("F1"))
        how.triggered.connect(self._show_help)
        help_menu.addAction("&About").triggered.connect(self._show_about)

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(10)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel(WINDOW_TITLE)
        title.setObjectName("appTitle")
        sub = QLabel("Add an intro and/or outro, a cover image and tags to one or many audio files, "
                     "then export them.")
        sub.setObjectName("appSubtitle")
        titles.addWidget(title)
        titles.addWidget(sub)
        header.addLayout(titles, 1)
        steps = QLabel("1 Audio   \u2192   2 Intro & Outro   \u2192   3 Cover & Tags   \u2192   4 Output")
        steps.setObjectName("hint")
        header.addWidget(steps, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_left())
        splitter.addWidget(self._build_tabs())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([380, 880])
        root.addWidget(splitter, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        self.progress = ProgressPanel()
        bottom.addWidget(self.progress, 1)
        bottom.addWidget(self._build_actions(), 0)
        root.addLayout(bottom)
        self.statusBar().showMessage("Ready. Step 1: add one or more audio files.")

    def _build_left(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        box = QGroupBox("Step 1 - Audio queue")
        bv = QVBoxLayout(box)
        self.audio_list = AudioListWidget()
        self.audio_list.setMinimumHeight(160)
        bv.addWidget(self.audio_list, 1)
        row = QHBoxLayout()
        self.btn_add = QPushButton("Add Audio...")
        self.btn_remove = QPushButton("Remove")
        self.btn_up = QPushButton("Up")
        self.btn_down = QPushButton("Down")
        self.btn_clear = QPushButton("Clear")
        for button in (self.btn_add, self.btn_remove, self.btn_up, self.btn_down, self.btn_clear):
            row.addWidget(button)
        bv.addLayout(row)
        self.count_label = QLabel("No audio files yet.")
        self.count_label.setObjectName("counter")
        bv.addWidget(self.count_label)
        hint = QLabel("Files are exported in queue order. Every file gets the same settings.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        bv.addWidget(hint)
        v.addWidget(box, 1)

        info_box = QGroupBox("Selected file")
        iv = QVBoxLayout(info_box)
        self.file_info = QLabel("Click a file in the queue to see its details.")
        self.file_info.setObjectName("hint")
        self.file_info.setWordWrap(True)
        iv.addWidget(self.file_info)
        v.addWidget(info_box)
        return wrap

    def _build_tabs(self) -> QTabWidget:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._intro_outro_tab()), "2. Intro && Outro")
        self.tabs.addTab(self._scroll(self._cover_tab()), "3. Cover && Metadata")
        self.tabs.addTab(self._scroll(self._output_tab()), "4. Output")
        return self.tabs

    @staticmethod
    def _scroll(widget: QWidget) -> QScrollArea:
        widget.setObjectName("scrollContent")
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(widget)
        return area

    def _intro_outro_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 14, 12, 12)
        v.setSpacing(12)
        hint = QLabel("The intro is played before each file, the outro after it. Use one clip for "
                      "both, or two different clips. Leave empty to skip.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)

        place_box = QGroupBox("Placement")
        ph = QHBoxLayout(place_box)
        self.rb_intro = QRadioButton("Intro only")
        self.rb_outro = QRadioButton("Outro only")
        self.rb_both = QRadioButton("Both")
        self.rb_both.setChecked(True)
        self._place_group = QButtonGroup(self)
        for rb in (self.rb_intro, self.rb_outro, self.rb_both):
            self._place_group.addButton(rb)
            ph.addWidget(rb)
        ph.addStretch(1)
        v.addWidget(place_box)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.intro_box = QGroupBox("Intro (start)")
        iv = QVBoxLayout(self.intro_box)
        self.intro_zone = DropZone("Intro (start)", "audio", parent=self.intro_box)
        self.intro_zone.setMinimumHeight(170)
        iv.addWidget(self.intro_zone, 1)
        btn_intro = QPushButton("Remove Intro")
        btn_intro.clicked.connect(lambda: self.intro_zone.clear())
        iv.addWidget(btn_intro)
        row.addWidget(self.intro_box, 1)

        self.outro_box = QGroupBox("Outro (end)")
        ov = QVBoxLayout(self.outro_box)
        self.outro_zone = DropZone("Outro (end)", "audio", parent=self.outro_box)
        self.outro_zone.setMinimumHeight(170)
        ov.addWidget(self.outro_zone, 1)
        self.same_clip = QCheckBox("Use the intro file as the outro too")
        ov.addWidget(self.same_clip)
        btn_outro = QPushButton("Remove Outro")
        btn_outro.clicked.connect(lambda: self.outro_zone.clear())
        ov.addWidget(btn_outro)
        row.addWidget(self.outro_box, 1)
        v.addLayout(row, 1)

        gap_box = QGroupBox("Silence between the clips")
        gf = QFormLayout(gap_box)
        self.gap_spin = QSpinBox()
        self.gap_spin.setRange(0, 5000)
        self.gap_spin.setSuffix(" ms")
        self.gap_spin.setToolTip("Silence added between intro, the file and the outro.")
        gf.addRow("Gap:", self.gap_spin)
        v.addWidget(gap_box)
        return page

    def _cover_tab(self) -> QWidget:
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(12, 14, 12, 12)
        h.setSpacing(14)

        cover_box = QGroupBox("Cover image (optional)")
        cv = QVBoxLayout(cover_box)
        self.cover_zone = DropZone("Cover image", "cover", parent=cover_box)
        self.cover_zone.setMinimumHeight(260)
        cv.addWidget(self.cover_zone, 1)
        btn_cover = QPushButton("Remove Cover")
        btn_cover.clicked.connect(lambda: self.cover_zone.clear())
        cv.addWidget(btn_cover)
        note = QLabel("The image is attached to every file as album art (MP3, M4A and FLAC). "
                      "WAV files cannot hold cover art.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        cv.addWidget(note)
        h.addWidget(cover_box, 1)

        meta_box = QGroupBox("Metadata (applied to every file)")
        mf = QFormLayout(meta_box)
        self._meta_edits: dict[str, QLineEdit] = {}
        fields = (
            ("title", "Title", "{name} = each file's own name"),
            ("artist", "Artist", ""),
            ("album", "Album", ""),
            ("album_artist", "Album artist", ""),
            ("genre", "Genre", ""),
            ("year", "Year", "e.g. 2026"),
            ("composer", "Composer", ""),
            ("comment", "Comment", ""),
        )
        for key, label, placeholder in fields:
            edit = QLineEdit()
            edit.setPlaceholderText(placeholder)
            self._meta_edits[key] = edit
            mf.addRow(f"{label}:", edit)
        self.track_spin = QSpinBox()
        self.track_spin.setRange(0, 9999)
        self.track_spin.setSpecialValueText("Off")
        self.track_spin.setToolTip("Off = no track number. 1 = first file is track 1, the next is track 2...")
        mf.addRow("Track number start:", self.track_spin)
        h.addWidget(meta_box, 1)
        return page

    def _output_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(12, 14, 12, 12)
        v.setSpacing(12)

        quality_box = QGroupBox("Format and size")
        qf = QFormLayout(quality_box)
        self.format_combo = QComboBox()
        self.format_combo.addItems(FORMATS)
        self.format_combo.setToolTip("MP3 and M4A are compressed. FLAC is lossless. WAV is uncompressed.")
        self.quality_combo = QComboBox()
        self.quality_combo.addItems(QUALITIES)
        self.quality_combo.setToolTip("High = 256 kbps, Medium = 128 kbps, Small Size = 64 kbps (MP3 and M4A).")
        self.mono_check = QCheckBox("Mono (smaller file, good for speech)")
        qf.addRow("Format:", self.format_combo)
        qf.addRow("Quality:", self.quality_combo)
        qf.addRow("", self.mono_check)
        v.addWidget(quality_box)

        name_box = QGroupBox("File name and folder")
        nf = QFormLayout(name_box)
        self.prefix_edit = QLineEdit()
        self.prefix_edit.setPlaceholderText("e.g. promo_")
        self.suffix_edit = QLineEdit()
        self.suffix_edit.setPlaceholderText("e.g. _final")
        self.example_label = QLabel("")
        self.example_label.setObjectName("hint")
        nf.addRow("Prefix:", self.prefix_edit)
        nf.addRow("Suffix:", self.suffix_edit)
        nf.addRow("Example:", self.example_label)
        dir_row = QHBoxLayout()
        self.output_dir_edit = QLineEdit()
        self.output_dir_edit.setPlaceholderText("Empty = same folder as each original file")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._browse_output_dir)
        dir_row.addWidget(self.output_dir_edit, 1)
        dir_row.addWidget(browse)
        nf.addRow("Output folder:", dir_row)
        v.addWidget(name_box)
        v.addStretch(1)
        return page

    def _build_actions(self) -> QWidget:
        wrap = QWidget()
        v = QVBoxLayout(wrap)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        self.btn_start = QPushButton("Start Processing")
        self.btn_start.setObjectName("primary")
        self.btn_start.setMinimumHeight(48)
        self.btn_preview = QPushButton("Preview 20 Seconds")
        self.btn_preview.setToolTip("Make a short test file (intro + first 20 seconds + outro) and open it.")
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_open = QPushButton("Open Output Folder")
        self.btn_open.setEnabled(False)
        v.addStretch(1)
        for button in (self.btn_start, self.btn_preview, self.btn_cancel, self.btn_open):
            button.setMinimumWidth(190)
            v.addWidget(button)
        v.addStretch(1)
        return wrap

    # ============================================================ wiring ==
    def _connect(self) -> None:
        self.btn_add.clicked.connect(self._on_add_files)
        self.btn_remove.clicked.connect(self.audio_list.remove_selected)
        self.btn_clear.clicked.connect(self.audio_list.clear_all)
        self.btn_up.clicked.connect(lambda: self.audio_list.move_current(-1))
        self.btn_down.clicked.connect(lambda: self.audio_list.move_current(1))
        self.audio_list.changed.connect(self._on_list_changed)
        self.audio_list.currentItemChanged.connect(lambda *_: self._on_file_selected())

        self.intro_zone.changed.connect(self._on_settings_changed)
        self.outro_zone.changed.connect(self._on_settings_changed)
        self.intro_zone.rejected.connect(self._reject_audio)
        self.outro_zone.rejected.connect(self._reject_audio)
        self.cover_zone.changed.connect(self._on_cover_changed)
        self.cover_zone.rejected.connect(lambda p: self._warn("Unsupported file", f"Please choose an image (JPG or PNG).\n{p}"))

        for rb in (self.rb_intro, self.rb_outro, self.rb_both):
            rb.toggled.connect(self._on_settings_changed)
        self.same_clip.toggled.connect(self._on_settings_changed)
        self.gap_spin.valueChanged.connect(self._on_settings_changed)
        for edit in self._meta_edits.values():
            edit.textChanged.connect(self._on_settings_changed)
        self.track_spin.valueChanged.connect(self._on_settings_changed)
        self.format_combo.currentIndexChanged.connect(self._on_settings_changed)
        self.quality_combo.currentIndexChanged.connect(self._on_settings_changed)
        self.mono_check.toggled.connect(self._on_settings_changed)
        self.prefix_edit.textChanged.connect(self._on_settings_changed)
        self.suffix_edit.textChanged.connect(self._on_settings_changed)
        self.output_dir_edit.textChanged.connect(self._on_settings_changed)

        self.btn_start.clicked.connect(self._on_start)
        self.btn_preview.clicked.connect(self._on_preview)
        self.btn_cancel.clicked.connect(self._on_cancel)
        self.btn_open.clicked.connect(self._on_open_output)

    # ========================================================= settings ==
    def _restore(self) -> None:
        s = self._settings
        self._set_theme(s.theme, remember=False)
        self._set_placement(s.placement)
        self.same_clip.setChecked(s.same_clip)
        self.gap_spin.setValue(s.gap_ms)
        for key, edit in self._meta_edits.items():
            edit.setText(getattr(s, key))
        self.track_spin.setValue(s.track_start)
        self._set_combo(self.format_combo, s.output_format)
        self._set_combo(self.quality_combo, s.quality)
        self.mono_check.setChecked(s.mono)
        self.prefix_edit.setText(s.name_prefix)
        self.suffix_edit.setText(s.name_suffix)
        self.output_dir_edit.setText(s.output_dir)

        for zone, path in ((self.intro_zone, s.intro_path), (self.outro_zone, s.outro_path),
                           (self.cover_zone, s.cover_path)):
            if path and Path(path).is_file():
                zone.set_path(path)
        if self.cover_zone.path:
            self._on_cover_changed(self.cover_zone.path)

        existing = [p for p in s.last_files if Path(p).is_file()]
        if existing:
            self.audio_list.add_paths(existing)
        self._refresh_all()

    @staticmethod
    def _set_combo(combo: QComboBox, value: str) -> None:
        index = combo.findText(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _placement(self) -> str:
        if self.rb_intro.isChecked():
            return "Intro only"
        if self.rb_outro.isChecked():
            return "Outro only"
        return "Both"

    def _set_placement(self, value: str) -> None:
        {"Intro only": self.rb_intro, "Outro only": self.rb_outro}.get(value, self.rb_both).setChecked(True)

    def _gather(self) -> AppSettings:
        s = self._settings
        s.placement = self._placement()
        s.intro_path = self.intro_zone.path
        s.outro_path = self.outro_zone.path
        s.same_clip = self.same_clip.isChecked()
        s.gap_ms = self.gap_spin.value()
        s.cover_path = self.cover_zone.path
        for key, edit in self._meta_edits.items():
            setattr(s, key, edit.text().strip())
        s.track_start = self.track_spin.value()
        s.output_format = self.format_combo.currentText()
        s.quality = self.quality_combo.currentText()
        s.mono = self.mono_check.isChecked()
        s.name_prefix = self.prefix_edit.text()
        s.name_suffix = self.suffix_edit.text()
        s.output_dir = self.output_dir_edit.text().strip()
        s.last_files = self.audio_list.paths()
        return s

    def _save_settings(self) -> None:
        self._gather().save()

    def _on_settings_changed(self, *_args) -> None:
        self._refresh_all()
        self._save_timer.start()

    def _refresh_all(self) -> None:
        placement = self._placement()
        self.intro_box.setEnabled(placement != "Outro only")
        self.outro_box.setEnabled(placement != "Intro only")
        self.outro_zone.setEnabled(not self.same_clip.isChecked())
        fmt = self.format_combo.currentText()
        self.quality_combo.setEnabled(fmt in LOSSY)
        prefix = self.prefix_edit.text()
        suffix = self.suffix_edit.text()
        self.example_label.setText(f"{safe_name(prefix + 'song' + suffix, 'audio_final')}.{fmt}")
        self.btn_start.setEnabled(self._batch is None)
        self.btn_preview.setEnabled(self._batch is None)

    # ============================================================ queue ==
    def _on_add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose audio files", "",
            "Audio files (*.mp3 *.wav *.flac *.m4a *.aac *.ogg *.opus *.wma *.aiff *.aif);;All files (*)",
        )
        if paths:
            added, rejected = self.audio_list.add_paths(paths)
            if rejected:
                self._warn("Some files were skipped",
                           "These files are not supported audio files:\n\n" + "\n".join(rejected))
            if added:
                self.statusBar().showMessage(f"Added {added} file(s).", 5000)

    def _on_list_changed(self) -> None:
        n = self.audio_list.count()
        self.count_label.setText("No audio files yet." if n == 0 else
                                 f"{n} file(s) in the queue - all get the same settings")
        self._on_settings_changed()
        if n == 0:
            self.file_info.setText("Click a file in the queue to see its details.")

    def _on_file_selected(self) -> None:
        path = self.audio_list.current_path()
        if not path:
            return
        try:
            size = format_bytes(os.path.getsize(path))
        except OSError:
            size = "unknown"
        status = {"": "waiting", "running": "processing", "done": "done",
                  "failed": "failed", "cancelled": "cancelled"}.get(
            self.audio_list.status_of(self.audio_list.currentRow()), "waiting")
        self.file_info.setText(f"Name: {Path(path).name}\nSize: {size}\nFormat: {Path(path).suffix.lower()}"
                               f"\nFolder: {Path(path).parent}\nStatus: {status}")

    def _reject_audio(self, path: str) -> None:
        self._warn("Unsupported file", "Please choose an audio file (MP3, WAV, FLAC, M4A...).\n" + path)

    def _on_cover_changed(self, path: str) -> None:
        self.cover_zone.set_thumbnail(QPixmap(path) if path else None, "")
        self._on_settings_changed()

    def _browse_output_dir(self) -> None:
        start = self.output_dir_edit.text() or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Choose output folder", start)
        if folder:
            self.output_dir_edit.setText(folder)

    # ====================================================== build & check ==
    def _make_plan(self, s: AppSettings, preview_seconds: float = 0.0) -> EditPlan:
        intro = s.intro_path if s.placement in ("Intro only", "Both") else ""
        outro = ""
        if s.placement in ("Outro only", "Both"):
            outro = s.intro_path if s.same_clip else s.outro_path
        tags = {
            "title": s.title, "artist": s.artist, "album": s.album,
            "album_artist": s.album_artist, "genre": s.genre, "date": s.year,
            "composer": s.composer, "comment": s.comment,
        }
        return EditPlan(intro=intro, outro=outro, gap_ms=s.gap_ms, cover=s.cover_path, tags=tags,
                        track_start=s.track_start, output_format=s.output_format, quality=s.quality,
                        mono=s.mono, preview_seconds=preview_seconds)

    def _validate(self, s: AppSettings) -> str | None:
        if not self._ffmpeg:
            return "FFmpeg is not installed."
        if s.placement in ("Intro only", "Both") and not s.intro_path:
            return "You chose an intro, but no intro file is selected.\nChoose one, or select 'Outro only'."
        if s.placement in ("Outro only", "Both") and not (s.outro_path or (s.same_clip and s.intro_path)):
            return ("You chose an outro, but no outro file is selected.\n"
                    "Choose one, tick 'Use the intro file as the outro too', or select 'Intro only'.")
        for label, path in (("intro", s.intro_path), ("outro", s.outro_path), ("cover", s.cover_path)):
            if path and not Path(path).is_file():
                return f"The {label} file no longer exists. Please choose it again."
        if s.output_dir:
            try:
                Path(s.output_dir).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                return f"The output folder cannot be used:\n{exc}"
        return None

    def _build_jobs(self, files: list[str], s: AppSettings) -> list[JobSpec]:
        jobs: list[JobSpec] = []
        reserved: set[str] = set()
        for index, source in enumerate(files):
            src = Path(source)
            directory = Path(s.output_dir) if s.output_dir else src.parent
            stem = safe_name(f"{s.name_prefix}{src.stem}{s.name_suffix}", fallback="audio_final")
            candidate = unique_path(directory, f"{stem}.{s.output_format}")
            counter = 1
            while str(candidate) in reserved:
                candidate = directory / f"{stem}_{counter}.{s.output_format}"
                counter += 1
            reserved.add(str(candidate))
            jobs.append(JobSpec(source=source, output=str(candidate), index=index))
        return jobs

    # ========================================================= running ==
    def _on_start(self) -> None:
        files = self.audio_list.paths()
        if not files:
            self._warn("No audio files", "Step 1: add at least one audio file to the queue.")
            return
        s = self._gather()
        problem = self._validate(s)
        if problem:
            self._warn("Please check the settings", problem)
            return
        self._save_settings()
        self._launch(self._build_jobs(files, s), self._make_plan(s), "Processing", preview=False)

    def _on_preview(self) -> None:
        path = self.audio_list.current_path() or (self.audio_list.paths() or [""])[0]
        if not path:
            self._warn("No audio file", "Add an audio file first, then press Preview.")
            return
        s = self._gather()
        problem = self._validate(s)
        if problem:
            self._warn("Please check the settings", problem)
            return
        preview_dir = Path(tempfile.gettempdir()) / "audio_editor_pro" / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        output = str(preview_dir / f"preview_{Path(path).stem}.{s.output_format}")
        job = JobSpec(source=path, output=output, index=0)
        self._launch([job], self._make_plan(s, PREVIEW_SECONDS), "Preview", preview=True)

    def _launch(self, jobs: list[JobSpec], plan: EditPlan, title: str, preview: bool) -> None:
        self._preview_mode = preview
        self._results = []
        self._batch_total = len(jobs)
        self._batch_done = 0
        self.progress.reset(len(jobs))
        self.progress.write(f"--- {title}: {len(jobs)} file(s) ---", "info")
        if not preview:
            self.audio_list.reset_status()
        self._set_busy(True)
        self._batch = AudioBatchWorker(jobs, plan, self._ffmpeg, self._ffprobe, self)
        self._batch.job_started.connect(self._on_job_started)
        self._batch.job_progress.connect(self._on_job_progress)
        self._batch.log_line.connect(lambda t, k: self.progress.write(t, k))
        self._batch.job_finished.connect(self._on_job_finished)
        self._batch.batch_finished.connect(self._on_batch_finished)
        self._batch.finished.connect(self._on_thread_finished)
        self.statusBar().showMessage(f"{title} started...")
        self._batch.start()

    def _set_busy(self, busy: bool) -> None:
        self.btn_start.setEnabled(not busy)
        self.btn_preview.setEnabled(not busy)
        self.btn_cancel.setEnabled(busy)
        for w in (self.btn_add, self.btn_remove, self.btn_clear, self.btn_up, self.btn_down,
                  self.audio_list, self.tabs):
            w.setEnabled(not busy)
        self.btn_open.setEnabled(bool(self._last_output_dir))

    def _on_job_started(self, index: int, total: int, name: str) -> None:
        self.progress.set_job(index + 1, total, name)
        self.progress.write(f"[{index + 1}/{total}] Starting: {name}", "info")
        if not self._preview_mode:
            self.audio_list.set_status(index, "running")

    def _on_job_progress(self, percent: float, seconds: float, fps: str, speed: str) -> None:
        self.progress.set_job_progress(percent, seconds, 0, fps, speed)

    def _on_job_finished(self, result: JobResult, index: int) -> None:
        self._results.append(result)
        self._batch_done += 1
        self.progress.set_batch_done(self._batch_done, self._batch_total)
        if result.ok:
            self._last_output_dir = str(Path(result.output).parent)
            self.btn_open.setEnabled(True)
            status = "done"
        elif result.cancelled:
            status = "cancelled"
        else:
            status = "failed"
        if not self._preview_mode:
            self.audio_list.set_status(index, status)

    def _on_batch_finished(self, cancelled: bool) -> None:
        ok = [r for r in self._results if r.ok]
        failed = [r for r in self._results if not r.ok and not r.cancelled]
        if self._preview_mode and ok:
            QDesktopServices.openUrl(QUrl.fromLocalFile(ok[0].output))
            self.progress.write("Preview opened in your audio player.", "success")
        text = (f"Cancelled. {len(ok)} finished, {len(failed)} failed." if cancelled
                else f"Finished. {len(ok)} succeeded, {len(failed)} failed.")
        self.progress.set_finished(text)
        self.progress.write(text, "success" if not failed else "warning")
        self.statusBar().showMessage(text, 10000)

        if self._preview_mode:
            if not ok and failed:
                self._show_failures(failed)
            return
        if cancelled:
            QMessageBox.information(self, "Cancelled", text)
        elif failed and not ok:
            self._show_failures(failed)
        elif failed:
            QMessageBox.warning(self, "Finished with errors",
                                f"{len(ok)} file(s) were created, {len(failed)} failed.\n\n"
                                + self._failure_text(failed))
        else:
            QMessageBox.information(self, "Finished",
                                    f"{len(ok)} file(s) were created successfully.\n\nSaved in:\n{self._last_output_dir}")

    def _on_thread_finished(self) -> None:
        self._batch = None
        self._set_busy(False)
        self._refresh_all()

    def _on_cancel(self) -> None:
        if self._batch is not None:
            self.progress.write("Cancelling...", "warning")
            self.btn_cancel.setEnabled(False)
            self._batch.request_cancel()

    def _on_open_output(self) -> None:
        if self._last_output_dir and Path(self._last_output_dir).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_output_dir))

    def _show_failures(self, failed: list[JobResult]) -> None:
        QMessageBox.critical(self, "Processing failed", self._failure_text(failed))

    @staticmethod
    def _failure_text(failed: list[JobResult]) -> str:
        lines = []
        for r in failed[:6]:
            first = (r.error or "Unknown error").splitlines()[0]
            lines.append(f"{Path(r.source).name}: {first}")
        if len(failed) > 6:
            lines.append(f"... and {len(failed) - 6} more (see the log)")
        return "\n".join(lines)

    # ============================================================ misc ==
    def _warn(self, title: str, text: str) -> None:
        QMessageBox.warning(self, title, text)

    def _warn_missing_ffmpeg(self) -> None:
        QMessageBox.critical(
            self, "FFmpeg not found",
            "FFmpeg and FFprobe could not be found.\n\n"
            "Windows: install with  winget install ffmpeg  (then restart the program).\n"
            "Linux: install with  sudo apt install ffmpeg\n\n"
            "Or set the FFMPEG_PATH and FFPROBE_PATH environment variables.",
        )

    def _set_theme(self, theme: str, remember: bool = True) -> None:
        if theme not in ("dark", "light"):
            theme = "dark"
        QApplication.instance().setStyleSheet(theme_stylesheet(theme))
        self._theme_actions[theme].setChecked(True)
        self._settings.theme = theme
        if remember:
            self._save_timer.start()

    def _show_help(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("How to Use")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(HOW_TO_USE)
        box.exec()

    def _show_about(self) -> None:
        QMessageBox.about(
            self, "About",
            f"<h3>{WINDOW_TITLE}</h3>"
            "<p>Intro, outro, cover art and tags for one or many audio files, with compression.</p>"
            "<p>Built with Python, PySide6 and FFmpeg.</p>",
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._batch is not None and self._batch.isRunning():
            self._batch.request_cancel()
            self._batch.wait(20000)
        self._save_settings()
        super().closeEvent(event)
