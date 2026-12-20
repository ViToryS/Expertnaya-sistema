import json

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.domain.terms import DEFAULT_USER_CONSTANT
from expert_system.inference.formatting import format_formula


REPOSITORY = JsonKnowledgeBaseRepository()

NODE_LABELS = {
    "atom": "Факт / предикат",
    "not": "Отрицание (¬)",
    "and": "И (∧)",
    "or": "ИЛИ (∨)",
    "implies": "Импликация (→)",
    "iff": "Эквивалентность (↔)",
    "forall": "Для всех (∀)",
    "exists": "Существует (∃)",
}
LABEL_TO_KIND = {label: kind for kind, label in NODE_LABELS.items()}


def _atom_predicates(facts):
    result = []
    for item in facts or []:
        atom = item.get("atom", item)
        predicate = atom.get("predicate")
        if predicate and predicate not in result:
            result.append(predicate)
    return result


class FormulaNodeEditor(QWidget):
    """Recursive visual editor for one node in a first-order logic formula."""

    def __init__(
        self, formula=None, facts=None, constants=None, variables=None,
        on_remove=None, parent=None,
    ):
        super().__init__(parent)
        self.facts = list(facts or [])
        self.constants = list(dict.fromkeys([DEFAULT_USER_CONSTANT] + list(constants or [])))
        self.variables = list(dict.fromkeys((variables or []) + ["x", "y", "z"]))
        self.on_remove = on_remove
        self.children = []
        self._building = False

        source = formula or {"kind": "atom", "predicate": "", "arguments": []}
        self.kind = source.get("kind", "atom")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.card = QGroupBox()
        self.card.setObjectName("FormulaNode")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(12, 10, 12, 12)
        card_layout.setSpacing(8)

        header = QHBoxLayout()
        self.kind_combo = QComboBox()
        for kind, label in NODE_LABELS.items():
            self.kind_combo.addItem(label, kind)
        index = self.kind_combo.findData(self.kind)
        self.kind_combo.setCurrentIndex(max(0, index))
        header.addWidget(self.kind_combo, 1)
        self.remove_button = QPushButton("Удалить")
        self.remove_button.setObjectName("Danger")
        self.remove_button.setVisible(self.on_remove is not None)
        self.remove_button.clicked.connect(self._remove_self)
        header.addWidget(self.remove_button)
        card_layout.addLayout(header)

        self.fields = QWidget()
        self.fields_layout = QVBoxLayout(self.fields)
        self.fields_layout.setContentsMargins(0, 0, 0, 0)
        self.fields_layout.setSpacing(8)
        card_layout.addWidget(self.fields)
        outer.addWidget(self.card)

        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        self._build_fields(source)

    def _remove_self(self):
        if self.on_remove:
            self.on_remove(self)

    def _kind_changed(self, *_):
        if self._building:
            return
        self.kind = self.kind_combo.currentData()
        self._build_fields(None)

    def _clear_fields(self):
        while self.fields_layout.count():
            item = self.fields_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.children = []

    def _build_fields(self, source):
        self._building = True
        self._clear_fields()
        kind = self.kind_combo.currentData()
        self.kind = kind

        if kind == "atom":
            self._build_atom(source or {})
        elif kind in ("forall", "exists"):
            form = QFormLayout()
            self.variable_edit = QLineEdit()
            self.variable_edit.setPlaceholderText("Например, x")
            self.variable_edit.setText(
                (source or {}).get("variable", {}).get("name", "x")
            )
            form.addRow("Переменная квантора", self.variable_edit)
            self.fields_layout.addLayout(form)
            self._build_children([((source or {}).get("formula") or {
                "kind": "atom", "predicate": "", "arguments": []
            })])
        elif kind == "not":
            child = (source or {}).get("formula") or {
                "kind": "atom", "predicate": "", "arguments": []
            }
            self._build_children([child])
        elif kind in ("and", "or"):
            formulas = (source or {}).get("formulas") or [
                {"kind": "atom", "predicate": "", "arguments": []},
                {"kind": "atom", "predicate": "", "arguments": []},
            ]
            self._build_children(formulas, removable=True)
            add = QPushButton("＋ Добавить часть выражения")
            add.setObjectName("Secondary")
            add.clicked.connect(lambda: self._add_child())
            self.fields_layout.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
        elif kind in ("implies", "iff"):
            left_key, right_key = (
                ("antecedent", "consequent") if kind == "implies" else ("left", "right")
            )
            left = (source or {}).get(left_key) or {
                "kind": "atom", "predicate": "", "arguments": []
            }
            right = (source or {}).get(right_key) or {
                "kind": "atom", "predicate": "", "arguments": []
            }
            self._build_children([left, right])

        self._building = False

    def _build_atom(self, source):
        form = QFormLayout()
        self.predicate_combo = QComboBox()
        self.predicate_combo.setEditable(True)
        self.predicate_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for predicate in _atom_predicates(self.facts):
            self.predicate_combo.addItem(predicate)
        self.predicate_combo.setEditText(source.get("predicate", ""))
        form.addRow("Предикат", self.predicate_combo)
        self.fields_layout.addLayout(form)

        preset = QComboBox()
        preset.addItem("Выбрать существующий факт как шаблон…", None)
        for item in self.facts:
            atom = item.get("atom", item)
            try:
                caption = format_formula(REPOSITORY.atom_from_dict(atom))
            except Exception:
                caption = atom.get("predicate", "Факт")
            preset.addItem(caption, atom)
        preset.currentIndexChanged.connect(
            lambda index: self._apply_fact_preset(preset.itemData(index))
        )
        self.fields_layout.addWidget(preset)

        self.arguments_group = QGroupBox("Аргументы")
        self.arguments_layout = QVBoxLayout(self.arguments_group)
        self.arguments_layout.setContentsMargins(10, 10, 10, 10)
        self.argument_rows = []
        for term in source.get("arguments", []):
            self._add_argument(term)
        self.fields_layout.addWidget(self.arguments_group)

        add_argument = QPushButton("＋ Добавить аргумент")
        add_argument.setObjectName("Secondary")
        add_argument.clicked.connect(lambda: self._add_argument())
        self.fields_layout.addWidget(add_argument, alignment=Qt.AlignmentFlag.AlignLeft)

    def _apply_fact_preset(self, atom):
        if not atom:
            return
        self.predicate_combo.setEditText(atom.get("predicate", ""))
        while self.arguments_layout.count():
            item = self.arguments_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.argument_rows = []
        for term in atom.get("arguments", []):
            self._add_argument(term)

    def _add_argument(self, term=None):
        term = term or {"kind": "variable", "name": "x"}
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        kind = QComboBox()
        kind.addItem("Переменная", "variable")
        kind.addItem("Константа", "constant")
        kind.setCurrentIndex(max(0, kind.findData(term.get("kind", "variable"))))
        value = QComboBox()
        value.setEditable(True)
        value.setMinimumWidth(180)
        value.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self._fill_term_values(value, kind.currentData(), term.get("name", ""))
        kind.currentIndexChanged.connect(
            lambda *_: self._fill_term_values(value, kind.currentData(), "")
        )
        remove = QPushButton("−")
        remove.setObjectName("Danger")
        remove.setFixedWidth(36)
        remove.clicked.connect(lambda: self._remove_argument(row))
        layout.addWidget(kind)
        layout.addWidget(value, 1)
        layout.addWidget(remove)
        self.arguments_layout.addWidget(row)
        self.argument_rows.append((row, kind, value))

    def _fill_term_values(self, combo, kind, selected):
        combo.blockSignals(True)
        combo.clear()
        values = self.constants if kind == "constant" else self.variables
        for value in values:
            combo.addItem(value)
        if selected and combo.findText(selected) < 0:
            combo.addItem(selected)
        combo.setCurrentText(selected)
        combo.blockSignals(False)

    def _remove_argument(self, row):
        for index, (widget, _, _) in enumerate(self.argument_rows):
            if widget is row:
                self.argument_rows.pop(index)
                self.arguments_layout.removeWidget(widget)
                widget.deleteLater()
                break

    def _build_children(self, formulas, removable=False):
        for formula in formulas:
            self._add_child(formula, removable=removable)

    def _add_child(self, formula=None, removable=True):
        child_holder = QWidget()
        holder_layout = QVBoxLayout(child_holder)
        holder_layout.setContentsMargins(12, 0, 0, 0)
        child = FormulaNodeEditor(
            formula=formula, facts=self.facts, constants=self.constants,
            variables=self.variables,
            on_remove=self._remove_child if removable else None,
        )
        holder_layout.addWidget(child)
        self.fields_layout.addWidget(child_holder)
        self.children.append((child_holder, child))

    def _remove_child(self, child):
        for index, (holder, widget) in enumerate(self.children):
            if widget is child:
                self.children.pop(index)
                self.fields_layout.removeWidget(holder)
                holder.deleteLater()
                break

    def to_dict(self):
        kind = self.kind_combo.currentData()
        if kind == "atom":
            predicate = self.predicate_combo.currentText().strip()
            if not predicate:
                raise ValueError("Укажите имя предиката.")
            arguments = []
            for _, term_kind, value in self.argument_rows:
                name = value.currentText().strip()
                if not name:
                    raise ValueError("Заполните все аргументы атомарной формулы.")
                arguments.append({"kind": term_kind.currentData(), "name": name})
            return {"kind": "atom", "predicate": predicate, "arguments": arguments}

        child_values = [child.to_dict() for _, child in self.children]
        if kind in ("forall", "exists"):
            variable = self.variable_edit.text().strip()
            if not variable:
                raise ValueError("Укажите переменную квантора.")
            return {
                "kind": kind, "variable": {"kind": "variable", "name": variable},
                "formula": child_values[0],
            }
        if kind == "not":
            return {"kind": "not", "formula": child_values[0]}
        if kind in ("and", "or"):
            if len(child_values) < 2:
                raise ValueError("Для И/ИЛИ необходимо не менее двух частей.")
            return {"kind": kind, "formulas": child_values}
        if kind == "implies":
            return {"kind": "implies", "antecedent": child_values[0], "consequent": child_values[1]}
        if kind == "iff":
            return {"kind": "iff", "left": child_values[0], "right": child_values[1]}
        raise ValueError(f"Неизвестный элемент формулы: {kind}")


class FormulaBuilderDialog(QDialog):
    """User-facing recursive constructor; persists the repository's existing formula JSON."""

    def __init__(self, formula=None, facts=None, constants=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Конструктор логической формулы")
        self.resize(920, 760)
        self.facts = list(facts or [])
        self.constants = list(dict.fromkeys(constants or []))

        layout = QVBoxLayout(self)
        title = QLabel("Соберите формулу из логических элементов")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        hint = QLabel(
            "Выберите тип элемента в каждой строке. Для связок добавляйте вложенные выражения, "
            "для кванторов задавайте переменную. Скобки формируются автоматически по структуре. "
            "Константы выбираются из базы, переменные используются вместе с кванторами."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        legend = QLabel(
            "Доступно: факт/предикат · НЕ (¬) · И (∧) · ИЛИ (∨) · "
            "импликация (→) · эквивалентность (↔) · для всех (∀) · существует (∃)."
        )
        legend.setWordWrap(True)
        layout.addWidget(legend)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.root_node = FormulaNodeEditor(
            formula=formula, facts=self.facts, constants=self.constants,
        )
        scroll.setWidget(self.root_node)
        layout.addWidget(scroll, 1)

        self.preview = QLabel("Предпросмотр появится после заполнения формулы.")
        self.preview.setObjectName("Muted")
        self.preview.setWordWrap(True)
        layout.addWidget(self.preview)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self):
        try:
            data = self.root_node.to_dict()
            formula = REPOSITORY.formula_from_dict(data)
            self.preview.setText(format_formula(formula))
            self._formula = data
            self.accept()
        except Exception as error:
            QMessageBox.warning(self, "Некорректная формула", str(error))

    def formula_data(self):
        data = getattr(self, "_formula", None)
        if data is None:
            data = self.root_node.to_dict()
            REPOSITORY.formula_from_dict(data)
        return data
