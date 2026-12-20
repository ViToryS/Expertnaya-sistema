import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from expert_system.presentation.main_window import MainWindow


def test_main_window_opens_with_migrated_knowledge_bases():
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    window = MainWindow(root)
    assert window.windowTitle().startswith("Forma")
    assert window.questionnaire.active_kb is not None
    assert window.editor.items.count() >= 1
    window.close()
    app.processEvents()


def test_fact_dialog_offers_existing_constants():
    from expert_system.presentation.main_window import FactDialog

    app = QApplication.instance() or QApplication([])
    dialog = FactDialog(["A", "B"])
    assert dialog.predicate_edit.placeholderText() == "Например, Возраст"
    assert len(dialog.argument_rows) == 1
    combo = dialog.argument_rows[0][1]
    assert combo.count() == 3
    assert combo.itemData(1) == "A"
    assert combo.itemData(2) == "B"
    dialog.close()
    app.processEvents()


def test_editor_has_constants_tab():
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    window = MainWindow(root)
    assert window.editor.tabs.count() == 4
    assert window.editor.tabs.tabText(3) == "Константы"
    assert window.editor.constant_list is not None
    window.close()
    app.processEvents()
