import json

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.domain.terms import DEFAULT_USER_CONSTANT
from expert_system.inference.formatting import format_formula, format_formula_html

REPOSITORY = JsonKnowledgeBaseRepository()

NODE_LABELS = {
    "atom": "Атомарное выражение",
    "not": "НЕ",
    "and": "И",
    "or": "ИЛИ",
    "implies": "Если … то …",
    "iff": "Тогда и только тогда",
    "forall": "Для каждого",
    "exists": "Существует",
}

# Цвет левой полоски и акцента карточки по типу узла
NODE_ACCENT = {
    "atom": "#38bdf8",
    "not": "#fb7185",
    "and": "#4ade80",
    "or": "#fbbf24",
    "implies": "#a78bfa",
    "iff": "#f472b6",
    "forall": "#22d3ee",
    "exists": "#818cf8",
}

CHILD_ROLE_LABELS = {
    ("implies", 0): "ЕСЛИ (посылка)",
    ("implies", 1): "ТО (заключение)",
    ("iff", 0): "Левая часть",
    ("iff", 1): "Правая часть",
    ("not", 0): "Подформула",
    ("forall", 0): "Подформула",
    ("exists", 0): "Подформула",
}


def _atom_predicates(facts):
    result = []
    for item in facts or []:
        atom = item.get("atom", item)
        predicate = atom.get("predicate")
        if predicate and predicate not in result:
            result.append(predicate)
    return result


def _atom_templates(facts=None, formulas=None):
    """Collect unique atom templates from facts and every nested formula."""
    result = []
    seen = set()

    def add(atom):
        if not isinstance(atom, dict) or not atom.get("predicate"):
            return
        key = (
            atom["predicate"],
            len(atom.get("arguments", [])),
        )
        if key not in seen:
            seen.add(key)
            result.append(atom)

    for item in facts or []:
        add(item.get("atom", item) if isinstance(item, dict) else None)

    def visit(node):
        if isinstance(node, dict):
            if node.get("kind") == "atom":
                add(node)
                return
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    for item in formulas or []:
        visit(item.get("formula", item) if isinstance(item, dict) else item)
    return result


class FormulaNodeEditor(QWidget):
    """Рекурсивный визуальный редактор одного узла формулы с цветовой иерархией."""

    def __init__(
        self, formula=None, facts=None, constants=None, variables=None,
        on_remove=None, on_changed=None, depth=0, role_label=None, parent=None,
        root_editor=None, predicates=None, formulas=None,
    ):
        super().__init__(parent)
        self.facts = list(facts or [])
        self.formulas = list(formulas or [])
        self.predicates = dict(predicates or {})
        self.constants = list(dict.fromkeys([DEFAULT_USER_CONSTANT] + list(constants or [])))
        self.variables = list(dict.fromkeys(variables or ["x"]))
        self.root_editor = root_editor or self
        self.on_remove = on_remove
        self.on_changed = on_changed
        self.depth = depth
        self.role_label = role_label
        self.children = []
        self._building = False

        source = formula or {"kind": "atom", "predicate": "", "arguments": []}
        self.kind = source.get("kind", "atom")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)

        self.card = QFrame()
        self.card.setObjectName("FormulaNode")
        self.card.setProperty("nodeKind", self.kind)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(10, 8, 10, 10)
        card_layout.setSpacing(6)

        self._accent_bar = QFrame()
        self._accent_bar.setFixedWidth(4)
        self._accent_bar.setObjectName("NodeAccent")

        header_row = QHBoxLayout()
        header_row.setSpacing(8)
        header_row.addWidget(self._accent_bar)

        header_body = QVBoxLayout()
        header_body.setSpacing(4)

        if self.role_label:
            role = QLabel(self.role_label)
            role.setObjectName("NodeRole")
            header_body.addWidget(role)

        top = QHBoxLayout()
        self.kind_combo = QComboBox()
        for kind, label in NODE_LABELS.items():
            self.kind_combo.addItem(label, kind)
        index = self.kind_combo.findData(self.kind)
        self.kind_combo.setCurrentIndex(max(0, index))
        top.addWidget(self.kind_combo, 1)

        depth_badge = QLabel(f"ур. {depth}" if depth else "")
        depth_badge.setObjectName("DepthBadge")
        if depth:
            top.addWidget(depth_badge)

        self.remove_button = QPushButton("Удалить")
        self.remove_button.setObjectName("Danger")
        self.remove_button.setVisible(self.on_remove is not None)
        self.remove_button.clicked.connect(self._remove_self)
        top.addWidget(self.remove_button)
        header_body.addLayout(top)

        header_row.addLayout(header_body, 1)
        card_layout.addLayout(header_row)

        self.fields = QWidget()
        self.fields_layout = QVBoxLayout(self.fields)
        self.fields_layout.setContentsMargins(8, 4, 0, 0)
        self.fields_layout.setSpacing(6)
        card_layout.addWidget(self.fields)
        outer.addWidget(self.card)

        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        self._build_fields(source)
        self._apply_accent()

    def _notify_changed(self):
        if self.on_changed and not self._building:
            self.on_changed()

    def _apply_accent(self):
        color = NODE_ACCENT.get(self.kind, "#7650bb")
        self._accent_bar.setStyleSheet(
            f"QFrame#NodeAccent {{ background: {color}; border-radius: 2px; }}"
        )
        self.card.setStyleSheet(
            f"QFrame#FormulaNode {{"
            f"  background: #1a1625;"
            f"  border: 1px solid #342a48;"
            f"  border-left: 3px solid {color};"
            f"  border-radius: 12px;"
            f"}}"
        )
        self.card.setProperty("nodeKind", self.kind)

    def _remove_self(self):
        if self.on_remove:
            self.on_remove(self)
            self._notify_changed()

    def _kind_changed(self, *_):
        if self._building:
            return
        self.kind = self.kind_combo.currentData()
        self._build_fields(None)
        self._apply_accent()
        self._notify_changed()

    @staticmethod
    def _dispose_widget(widget):
        # takeAt() removes the widget from the layout, but it remains a visible
        # child of the fields container until deferred deletion is processed.
        # Detach it immediately so a newly built editor cannot overlap it.
        widget.hide()
        widget.setParent(None)
        widget.deleteLater()

    def _clear_fields(self):
        while self.fields_layout.count():
            item = self.fields_layout.takeAt(0)
            widget = item.widget()
            nested_layout = item.layout()
            if widget is not None:
                self._dispose_widget(widget)
            elif nested_layout is not None:
                self._clear_layout(nested_layout)
                nested_layout.deleteLater()
        self.children = []

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            nested_layout = item.layout()
            if widget is not None:
                self._dispose_widget(widget)
            elif nested_layout is not None:
                self._clear_layout(nested_layout)
                nested_layout.deleteLater()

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
            self.variable_edit.textChanged.connect(self._quantifier_variable_changed)
            form.addRow("Переменная квантора", self.variable_edit)
            self.fields_layout.addLayout(form)
            self._build_children(
                [((source or {}).get("formula") or {
                    "kind": "atom", "predicate": "", "arguments": []
                })],
                roles=[CHILD_ROLE_LABELS.get((kind, 0))],
            )
        elif kind == "not":
            child = (source or {}).get("formula") or {
                "kind": "atom", "predicate": "", "arguments": []
            }
            self._build_children([child], roles=[CHILD_ROLE_LABELS.get(("not", 0))])
        elif kind in ("and", "or"):
            formulas = (source or {}).get("formulas") or [
                {"kind": "atom", "predicate": "", "arguments": []},
                {"kind": "atom", "predicate": "", "arguments": []},
            ]
            roles = [f"Часть {i + 1}" for i in range(len(formulas))]
            self._build_children(formulas, removable=True, roles=roles)
            add = QPushButton("＋ Добавить часть выражения")
            add.setObjectName("Secondary")
            add.clicked.connect(lambda: self._add_child(role_label=f"Часть {len(self.children) + 1}"))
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
            self._build_children(
                [left, right],
                roles=[
                    CHILD_ROLE_LABELS.get((kind, 0)),
                    CHILD_ROLE_LABELS.get((kind, 1)),
                ],
            )

        self._building = False
        if self.root_editor is self:
            self.refresh_variable_choices()

    def _quantifier_variable_changed(self, *_):
        self.root_editor.refresh_variable_choices()
        self._notify_changed()

    def _collect_quantifier_variables(self):
        names = []

        def visit(node):
            if node.kind_combo.currentData() in ("forall", "exists"):
                name = node.variable_edit.text().strip()
                if name and name not in names:
                    names.append(name)
            for _, child in node.children:
                visit(child)

        visit(self.root_editor)
        ordered = []
        standard = ["x", "y", "z"]
        for name in names:
            if name in standard:
                for candidate in standard[:standard.index(name) + 1]:
                    if candidate not in ordered:
                        ordered.append(candidate)
            elif name not in ordered:
                ordered.append(name)
        return ordered or ["x"]

    def refresh_variable_choices(self):
        variables = self._collect_quantifier_variables()
        def visit(node):
            for row in getattr(node, "argument_rows", []):
                combo = row[1]
                current = combo.currentText()
                combo.blockSignals(True)
                combo.clear()
                combo.setEditable(False)
                for name in variables:
                    combo.addItem(name)
                index = combo.findText(current)
                combo.setCurrentIndex(index if index >= 0 else 0)
                combo.blockSignals(False)
            for _, child in node.children:
                visit(child)
        visit(self.root_editor)

    def _build_atom(self, source):
        form = QFormLayout()
        self.predicate_combo = QComboBox()
        self.predicate_combo.setEditable(True)
        self.predicate_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        available_predicates = list(dict.fromkeys(
            list(self.predicates) + _atom_predicates(self.facts)
        ))
        for predicate in available_predicates:
            self.predicate_combo.addItem(predicate)
        self.predicate_combo.setEditText(source.get("predicate", ""))
        self.predicate_combo.currentTextChanged.connect(lambda *_: self._notify_changed())
        form.addRow("Предикат", self.predicate_combo)
        self.fields_layout.addLayout(form)

        preset = QComboBox()
        preset.addItem("Выбрать предикат из базы…", None)
        self.predicate_template_combo = preset
        for atom in _atom_templates(self.facts, self.formulas):
            try:
                caption = format_formula(REPOSITORY.atom_from_dict(atom))
            except Exception:
                caption = atom.get("predicate", "Факт")
            preset.addItem(caption, atom)
        preset.currentIndexChanged.connect(
            lambda index: self._apply_predicate_template(preset.itemData(index))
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

    def _apply_predicate_template(self, atom):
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
        self._notify_changed()

    def _add_argument(self, term=None):
        term = term or {"kind": "variable", "name": "x"}
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        value = QComboBox()
        value.setEditable(False)
        value.setMinimumWidth(180)
        variables = self.root_editor._collect_quantifier_variables()
        for name in variables:
            value.addItem(name)
        selected = term.get("name", "x")
        index = value.findText(selected)
        value.setCurrentIndex(index if index >= 0 else 0)
        value.currentTextChanged.connect(lambda *_: self._notify_changed())
        remove = QPushButton("−")
        remove.setObjectName("Danger")
        remove.setFixedWidth(36)
        remove.clicked.connect(lambda: self._remove_argument(row))
        layout.addWidget(QLabel("Переменная"))
        layout.addWidget(value, 1)
        layout.addWidget(remove)
        self.arguments_layout.addWidget(row)
        self.argument_rows.append((row, value))
        self._notify_changed()

    def _remove_argument(self, row):
        for index, (widget, _) in enumerate(self.argument_rows):
            if widget is row:
                self.argument_rows.pop(index)
                self.arguments_layout.removeWidget(widget)
                widget.deleteLater()
                break
        self._notify_changed()

    def _build_children(self, formulas, removable=False, roles=None):
        roles = roles or [None] * len(formulas)
        for formula, role in zip(formulas, roles):
            self._add_child(formula, removable=removable, role_label=role)

    def _add_child(self, formula=None, removable=True, role_label=None):
        child_holder = QWidget()
        holder_layout = QVBoxLayout(child_holder)
        holder_layout.setContentsMargins(10, 2, 0, 2)
        child = FormulaNodeEditor(
            formula=formula,
            facts=self.facts,
            constants=self.constants,
            variables=self.variables,
            predicates=self.predicates,
            formulas=self.formulas,
            on_remove=self._remove_child if removable else None,
            on_changed=self.on_changed,
            depth=self.depth + 1,
            role_label=role_label,
            root_editor=self.root_editor,
        )
        holder_layout.addWidget(child)
        self.fields_layout.addWidget(child_holder)
        self.children.append((child_holder, child))
        self._notify_changed()

    def _remove_child(self, child):
        for index, (holder, widget) in enumerate(self.children):
            if widget is child:
                self.children.pop(index)
                self.fields_layout.removeWidget(holder)
                holder.deleteLater()
                break
        self._notify_changed()

    def to_dict(self):
        kind = self.kind_combo.currentData()
        if kind == "atom":
            predicate = self.predicate_combo.currentText().strip()
            if not predicate:
                raise ValueError("Укажите имя предиката.")
            arguments = []
            for _, value in self.argument_rows:
                name = value.currentText().strip()
                if not name:
                    raise ValueError("Заполните все аргументы атомарной формулы.")
                arguments.append({"kind": "variable", "name": name})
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
    """Конструктор формулы с живым цветным предпросмотром и цветовой иерархией узлов."""

    def __init__(
        self, formula=None, facts=None, constants=None, parent=None, predicates=None,
        formulas=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Конструктор логической формулы")
        self.resize(980, 820)
        self.facts = list(facts or [])
        self.formulas = list(formulas or [])
        self.constants = list(dict.fromkeys(constants or []))
        self.predicates = dict(predicates or {})

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel("Конструктор формулы")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)

        hint = QLabel(
            "Добавляйте логические элементы и задавайте их аргументы. "
            "Предпросмотр обновляется автоматически."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        legend = QLabel(
            '<span style="color:#8bd5f5;">● предикат</span> &nbsp; '
            '<span style="color:#fecdd3;">● НЕ</span> &nbsp; '
            '<span style="color:#bbf7d0;">● И</span> &nbsp; '
            '<span style="color:#fde68a;">● ИЛИ</span> &nbsp; '
            '<span style="color:#ddd6fe;">● ЕСЛИ … ТО</span> &nbsp; '
            '<span style="color:#fbcfe8;">● эквивалентность</span> &nbsp; '
            '<span style="color:#a5f3fc;">● для каждого</span> &nbsp; '
            '<span style="color:#c7d2fe;">● существует</span>'
        )
        legend.setTextFormat(Qt.TextFormat.RichText)
        legend.setWordWrap(True)
        layout.addWidget(legend)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.root_node = FormulaNodeEditor(
            formula=formula,
            facts=self.facts,
            constants=self.constants,
            predicates=self.predicates,
            formulas=self.formulas,
            on_changed=self._schedule_preview,
            depth=0,
        )
        scroll.setWidget(self.root_node)
        layout.addWidget(scroll, 1)

        preview_box = QFrame()
        preview_box.setObjectName("Surface")
        preview_layout = QVBoxLayout(preview_box)
        preview_layout.setContentsMargins(14, 12, 14, 12)
        preview_layout.setSpacing(6)

        preview_title = QLabel("Предпросмотр")
        preview_title.setObjectName("SectionTitle")
        preview_layout.addWidget(preview_title)

        self.preview = QLabel("Формула появится здесь.")
        self.preview.setObjectName("ResultText")
        self.preview.setTextFormat(Qt.TextFormat.RichText)
        self.preview.setWordWrap(True)
        self.preview.setMinimumHeight(48)
        preview_layout.addWidget(self.preview)

        layout.addWidget(preview_box)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(180)
        self._preview_timer.timeout.connect(self._update_preview)
        self._schedule_preview()

    def _schedule_preview(self):
        self._preview_timer.start()

    def _update_preview(self):
        try:
            data = self.root_node.to_dict()
            formula = REPOSITORY.formula_from_dict(data)
            html = format_formula_html(formula)
            self.preview.setText(
                f'<div style="font-size:14pt; line-height:1.5;">{html}</div>'
            )

        except Exception:
            self.preview.setText(
                '<span style="color:#aaa1ba;">Формула ещё неполная или содержит ошибки…</span>'
            )


    def _validate_and_accept(self):
        try:
            data = self.root_node.to_dict()
            formula = REPOSITORY.formula_from_dict(data)
            self.preview.setText(format_formula_html(formula))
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
