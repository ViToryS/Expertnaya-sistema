"""Общие виджеты интерфейса."""

from PyQt6.QtWidgets import QComboBox


class NoWheelComboBox(QComboBox):
    """QComboBox, который не перехватывает колесо мыши, пока список закрыт.

    Иначе при прокрутке диалога/страницы значения в комбобоксах случайно меняются.
    Когда выпадающий список открыт — колесо работает как обычно.
    """

    def wheelEvent(self, event):
        if self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()
