import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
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
    assert combo.count() == 4
    assert combo.itemData(1) == "Пользователь"
    assert combo.itemData(2) == "A"
    assert combo.itemData(3) == "B"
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


def test_formula_list_uses_wrapped_multiline_items():
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    window = MainWindow(root)
    listing = window.editor.formula_list
    assert listing.wordWrap()
    assert listing.horizontalScrollBarPolicy().name == "ScrollBarAlwaysOff"
    assert listing.objectName() == "FormulaList"
    window.close()
    app.processEvents()


def test_database_name_row_height_tracks_available_width():
    from PyQt6.QtCore import QRect
    from PyQt6.QtWidgets import QStyleOptionViewItem
    from expert_system.presentation.main_window import (
        DatabaseListWidget, WrappedTextItemDelegate,
    )

    app = QApplication.instance() or QApplication([])
    listing = DatabaseListWidget()
    listing.setWordWrap(True)
    listing.setTextElideMode(Qt.TextElideMode.ElideNone)
    delegate = WrappedTextItemDelegate(listing)
    listing.setItemDelegate(delegate)
    item = __import__(
        "PyQt6.QtWidgets", fromlist=["QListWidgetItem"]
    ).QListWidgetItem("Длинное название базы знаний " * 8)
    listing.addItem(item)

    option = QStyleOptionViewItem()
    option.widget = listing
    option.font = listing.font()
    option.rect = QRect(0, 0, 230, 40)
    wide_height = delegate.sizeHint(option, listing.model().index(0, 0)).height()
    option.rect = QRect(0, 0, 145, 40)
    narrow_height = delegate.sizeHint(option, listing.model().index(0, 0)).height()

    assert listing.textElideMode().name == "ElideNone"
    assert narrow_height > wide_height
    listing.close()
    app.processEvents()


def test_questionnaire_answers_share_one_row_without_forced_height():
    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    window = MainWindow(root)
    page = window.questionnaire
    page.questions = [{
        "id": "q_test",
        "text": "Тестовый вопрос?",
        "answers": [
            {"id": "yes", "label": "Да"},
            {"id": "no", "label": "Нет"},
            {"id": "unknown", "label": "Не знаю"},
        ],
    }]
    page.index = 0
    page.show_question()

    assert page.answers_layout.count() == 3
    assert page.answers_widget.minimumHeight() == 0
    for index in range(3):
        assert page.answers_layout.stretch(index) == 1
        card = page.answers_layout.itemAt(index).widget()
        assert card.label.wordWrap()
        assert card.radio.text() == ""
    assert len(page.group.buttons()) == 3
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
    quantifier_variable = dialog.root_node.variable_edit
    assert quantifier_variable.text() == "x"
    assert not hasattr(dialog.root_node, "variable_combo")
    conjunction = dialog.root_node.children[0][1].children[0][1]
    atom = conjunction.children[0][1]
    argument_combo = atom.argument_rows[0][1]
    assert not argument_combo.isEditable()
    assert [argument_combo.itemText(i) for i in range(argument_combo.count())] == ["x"]
    assert argument_combo.currentText() == "x"

    quantifier_variable.setText("y")
    assert [argument_combo.itemText(i) for i in range(argument_combo.count())] == [
        "x", "y"
    ]
    assert argument_combo.currentText() == "x"
    assert dialog.formula_data()["formula"]["antecedent"]["formulas"][0]["arguments"] == [
        {"kind": "variable", "name": "x"}
    ]
    assert dialog.root_node.children[0][1].kind_combo.currentData() == "implies"
    dialog.close()
    app.processEvents()



def test_questionnaire_editor_selects_existing_predicate_and_builds_fact():
    from expert_system.presentation.questionnaire_editor import QuestionnaireQuestionDialog

    app = QApplication.instance() or QApplication([])
    dialog = QuestionnaireQuestionDialog(
        constants=["A"],
        predicates={"Совершеннолетний": 1, "Родитель": 2},
    )
    dialog.text_edit.setText("Вам исполнилось 30 лет?")
    dialog.predicate_combo.setCurrentIndex(
        dialog.predicate_combo.findData("Совершеннолетний")
    )

    question = dialog.question_data()
    assert question["text"] == "Вам исполнилось 30 лет?"
    assert question["fact"] == {
        "predicate": "Совершеннолетний",
        "arguments": [{"kind": "constant", "name": "Пользователь"}],
    }
    assert [answer["value"] for answer in question["answers"]] == [
        "true", "false", "unknown"
    ]
    assert [answer["label"] for answer in question["answers"]] == [
        "Да", "Нет", "Не знаю"
    ]
    assert not hasattr(dialog, "predicate_edit")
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
        question, constants=["A"], predicates={"Совершеннолетний": 1}, existing_ids=["q_existing"]
    )
    assert dialog.question_data()["id"] == "q_existing"
    assert dialog.predicate_combo.currentData() == "Совершеннолетний"
    dialog.close()
    app.processEvents()



def test_repository_includes_declared_and_system_constants_in_domain():
    from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
    from expert_system.inference.formula_engine import collect_constants

    data = {
        "schema_version": 3,
        "name": "Тестовая база",
        "constants": ["Организация"],
        "facts": [],
        "formulas": [],
        "questionnaire": {"questions": []},
    }
    kb = JsonKnowledgeBaseRepository().load_data(data)
    assert {item.name for item in collect_constants(kb)} == {
        "Пользователь", "Организация"
    }


def test_new_fact_and_question_default_to_system_user_constant():
    from expert_system.presentation.main_window import FactDialog
    from expert_system.presentation.questionnaire_editor import QuestionnaireQuestionDialog

    app = QApplication.instance() or QApplication([])
    fact_dialog = FactDialog([])
    assert fact_dialog.argument_rows[0][1].currentData() == "Пользователь"

    question_dialog = QuestionnaireQuestionDialog()
    assert question_dialog.argument_rows[0][1].currentData() == "Пользователь"
    fact_dialog.close()
    question_dialog.close()
    app.processEvents()


def test_repository_save_preserves_declared_constants(tmp_path):
    from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository

    repository = JsonKnowledgeBaseRepository()
    kb = repository.load_data({
        "schema_version": 3, "name": "Тестовая база", "constants": ["Объект"],
        "facts": [], "formulas": [],
    })
    path = tmp_path / "knowledge_base.json"
    repository.save(kb, path)
    saved = __import__("json").loads(path.read_text(encoding="utf-8"))
    assert saved["constants"] == ["Объект", "Пользователь"]


def test_switching_knowledge_base_resets_consultation_page(tmp_path):
    import json

    app = QApplication.instance() or QApplication([])
    root = tmp_path
    data_dir = root / "data"
    data_dir.mkdir()

    def write_base(filename, name, question_text):
        data = {
            "schema_version": 3,
            "name": name,
            "constants": ["Пользователь"],
            "facts": [],
            "formulas": [],
            "questionnaire": {
                "questions": [{
                    "id": "q1",
                    "text": question_text,
                    "fact": {
                        "predicate": "Проверка",
                        "arguments": [{"kind": "constant", "name": "Пользователь"}],
                    },
                    "answers": [
                        {"id": "yes", "label": "Да", "value": "true"},
                        {"id": "no", "label": "Нет", "value": "false"},
                        {"id": "unknown", "label": "Не знаю", "value": "unknown"},
                    ],
                }]
            },
        }
        (data_dir / filename).write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    write_base("a.json", "Первая база", "Первый вопрос?")
    write_base("b.json", "Вторая база", "Второй вопрос?")

    window = MainWindow(root)
    page = window.questionnaire
    assert page.active_data["name"] == "Первая база"

    page.start_questionnaire()
    assert page.question_label.text() == "Первый вопрос?"
    page.answers["q1"] = "yes"
    page.result_label.setText("Старый результат")
    page.derived_list.addItem("Старое следствие")
    page.last_details = ["Старое доказательство"]

    page.base_combo.setCurrentIndex(1)

    assert page.active_data["name"] == "Вторая база"
    assert page.questions == []
    assert page.answers == {}
    assert page.index == 0
    assert page.group is None
    assert page.progress.value() == 0
    assert page.question_label.text() != "Первый вопрос?"
    assert page.question_action.text() == "Начать анкету"
    assert page.question_action.isEnabled()
    assert page.result_label.text() != "Старый результат"
    assert page.derived_list.count() == 0
    assert page.last_details == []
    window.close()
    app.processEvents()

def test_questionnaire_answers_are_persisted_and_reflected_in_facts_editor(tmp_path):
    import json

    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    base_path = data_dir / "medical.json"
    fact = {
        "predicate": "Кашель",
        "arguments": [{"kind": "constant", "name": "Пользователь"}],
    }
    data = {
        "schema_version": 3,
        "name": "Медицинская база",
        "facts": [],
        "formulas": [],
        "constants": ["Пользователь"],
        "questionnaire": {
            "questions": [{
                "id": "q_cough",
                "text": "Есть ли кашель?",
                "answers": [
                    {"id": "yes", "label": "Да", "facts": [fact]},
                    {"id": "no", "label": "Нет", "facts": []},
                    {"id": "skip", "label": "Не знаю", "facts": []},
                ],
            }]
        },
    }
    base_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    window = MainWindow(tmp_path)
    page = window.questionnaire
    page.questions = data["questionnaire"]["questions"]
    page.answers = {"q_cough": "yes"}

    page.finish_questionnaire()

    saved = json.loads(base_path.read_text(encoding="utf-8"))
    assert saved["facts"] == [{"atom": fact, "source": "questionnaire"}]
    assert window.editor.path == base_path
    assert window.editor.fact_list.count() == 1
    assert window.editor.fact_list.item(0).text() == "Кашель(Пользователь)"
    assert len(page.active_kb.facts) == 1

    window.close()
    app.processEvents()

