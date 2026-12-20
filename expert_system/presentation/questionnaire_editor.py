import uuid

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.domain.terms import DEFAULT_USER_CONSTANT


REPOSITORY = JsonKnowledgeBaseRepository()

ANSWER_OPTIONS = (
    {"id": "yes", "label": "Да", "value": "true"},
    {"id": "no", "label": "Нет", "value": "false"},
    {"id": "unknown", "label": "Не знаю", "value": "unknown"},
)


def _legacy_fact(question):
    """Recover a target atom from the previous answer-to-facts questionnaire format."""
    for answer in question.get("answers", []):
        if answer.get("id") in ("yes", "true"):
            facts = answer.get("facts", [])
            if facts:
                return facts[0]
    for answer in question.get("answers", []):
        if answer.get("id") in ("no", "false"):
            for formula in answer.get("formulas", []):
                if formula.get("kind") == "not":
                    atom = formula.get("formula", {})
                    if atom.get("kind", "atom") == "atom":
                        return {
                            "predicate": atom.get("predicate", ""),
                            "arguments": atom.get("arguments", []),
                        }
    return None


class QuestionnaireQuestionDialog(QDialog):
    """Visual editor for a question linked to exactly one ground atomic fact."""

    def __init__(
        self, question=None, constants=None, predicates=None, add_constant_callback=None,
        existing_ids=None, parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Вопрос анкеты")
        self.resize(700, 600)
        self.constants = list(dict.fromkeys([DEFAULT_USER_CONSTANT] + list(constants or [])))
        self.predicates = dict(predicates or {})
        self.add_constant_callback = add_constant_callback
        self.existing_ids = set(existing_ids or [])
        self.argument_rows = []

        question = question or {}
        self._question_id = question.get("id")
        if self._question_id:
            self.existing_ids.discard(self._question_id)
        self.setObjectName("QuestionnaireQuestionDialog")
        layout = QVBoxLayout(self)
        heading = QLabel("Настройка вопроса")
        heading.setObjectName("DialogTitle")
        layout.addWidget(heading)

        help_text = QLabel(
            "Каждый вопрос должен проверять одно конкретное утверждение из базы знаний. "
            "Ответ «Да» добавит его как положительный факт, «Нет» — как явное отрицание, "
            "а «Не знаю» оставит утверждение неизвестным."
        )
        help_text.setObjectName("Muted")
        help_text.setWordWrap(True)
        layout.addWidget(help_text)

        form = QFormLayout()
        self.text_edit = QLineEdit(question.get("text", ""))
        self.text_edit.setPlaceholderText("Например: Вам исполнилось 30 лет?")
        form.addRow("Текст вопроса", self.text_edit)
        layout.addLayout(form)

        self.fact_group = QGroupBox("Какой факт проверяет вопрос?")
        fact_layout = QVBoxLayout(self.fact_group)
        fact_hint = QLabel(
            "Выберите предикат, уже используемый в фактах или логических формулах. "
            "Программа сама определит число аргументов. Ответ на вопрос установит "
            "истинность выбранного атомарного утверждения."
        )
        fact_hint.setObjectName("Muted")
        fact_hint.setWordWrap(True)
        fact_layout.addWidget(fact_hint)

        self.predicate_combo = QComboBox()
        self.predicate_combo.addItem("Выберите существующий предикат", "")
        for name, arity in self.predicates.items():
            self.predicate_combo.addItem(f"{name}  (аргументов: {arity})", name)
        predicate_form = QFormLayout()
        predicate_form.addRow("Предикат", self.predicate_combo)
        fact_layout.addLayout(predicate_form)
        self.predicate_combo.currentIndexChanged.connect(self._on_predicate_changed)

        self.arguments_widget = QWidget()
        self.arguments_layout = QVBoxLayout(self.arguments_widget)
        self.arguments_layout.setContentsMargins(0, 0, 0, 0)
        self.arguments_layout.setSpacing(7)
        fact_layout.addWidget(QLabel("Аргументы (константы)"))
        fact_layout.addWidget(self.arguments_widget)

        layout.addWidget(self.fact_group)

        self.answers_group = QGroupBox("Варианты ответа")
        answers_layout = QVBoxLayout(self.answers_group)
        for label, explanation in (
            ("Да", "Утверждение становится положительным фактом."),
            ("Нет", "В базу записывается явное отрицание этого факта."),
            ("Не знаю", "База не изменяется: значение остаётся неизвестным."),
        ):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setMinimumWidth(90)
            description = QLabel(explanation)
            description.setObjectName("Muted")
            description.setWordWrap(True)
            row.addWidget(name)
            row.addWidget(description, 1)
            answers_layout.addLayout(row)
        layout.addWidget(self.answers_group)

        atom = question.get("fact") or _legacy_fact(question) or {}
        predicate = atom.get("predicate", "")
        arguments = atom.get("arguments", [])
        if predicate and predicate not in self.predicates:
            self.predicates[predicate] = len(arguments)
            self.predicate_combo.addItem(
                f"{predicate}  (аргументов: {len(arguments)})", predicate
            )
        self.predicate_combo.setCurrentIndex(max(0, self.predicate_combo.findData(predicate)))
        if predicate:
            self._set_argument_count(self.predicates[predicate], arguments)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_predicate_changed(self, *_):
        predicate = self.predicate_combo.currentData()
        if not predicate:
            self._set_argument_count(0)
            return
        self._set_argument_count(self.predicates[predicate])

    def _set_argument_count(self, count, existing_arguments=None):
        existing_arguments = existing_arguments or []
        selected = [combo.currentData() for _, combo in self.argument_rows]
        if existing_arguments:
            selected = [item.get("name", "") for item in existing_arguments]

        while len(self.argument_rows) > count:
            row, _ = self.argument_rows.pop()
            self.arguments_layout.removeWidget(row)
            row.deleteLater()

        while len(self.argument_rows) < count:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            combo = QComboBox()
            combo.setMinimumWidth(240)
            combo.addItem("Выберите константу", "")
            for name in self.constants:
                combo.addItem(name, name)
            add = QPushButton("+")
            add.setObjectName("Secondary")
            add.setFixedWidth(40)
            add.setToolTip("Создать константу")
            add.clicked.connect(lambda checked=False, target=combo: self._create_constant(target))
            row_layout.addWidget(combo, 1)
            row_layout.addWidget(add)
            self.arguments_layout.addWidget(row)
            self.argument_rows.append((row, combo))

        for index, (_, combo) in enumerate(self.argument_rows):
            value = selected[index] if index < len(selected) else DEFAULT_USER_CONSTANT
            combo.setCurrentIndex(max(0, combo.findData(value)))

    def _create_constant(self, target):
        if not self.add_constant_callback:
            return
        name = self.add_constant_callback()
        if not name:
            return
        if name not in self.constants:
            self.constants.append(name)
        for _, combo in self.argument_rows:
            current = combo.currentData()
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("Выберите константу", "")
            for value in self.constants:
                combo.addItem(value, value)
            combo.setCurrentIndex(max(0, combo.findData(current)))
            combo.blockSignals(False)
        target.setCurrentIndex(target.findData(name))

    def _validate_and_accept(self):
        if not self.text_edit.text().strip():
            QMessageBox.warning(self, "Не указан вопрос", "Введите текст вопроса.")
            return
        if not self.predicate_combo.currentData():
            QMessageBox.warning(
                self, "Не выбран предикат",
                "Выберите предикат из базы знаний. Если нужного нет, сначала используйте "
                "его в факте или логической формуле."
            )
            return
        if any(not combo.currentData() for _, combo in self.argument_rows):
            QMessageBox.warning(
                self, "Не выбрана константа",
                "Выберите константу для каждого аргумента или удалите пустую строку.",
            )
            return
        if not self.argument_rows:
            answer = QMessageBox.question(
                self, "Вопрос без аргументов",
                "Создать вопрос для предиката без аргументов?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            REPOSITORY.atom_from_dict(self.fact_data())
        except Exception as error:
            QMessageBox.warning(self, "Некорректный факт", str(error))
            return
        self.accept()

    def fact_data(self):
        return {
            "predicate": self.predicate_combo.currentData(),
            "arguments": [
                {"kind": "constant", "name": combo.currentData()}
                for _, combo in self.argument_rows
            ],
        }

    def question_data(self):
        question_id = self._existing_id()
        return {
            "id": question_id,
            "text": self.text_edit.text().strip(),
            "fact": self.fact_data(),
            "answers": [dict(item) for item in ANSWER_OPTIONS],
        }

    def _existing_id(self):
        return getattr(self, "_question_id", None) or self._new_id()

    def _new_id(self):
        existing = self.existing_ids
        while True:
            value = "q_" + uuid.uuid4().hex[:8]
            if value not in existing:
                existing.add(value)
                self._question_id = value
                return value
