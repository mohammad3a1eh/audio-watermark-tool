#!/usr/bin/env python3
"""Audio Editor Pro - entry point.

    python main.py             start the application
    python main.py --selftest  check the FFmpeg pipeline (exit code 0 = OK)
"""

from __future__ import annotations

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> int:
    if "--selftest" in sys.argv:
        from core.selftest import run
        return run()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    from PySide6.QtWidgets import QApplication

    from ui.main_window import WINDOW_TITLE, AudioEditorWindow

    app = QApplication(sys.argv)
    app.setApplicationName(WINDOW_TITLE)
    app.setApplicationDisplayName(WINDOW_TITLE)
    window = AudioEditorWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
