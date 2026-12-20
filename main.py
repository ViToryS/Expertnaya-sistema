import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QComboBox
from expert_system.presentation.main_window import MainWindow


# Колесо мыши над закрытым QComboBox не должно менять значение —
# иначе при прокрутке диалога/страницы случайно сбиваются поля.
_original_combo_wheel = QComboBox.wheelEvent


def _combo_wheel_event(self, event):
    if self.view().isVisible():
        _original_combo_wheel(self, event)
    else:
        event.ignore()


QComboBox.wheelEvent = _combo_wheel_event


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Forma — экспертная система")
    window = MainWindow(Path(__file__).parent)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
