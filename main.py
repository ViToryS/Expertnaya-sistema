import sys
from pathlib import Path
from PyQt6.QtWidgets import QApplication
from expert_system.presentation.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Forma — экспертная система")
    window = MainWindow(Path(__file__).parent)
    window.show()
    return app.exec()

if __name__ == "__main__":
    raise SystemExit(main())
