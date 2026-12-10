from gui import AudioWatermarkerGUI
from PySide6.QtWidgets import QApplication
import sys

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AudioWatermarkerGUI()
    window.show()
    sys.exit(app.exec())
