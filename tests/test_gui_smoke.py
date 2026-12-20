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



def test_formula_builder_round_trips_quantifiers_and_connectives():
    from expert_system.presentation.formula_editor import FormulaBuilderDialog

    app = QApplication.instance() or QApplication([])
    formula = {
        "kind": "forall",
        "variable": {"kind": "variable", "name": "x"},
        "formula": {
            "kind": "implies",
            "antecedent": {
                "kind": "and",
                "formulas": [
                    {"kind": "atom", "predicate": "T", "arguments": [{"kind": "variable", "name": "x"}]},
                    {"kind": "atom", "predicate": "K", "arguments": [{"kind": "variable", "name": "x"}]},
                ],
            },
            "consequent": {
                "kind": "atom", "predicate": "M",
                "arguments": [{"kind": "variable", "name": "x"}],
            },
        },
    }
    facts = [
        {"atom": {"predicate": "T", "arguments": [{"kind": "constant", "name": "A"}]}},
        {"atom": {"predicate": "K", "arguments": [{"kind": "constant", "name": "A"}]}},
        {"atom": {"predicate": "M", "arguments": [{"kind": "constant", "name": "A"}]}},
    ]
    dialog = FormulaBuilderDialog(formula, facts=facts, constants=["A"])
    assert dialog.formula_data() == formula
    assert dialog.root_node.kind_combo.currentData() == "forall"
    assert dialog.root_node.children[0][1].kind_combo.currentData() == "implies"
    dialog.close()
    app.processEvents()



def test_questionnaire_editor_builds_tri_state_fact_question():
    from expert_system.presentation.questionnaire_editor import QuestionnaireQuestionDialog

    app = QApplication.instance() or QApplication([])
    dialog = QuestionnaireQuestionDialog(constants=["A"])
    dialog.text_edit.setText("Вам исполнилось 30 лет?")
    dialog.predicate_edit.setText("Совершеннолетний")
    dialog._add_argument("A")

    question = dialog.question_data()
    assert question["text"] == "Вам исполнилось 30 лет?"
    assert question["fact"] == {
        "predicate": "Совершеннолетний",
        "arguments": [{"kind": "constant", "name": "A"}],
    }
    assert [answer["value"] for answer in question["answers"]] == [
        "true", "false", "unknown"
    ]
    assert [answer["label"] for answer in question["answers"]] == [
        "Да", "Нет", "Не знаю"
    ]
    dialog.close()
    app.processEvents()


def test_questionnaire_editor_preserves_question_id_when_editing():
    from expert_system.presentation.questionnaire_editor import QuestionnaireQuestionDialog

    app = QApplication.instance() or QApplication([])
    question = {
        "id": "q_existing",
        "text": "Вам исполнилось 30 лет?",
        "fact": {
            "predicate": "Совершеннолетний",
            "arguments": [{"kind": "constant", "name": "A"}],
        },
        "answers": [
            {"id": "yes", "label": "Да", "value": "true"},
            {"id": "no", "label": "Нет", "value": "false"},
            {"id": "unknown", "label": "Не знаю", "value": "unknown"},
        ],
    }
    dialog = QuestionnaireQuestionDialog(
        question, constants=["A"], existing_ids=["q_existing"]
    )
    assert dialog.question_data()["id"] == "q_existing"
    dialog.close()
    app.processEvents()
