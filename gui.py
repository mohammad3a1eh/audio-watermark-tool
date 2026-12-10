import sys
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QFileDialog, QListWidget, QLabel, QComboBox, 
    QSlider, QProgressBar, QTextEdit, QRadioButton, QButtonGroup, QFormLayout
)
from PySide6.QtCore import Qt, QThreadPool
from processor import AudioProcessorWorker
import os

class AudioWatermarkerGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Audio Watermarking Batch Tool")
        self.setMinimumSize(700, 600)
        self.threadpool = QThreadPool()
        
        self.input_files = []
        self.watermark_file = None
        self.output_dir = ""

        self.init_ui()
        self.apply_dark_style()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # --- Watermark Selection ---
        watermark_layout = QHBoxLayout()
        self.lbl_watermark = QLabel("Watermark: None")
        btn_watermark = QPushButton("Select Watermark")
        btn_watermark.clicked.connect(self.select_watermark)
        watermark_layout.addWidget(self.lbl_watermark)
        watermark_layout.addWidget(btn_watermark)
        main_layout.addLayout(watermark_layout)

        # --- Input Files ---
        main_layout.addWidget(QLabel("Audio Files to Process:"))
        self.list_files = QListWidget()
        main_layout.addWidget(self.list_files)
        
        files_btns = QHBoxLayout()
        btn_add = QPushButton("Add Files")
        btn_add.clicked.connect(self.add_files)
        btn_clear = QPushButton("Clear List")
        btn_clear.clicked.connect(lambda: (self.list_files.clear(), self.input_files.clear()))
        files_btns.addWidget(btn_add)
        files_btns.addWidget(btn_clear)
        main_layout.addLayout(files_btns)

        # --- Settings ---
        settings_group = QWidget()
        settings_layout = QFormLayout(settings_group)

        # Mode
        self.mode_group = QButtonGroup(self)
        self.rb_intro = QRadioButton("Intro Only")
        self.rb_outro = QRadioButton("Outro Only")
        self.rb_both = QRadioButton("Both Intro & Outro")
        self.rb_both.setChecked(True)
        self.mode_group.addButton(self.rb_intro)
        self.mode_group.addButton(self.rb_outro)
        self.mode_group.addButton(self.rb_both)
        
        mode_widget = QWidget()
        mode_hl = QHBoxLayout(mode_widget)
        mode_hl.setContentsMargins(0,0,0,0)
        mode_hl.addWidget(self.rb_intro)
        mode_hl.addWidget(self.rb_outro)
        mode_hl.addWidget(self.rb_both)
        settings_layout.addRow("Placement:", mode_widget)

        # Gain
        self.sld_gain = QSlider(Qt.Horizontal)
        self.sld_gain.setRange(-20, 10)
        self.sld_gain.setValue(0)
        self.lbl_gain = QLabel("0 dB")
        self.sld_gain.valueChanged.connect(lambda v: self.lbl_gain.setText(f"{v} dB"))
        gain_widget = QWidget()
        gain_hl = QHBoxLayout(gain_widget)
        gain_hl.addWidget(self.sld_gain)
        gain_hl.addWidget(self.lbl_gain)
        settings_layout.addRow("Watermark Gain:", gain_widget)

        # Fade
        self.sld_fade = QSlider(Qt.Horizontal)
        self.sld_fade.setRange(0, 2000)
        self.sld_fade.setValue(500)
        self.lbl_fade = QLabel("500 ms")
        self.sld_fade.valueChanged.connect(lambda v: self.lbl_fade.setText(f"{v} ms"))
        fade_widget = QWidget()
        fade_hl = QHBoxLayout(fade_widget)
        fade_hl.addWidget(self.sld_fade)
        fade_hl.addWidget(self.lbl_fade)
        settings_layout.addRow("Fade Duration:", fade_widget)

        # Gap
        self.sld_gap = QSlider(Qt.Horizontal)
        self.sld_gap.setRange(0, 3000)
        self.sld_gap.setValue(0)
        self.lbl_gap = QLabel("0 ms")
        self.sld_gap.valueChanged.connect(lambda v: self.lbl_gap.setText(f"{v} ms"))
        gap_widget = QWidget()
        gap_hl = QHBoxLayout(gap_widget)
        gap_hl.addWidget(self.sld_gap)
        gap_hl.addWidget(self.lbl_gap)
        settings_layout.addRow("Gap/Silence:", gap_widget)

        # Format
        self.combo_format = QComboBox()
        self.combo_format.addItems(["mp3", "wav", "flac"])
        settings_layout.addRow("Output Format:", self.combo_format)

        main_layout.addWidget(settings_group)

        # --- Output ---
        output_layout = QHBoxLayout()
        self.lbl_output = QLabel("Output: Not selected")
        btn_output = QPushButton("Select Output Folder")
        btn_output.clicked.connect(self.select_output)
        output_layout.addWidget(self.lbl_output)
        output_layout.addWidget(btn_output)
        main_layout.addLayout(output_layout)

        # --- Execution ---
        self.btn_process = QPushButton("Process / Export")
        self.btn_process.setFixedHeight(40)
        self.btn_process.clicked.connect(self.start_processing)
        main_layout.addWidget(self.btn_process)

        self.progress_bar = QProgressBar()
        main_layout.addWidget(self.progress_bar)

        self.log_console = QTextEdit()
        self.log_console.setReadOnly(True)
        main_layout.addWidget(self.log_console)

    def apply_dark_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background-color: #2b2b2b;
                color: #efefef;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            QPushButton {
                background-color: #3d3d3d;
                border: 1px solid #555;
                padding: 5px 15px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #4d4d4d;
            }
            QListWidget, QTextEdit, QComboBox {
                background-color: #1e1e1e;
                border: 1px solid #444;
                color: #ddd;
                selection-background-color: #555;
            }
            QProgressBar {
                border: 1px solid #444;
                text-align: center;
                border-radius: 5px;
            }
            QProgressBar::chunk {
                background-color: #007acc;
            }
            QSlider::groove:horizontal {
                border: 1px solid #999;
                height: 8px;
                background: #333;
                margin: 2px 0;
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: #007acc;
                border: 1px solid #007acc;
                width: 18px;
                margin: -2px 0;
        """)

    def select_watermark(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select Watermark Audio", "", "Audio Files (*.wav *.mp3 *.ogg *.flac *.m4a)")
        if path:
            self.watermark_file = path
            self.lbl_watermark.setText(f"Watermark: {path}")

    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Select Audio Files", "", "Audio Files (*.wav *.mp3 *.ogg *.flac *.m4a)")
        if paths:
            self.input_files.extend(paths)
            self.list_files.addItems([os.path.basename(p) for p in paths])

    def select_output(self):
        path = QFileDialog.getExistingDirectory(self, "Select Output Folder")
        if path:
            self.output_dir = path
            self.lbl_output.setText(f"Output: {path}")

    def get_mode(self):
        if self.rb_intro.isChecked(): return "Intro Only"
        if self.rb_outro.isChecked(): return "Outro Only"
        return "Both"

    def start_processing(self):
        if not self.watermark_file or not self.input_files or not self.output_dir:
            self.log_console.append("Error: Please select watermark, input files, and output folder.")
            return

        self.btn_process.setEnabled(False)
        self.progress_bar.setValue(0)
        
        options = {
            'mode': self.get_mode(),
            'gain': self.sld_gain.value(),
            'fade': self.sld_fade.value(),
            'gap': self.sld_gap.value(),
            'format': self.combo_format.currentText(),
            'output_dir': self.output_dir
        }

        worker = AudioProcessorWorker(self.input_files, self.watermark_file, options)
        worker.signals.progress.connect(self.progress_bar.setValue)
        worker.signals.log.connect(self.log_console.append)
        worker.signals.finished.connect(self.on_finished)
        
        self.threadpool.start(worker)

    def on_finished(self):
        self.btn_process.setEnabled(True)
        self.log_console.append("Batch processing complete.")

if __name__ == "__main__":
    import os
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    window = AudioWatermarkerGUI()
    window.show()
    sys.exit(app.exec())
