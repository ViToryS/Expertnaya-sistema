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
    assert window.editor.tabs.tabText(0).startswith("Предикаты")
    assert window.editor.tabs.tabText(3).startswith("Константы")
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



def test_predicate_catalog_is_derived_from_formulas_and_questionnaire(tmp_path):
    import json

    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    data = {
        "schema_version": 3,
        "name": "Каталог предикатов",
        "description": "Проверка автоматического каталога.",
        "constants": ["Пользователь"],
        "facts": [],
        "formulas": [{
            "formula": {
                "kind": "forall",
                "variable": {"kind": "variable", "name": "x"},
                "formula": {
                    "kind": "implies",
                    "antecedent": {
                        "kind": "atom",
                        "predicate": "Студент",
                        "arguments": [{"kind": "variable", "name": "x"}],
                    },
                    "consequent": {
                        "kind": "atom",
                        "predicate": "Совершеннолетний",
                        "arguments": [{"kind": "variable", "name": "x"}],
                    },
                },
            },
        }],
        "questionnaire": {
            "questions": [{
                "id": "q1",
                "text": "Есть ли у вас работа?",
                "fact": {
                    "predicate": "Работник",
                    "arguments": [{"kind": "constant", "name": "Пользователь"}],
                },
                "answers": [
                    {"id": "yes", "label": "Да", "value": "true"},
                    {"id": "no", "label": "Нет", "value": "false"},
                    {"id": "unknown", "label": "Не знаю", "value": "unknown"},
                ],
            }],
        },
    }
    (data_dir / "catalog.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )

    window = MainWindow(tmp_path)
    listing = window.editor.predicate_list
    rendered = [listing.item(i).text() for i in range(listing.count())]

    assert len(rendered) == 3
    assert any("Студент(x1)" in value and "1" in value for value in rendered)
    assert any("Совершеннолетний(x1)" in value for value in rendered)
    assert any("Работник(x1)" in value for value in rendered)
    assert window.editor.tabs.tabText(0) == "Предикаты · 3"
    assert window.editor.tabs.tabText(1) == "Формулы · 1"
    assert window.editor.tabs.tabText(2) == "Анкета · 1"
    assert not hasattr(window.editor, "fact_list")
    window.close()
    app.processEvents()


def test_predicate_catalog_reports_arity_conflicts(tmp_path):
    import json

    app = QApplication.instance() or QApplication([])
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    data = {
        "schema_version": 3,
        "name": "Конфликт арности",
        "facts": [],
        "formulas": [{
            "formula": {
                "kind": "atom",
                "predicate": "Связан",
                "arguments": [{"kind": "variable", "name": "x"}],
            },
        }],
        "questionnaire": {
            "questions": [{
                "id": "q1",
                "text": "Связаны ли объекты?",
                "fact": {
                    "predicate": "Связан",
                    "arguments": [
                        {"kind": "constant", "name": "A"},
                        {"kind": "constant", "name": "B"},
                    ],
                },
                "answers": [],
            }],
        },
    }
    (data_dir / "arity.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )

    window = MainWindow(tmp_path)
    assert window.editor.predicate_list.count() == 1
    assert "конфликт арности: 1, 2" in window.editor.predicate_list.item(0).text()
    assert "Связан" not in window.editor._known_predicates()
    window.close()
    app.processEvents()



def test_formula_builder_offers_predicates_from_catalogue():
    from expert_system.presentation.formula_editor import FormulaBuilderDialog

    app = QApplication.instance() or QApplication([])
    dialog = FormulaBuilderDialog(
        predicates={"Студент": 1, "Родитель": 2}
    )
    choices = [
        dialog.root_node.predicate_combo.itemText(index)
        for index in range(dialog.root_node.predicate_combo.count())
    ]
    assert "Студент" in choices
    assert "Родитель" in choices
    dialog.close()
    app.processEvents()



def test_formula_html_uses_compact_semantic_operation_labels():
    from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
    from expert_system.inference.formatting import format_formula_html

    repository = JsonKnowledgeBaseRepository()
    formula = repository.formula_from_dict({
        "kind": "forall",
        "variable": {"kind": "variable", "name": "x"},
        "formula": {
            "kind": "implies",
            "antecedent": {
                "kind": "and",
                "formulas": [
                    {
                        "kind": "atom", "predicate": "Студент",
                        "arguments": [{"kind": "variable", "name": "x"}],
                    },
                    {
                        "kind": "atom", "predicate": "Работник",
                        "arguments": [{"kind": "variable", "name": "x"}],
                    },
                ],
            },
            "consequent": {
                "kind": "not",
                "formula": {
                    "kind": "atom", "predicate": "ИмеетОграничение",
                    "arguments": [{"kind": "variable", "name": "x"}],
                },
            },
        },
    })

    rendered = format_formula_html(formula)
    assert "Для всех x" in rendered
    assert "ДЛЯ КАЖДОГО" not in rendered
    assert "margin-left:" in rendered
    assert "ЕСЛИ" in rendered
    assert "ТО" in rendered
    assert "И" in rendered
    assert "НЕ" in rendered
    assert "→" not in rendered
    assert "∀" not in rendered
    assert "background-color:" in rendered
    assert "Студент" in rendered


def test_formula_list_uses_rich_wrapped_formula_cards():
    from PyQt6.QtWidgets import QLabel
    from expert_system.presentation.main_window import FormulaListWidget

    app = QApplication.instance() or QApplication([])
    listing = FormulaListWidget()
    listing.resize(420, 300)
    listing.add_formula_html(
        '<span style="background-color:#542632;">НЕ</span> '
        '<span style="color:#8bd5f5;">Студент(x)</span>'
    )
    item = listing.item(0)
    label = listing.itemWidget(item)
    assert isinstance(label, QLabel)
    assert label.wordWrap()
    assert label.textFormat().name == "RichText"
    assert item.sizeHint().height() >= 48
    listing.close()
    app.processEvents()


def test_formula_list_allocates_full_height_for_very_long_formula():
    from PyQt6.QtWidgets import QLabel
    from expert_system.presentation.main_window import FormulaListWidget

    app = QApplication.instance() or QApplication([])
    listing = FormulaListWidget()
    listing.resize(420, 300)
    listing.add_formula_html(
        '<div>' + 'ДлинноеУсловие(переменная) ' * 24 + '</div>'
    )

    item = listing.item(0)
    label = listing.itemWidget(item)
    assert isinstance(label, QLabel)
    assert label.maximumWidth() > listing.viewport().width()
    expected_text_height = label.heightForWidth(
        max(96, listing.viewport().width() - 48)
    )
    assert expected_text_height > 48
    assert item.sizeHint().height() >= expected_text_height + 44

    listing.close()
    app.processEvents()



def test_formula_html_indents_conditions_and_highlights_conclusion():
    from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
    from expert_system.inference.formatting import format_formula_html

    formula = JsonKnowledgeBaseRepository().formula_from_dict({
        "kind": "forall",
        "variable": {"kind": "variable", "name": "person"},
        "formula": {
            "kind": "implies",
            "antecedent": {
                "kind": "and",
                "formulas": [
                    {"kind": "atom", "predicate": "ПовышеннаяТемпература",
                     "arguments": [{"kind": "variable", "name": "person"}]},
                    {"kind": "atom", "predicate": "Кашель",
                     "arguments": [{"kind": "variable", "name": "person"}]},
                    {"kind": "atom", "predicate": "БольВГорле",
                     "arguments": [{"kind": "variable", "name": "person"}]},
                ],
            },
            "consequent": {
                "kind": "atom", "predicate": "РекомендуетсяСвязатьсяСВрачом",
                "arguments": [{"kind": "variable", "name": "person"}],
            },
        },
    })
    rendered = format_formula_html(formula)
    assert "Для всех person" in rendered
    assert "Повышенная Температура" in rendered
    assert "Кашель" in rendered
    assert "Боль В Горле" in rendered
    assert "Рекомендуется Связаться С Врачом" in rendered
    assert rendered.index("ЕСЛИ") < rendered.index("Повышенная")
    assert rendered.index("Боль В Горле") < rendered.index("ТО")
    assert "background-color:#263b35" in rendered
    highlighted = format_formula_html(formula, highlight_conclusion=True)
    assert "background-color:#263b35" in highlighted



def test_forward_proof_graph_dialog_renders_a_complete_chain():
    from PyQt6.QtWidgets import QApplication
    from expert_system.domain.formulas import Atom, Implication, Quantifier, QuantifiedFormula
    from expert_system.domain.knowledge_base import Fact, KnowledgeBase
    from expert_system.domain.terms import Constant, Variable
    from expert_system.inference.forward_chaining import ForwardChainingStrategy
    from expert_system.presentation.main_window import ProofGraphDialog

    app = QApplication.instance() or QApplication([])
    person = Constant("person")
    variable = Variable("x")
    first = Atom("ПервыйФакт", (person,))
    second = Atom("ПромежуточныйФакт", (person,))
    final = Atom("ИтоговыйФакт", (person,))
    kb = KnowledgeBase(
        "graph test",
        {Fact(first)},
        formulas=[
            QuantifiedFormula(
                Quantifier.UNIVERSAL, variable,
                Implication(Atom("ПервыйФакт", (variable,)),
                            Atom("ПромежуточныйФакт", (variable,))),
            ),
            QuantifiedFormula(
                Quantifier.UNIVERSAL, variable,
                Implication(Atom("ПромежуточныйФакт", (variable,)),
                            Atom("ИтоговыйФакт", (variable,))),
            ),
        ],
    )
    result = ForwardChainingStrategy().infer(kb)
    dialog = ProofGraphDialog({first}, result)

    from PyQt6.QtWidgets import QGraphicsTextItem

    assert len(result.steps) == 2
    assert dialog.graph.graph_scene.items()
    assert dialog.graph.graph_scene.itemsBoundingRect().isValid()

    # Every card's text must have its own scene position, not overlap at the
    # scene origin as it did when absolute card geometry was mixed with child coordinates.
    text_items = [
        child
        for item in dialog.graph.graph_scene.items()
        for child in item.childItems()
        if isinstance(child, QGraphicsTextItem)
    ]
    assert len(text_items) == 5
    rendered_cards = [item.toHtml() for item in text_items]
    assert any("Для всех" in html for html in rendered_cards)
    assert any("ЕСЛИ" in html and "ТО" in html for html in rendered_cards)
    text_left_edges = {
        round(item.sceneBoundingRect().left(), 1) for item in text_items
    }
    assert len(text_left_edges) == len(text_items)
    dialog.close()



def test_formula_builder_offers_predicate_templates_from_krasnoyarsk_formulas():
    import json
    from expert_system.presentation.formula_editor import FormulaBuilderDialog

    app = QApplication.instance() or QApplication([])
    root = Path(__file__).resolve().parents[1]
    data = json.loads(
        (root / "data" / "krasnoyarsk_weekend_knowledge_base.json").read_text(
            encoding="utf-8"
        )
    )
    dialog = FormulaBuilderDialog(
        facts=data.get("facts", []),
        formulas=data.get("formulas", []),
        constants=data.get("constants", []),
    )

    selector = dialog.root_node.predicate_template_combo
    labels = [
        selector.itemText(index)
        for index in range(1, selector.count())
    ]
    assert any(label.startswith("ФизическиАктивен") for label in labels)
    assert any(label.startswith("ЛюбитПоходы") for label in labels)
    assert selector.itemText(0) == "Выбрать предикат из базы…"

    index = next(
        index for index in range(1, selector.count())
        if selector.itemText(index).startswith("ЛюбитПоходы")
    )
    selector.setCurrentIndex(index)
    assert dialog.root_node.predicate_combo.currentText() == "ЛюбитПоходы"
    assert len(dialog.root_node.argument_rows) == 1
    assert dialog.root_node.argument_rows[0][1].currentText() == "x"

    dialog.close()
    app.processEvents()


def test_backward_proof_keeps_goal_to_fact_trace():
    from expert_system.domain.formulas import (
        Atom, Implication, QuantifiedFormula, Quantifier,
    )
    from expert_system.domain.knowledge_base import Fact, KnowledgeBase
    from expert_system.domain.terms import Constant, Variable
    from expert_system.inference.backward_chaining import BackwardChainingStrategy

    user = Constant("Пользователь")
    variable = Variable("x")
    knowledge_base = KnowledgeBase(
        name="Тест обратного вывода",
        facts={Fact(Atom("A", (user,)))},
        formulas=[
            QuantifiedFormula(
                Quantifier.UNIVERSAL,
                variable,
                Implication(
                    Atom("A", (variable,)),
                    Atom("B", (variable,)),
                ),
            )
        ],
        constants={user},
    )

    proof = BackwardChainingStrategy().prove(
        knowledge_base, Atom("B", (user,))
    )

    assert proof.proved
    assert proof.trace is not None
    assert proof.trace.kind == "goal"
    assert proof.trace.proved is True
    rule = proof.trace.children[0]
    assert rule.kind == "rule"
    assert rule.proved is True
    premise = rule.children[0]
    assert premise.formula == Atom("A", (user,))
    assert premise.children[0].kind == "fact"
    assert premise.children[0].proved is True

    from expert_system.presentation.main_window import BackwardProofGraphDialog

    app = QApplication.instance() or QApplication([])
    dialog = BackwardProofGraphDialog(proof)
    assert dialog.graph.graph_scene.items()
    from PyQt6.QtWidgets import QGraphicsTextItem
    graph_text = [
        item.toHtml()
        for item in dialog.graph.graph_scene.items()
        if isinstance(item, QGraphicsTextItem)
    ]
    assert any("Для всех" in html for html in graph_text)
    assert any("ЕСЛИ" in html and "ТО" in html for html in graph_text)
    dialog.close()
    app.processEvents()


def test_formula_editor_detaches_old_fields_when_switching_to_quantifier():
    from expert_system.presentation.formula_editor import FormulaBuilderDialog

    app = QApplication.instance() or QApplication([])
    dialog = FormulaBuilderDialog()
    node = dialog.root_node

    old_predicate_combo = node.predicate_combo
    old_arguments_group = node.arguments_group
    node.kind_combo.setCurrentIndex(node.kind_combo.findData("forall"))
    app.processEvents()

    assert node.variable_edit.text() == "x"
    assert node.fields_layout.count() == 2
    assert old_predicate_combo.parent() is None
    assert old_arguments_group.parent() is None
    assert not old_predicate_combo.isVisible()
    assert not old_arguments_group.isVisible()

    old_variable_edit = node.variable_edit
    node.kind_combo.setCurrentIndex(node.kind_combo.findData("atom"))
    app.processEvents()
    assert old_variable_edit.parent() is None
    assert not old_variable_edit.isVisible()

    node.kind_combo.setCurrentIndex(node.kind_combo.findData("forall"))
    app.processEvents()
    assert node.fields_layout.count() == 2
    assert node.variable_edit.parent() is node.fields
    assert len([
        widget for widget in node.fields.findChildren(type(node.variable_edit))
        if widget is node.variable_edit
    ]) == 1

    dialog.close()
    app.processEvents()
