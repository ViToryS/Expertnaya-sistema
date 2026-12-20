import uuid

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QVBoxLayout, QWidget, QInputDialog,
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
        self, question=None, constants=None, add_constant_callback=None,
        existing_ids=None, parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Вопрос анкеты")
        self.resize(700, 600)
        self.constants = list(dict.fromkeys([DEFAULT_USER_CONSTANT] + list(constants or [])))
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
            "Укажите предикат и константы. Этот факт не считается истинным заранее — "
            "его значение определяется только ответом пользователя."
        )
        fact_hint.setObjectName("Muted")
        fact_hint.setWordWrap(True)
        fact_layout.addWidget(fact_hint)

        self.predicate_edit = QLineEdit()
        self.predicate_edit.setPlaceholderText("Например, ВозрастНеМенее30")
        predicate_form = QFormLayout()
        predicate_form.addRow("Предикат", self.predicate_edit)
        fact_layout.addLayout(predicate_form)

        self.arguments_widget = QWidget()
        self.arguments_layout = QVBoxLayout(self.arguments_widget)
        self.arguments_layout.setContentsMargins(0, 0, 0, 0)
        self.arguments_layout.setSpacing(7)
        fact_layout.addWidget(QLabel("Аргументы (константы)"))
        fact_layout.addWidget(self.arguments_widget)

        argument_actions = QHBoxLayout()
        add_argument = QPushButton("＋ Добавить аргумент")
        add_argument.setObjectName("Secondary")
        add_argument.clicked.connect(lambda: self._add_argument())
        argument_actions.addWidget(add_argument)
        argument_actions.addStretch()
        fact_layout.addLayout(argument_actions)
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
        self.predicate_edit.setText(atom.get("predicate", ""))
        for term in atom.get("arguments", []):
            self._add_argument(term.get("name", ""))
        if not question and not atom.get("arguments"):
            self._add_argument(DEFAULT_USER_CONSTANT)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _add_argument(self, selected=""):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        combo.setMinimumWidth(240)
        combo.addItem("Выберите константу", "")
        for name in self.constants:
            combo.addItem(name, name)
        if selected and combo.findData(selected) < 0:
            combo.addItem(selected, selected)
            if selected not in self.constants:
                self.constants.append(selected)
        combo.setCurrentIndex(max(0, combo.findData(selected)))

        add = QPushButton("+")
        add.setObjectName("Secondary")
        add.setFixedWidth(40)
        add.setToolTip("Создать константу")
        add.clicked.connect(lambda: self._create_constant(combo))

        remove = QPushButton("−")
        remove.setObjectName("Danger")
        remove.setFixedWidth(40)
        remove.setToolTip("Удалить аргумент")
        remove.clicked.connect(lambda: self._remove_argument(row))

        row_layout.addWidget(combo, 1)
        row_layout.addWidget(add)
        row_layout.addWidget(remove)
        self.arguments_layout.addWidget(row)
        self.argument_rows.append((row, combo))

    def _create_constant(self, target):
        if self.add_constant_callback:
            name = self.add_constant_callback()
        else:
            name, ok = QInputDialog.getText(self, "Новая константа", "Имя константы:")
            if not ok:
                return
            name = name.strip()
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

    def _remove_argument(self, row):
        for index, (widget, _) in enumerate(self.argument_rows):
            if widget is row:
                self.argument_rows.pop(index)
                self.arguments_layout.removeWidget(widget)
                widget.deleteLater()
                break

    def _validate_and_accept(self):
        if not self.text_edit.text().strip():
            QMessageBox.warning(self, "Не указан вопрос", "Введите текст вопроса.")
            return
        if not self.predicate_edit.text().strip():
            QMessageBox.warning(self, "Не указан предикат", "Укажите проверяемый предикат.")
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
            "predicate": self.predicate_edit.text().strip(),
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
