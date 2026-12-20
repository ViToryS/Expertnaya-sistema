import json
from html import escape
from pathlib import Path

from PyQt6.QtCore import Qt, QSize, QRect, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import (QColor, QGuiApplication, QFontMetrics, QPainter, QPainterPath, QPen, QBrush, QPolygonF)
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton,
    QStackedWidget, QComboBox, QMessageBox, QFileDialog, QPlainTextEdit,
    QDialog, QDialogButtonBox, QSplitter, QListWidget, QListWidgetItem,
    QFormLayout, QInputDialog, QTabWidget, QProgressBar, QRadioButton,
    QButtonGroup, QLineEdit, QGroupBox, QLayout, QSizePolicy,
    QGraphicsDropShadowEffect, QStyledItemDelegate, QStyleOptionViewItem,
    QGraphicsView, QGraphicsScene, QGraphicsTextItem
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.inference.formatting import format_formula, format_formula_html
from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    QuantifiedFormula,
)
from expert_system.domain.knowledge_base import Fact
from expert_system.domain.terms import Constant, DEFAULT_USER_CONSTANT
from expert_system.presentation.formula_editor import FormulaBuilderDialog
from expert_system.presentation.questionnaire_editor import QuestionnaireQuestionDialog


METHODS = {"forward": "Прямой вывод", "backward": "Обратный вывод"}
REPOSITORY = JsonKnowledgeBaseRepository()


def atom_text(atom):
    return format_formula(REPOSITORY.atom_from_dict(atom))


def write_data(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_surface_shadow(widget, blur=34, opacity=72, y_offset=10):
    # Keep surfaces crisp; stacked Qt drop shadows caused visual noise and clipping.
    widget.setGraphicsEffect(None)


class WrappedTextItemDelegate(QStyledItemDelegate):
    """Calculate list-row height from its real available width."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.features |= QStyleOptionViewItem.ViewItemFeature.WrapText
        option.textElideMode = Qt.TextElideMode.ElideNone

    def sizeHint(self, option, index):
        self.initStyleOption(option, index)
        row_width = option.rect.width()
        if row_width <= 0 and option.widget is not None:
            row_width = option.widget.viewport().width()
        text_width = max(72, row_width - 42)
        bounds = QFontMetrics(option.font).boundingRect(
            QRect(0, 0, text_width, 2000),
            int(Qt.TextFlag.TextWordWrap),
            option.text,
        )
        return QSize(row_width, max(58, bounds.height() + 34))


class DatabaseListWidget(QListWidget):
    """Recalculate wrapped row geometry whenever the list changes width."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.doItemsLayout()


class FormulaListWidget(QListWidget):
    """Render formulas as compact, colored rich-text cards with responsive wrapping."""

    def add_formula_html(self, html):
        item = QListWidgetItem()
        label = QLabel()
        label.setObjectName("FormulaDisplay")
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setWordWrap(True)
        label.setMargin(0)
        label.setText(html)
        self.addItem(item)
        self.setItemWidget(item, label)
        self.refresh_item_sizes()

    def refresh_item_sizes(self):
        # Let QListWidget own the card width. A fixed-width child label can
        # become narrower than the actual item viewport and clip wrapped text.
        width = max(120, self.viewport().width() - 24)
        for index in range(self.count()):
            item = self.item(index)
            label = self.itemWidget(item)
            if label is None:
                continue
            label.setMinimumWidth(0)
            label.setMaximumWidth(16777215)
            label.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
            )
            text_width = max(96, width - 24)
            text_height = label.heightForWidth(text_width)
            if text_height <= 0:
                text_height = label.sizeHint().height()
            # Keep an extra line-height of breathing room for rich-text font metrics.
            item.setSizeHint(QSize(width, max(68, text_height + 44)))
        self.doItemsLayout()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh_item_sizes()


class ClickableAnswerLabel(QLabel):
    clicked = pyqtSignal()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class AnswerOptionCard(QFrame):
    """Equal-width answer card with a wrapping label and a real radio control."""

    def __init__(self, answer, group, parent=None):
        super().__init__(parent)
        self.setObjectName("AnswerOptionCard")
        self.setProperty("selected", False)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.setMinimumHeight(64)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(13, 10, 13, 10)
        layout.setSpacing(9)

        self.radio = QRadioButton()
        self.radio.setObjectName("AnswerIndicator")
        self.radio.setFixedSize(20, 20)
        self.radio.setCursor(Qt.CursorShape.PointingHandCursor)
        group.addButton(self.radio)

        self.label = ClickableAnswerLabel(answer.get("label", "Ответ"))
        self.label.setObjectName("AnswerOptionText")
        self.label.setWordWrap(True)
        self.label.setMinimumWidth(0)
        self.label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label.clicked.connect(self.radio.click)
        self.radio.toggled.connect(self._set_selected)

        layout.addWidget(self.radio, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.label, 1)

    def _set_selected(self, selected):
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.radio.click()
        super().mousePressEvent(event)


class JsonEditorDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.setWindowTitle("Исходная структура базы")
        self.resize(980, 760)
        layout = QVBoxLayout(self)
        heading = QLabel("JSON базы знаний")
        heading.setObjectName("DialogTitle")
        layout.addWidget(heading)
        self.editor = QPlainTextEdit(self.path.read_text(encoding="utf-8"))
        self.editor.setObjectName("CodeEditor")
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        try:
            data = json.loads(self.editor.toPlainText())
            kb = REPOSITORY.load_data(data)
            data.setdefault("constants", [])
            if DEFAULT_USER_CONSTANT not in data["constants"]:
                data["constants"].insert(0, DEFAULT_USER_CONSTANT)
            data["formulas"] = [{"formula": REPOSITORY.formula_to_dict(item)} for item in kb.formulas]
            data.pop("rules", None)
            data.pop("axioms", None)
            data["schema_version"] = 3
            write_data(self.path, data)
            self.accept()
        except Exception as error:
            QMessageBox.warning(self, "Не удалось сохранить", str(error))


class FactDialog(QDialog):
    """Visual editor for ground atomic facts; constants are selected from the knowledge base."""

    def __init__(self, constants=None, atom=None, add_constant_callback=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Факт")
        self.resize(620, 420)
        self.constants = list(dict.fromkeys([DEFAULT_USER_CONSTANT] + list(constants or [])))
        self.add_constant_callback = add_constant_callback
        self.argument_rows = []

        layout = QVBoxLayout(self)
        heading = QLabel("Атомарный факт")
        heading.setObjectName("DialogTitle")
        layout.addWidget(heading)
        help_text = QLabel(
            "Факт задаётся предикатом и конкретными константами. "
            "Например: Возраст(Анна)."
        )
        help_text.setObjectName("Muted")
        help_text.setWordWrap(True)
        layout.addWidget(help_text)

        form = QFormLayout()
        self.predicate_edit = QLineEdit()
        self.predicate_edit.setPlaceholderText("Например, Возраст")
        form.addRow("Имя предиката", self.predicate_edit)
        layout.addLayout(form)

        self.arguments_widget = QWidget()
        self.arguments_layout = QVBoxLayout(self.arguments_widget)
        self.arguments_layout.setContentsMargins(0, 0, 0, 0)
        self.arguments_layout.setSpacing(8)
        layout.addWidget(QLabel("Аргументы (константы)"))
        layout.addWidget(self.arguments_widget)

        add_argument_button = QPushButton("＋ Добавить аргумент")
        add_argument_button.setObjectName("Secondary")
        add_argument_button.clicked.connect(self.add_argument_row)
        layout.addWidget(add_argument_button, alignment=Qt.AlignmentFlag.AlignLeft)

        if atom:
            self.predicate_edit.setText(atom.get("predicate", ""))
            for argument in atom.get("arguments", []):
                name = argument.get("name", "") if argument.get("kind") == "constant" else ""
                if name and name not in self.constants:
                    self.constants.append(name)
                self.add_argument_row(name)
        else:
            self.add_argument_row(DEFAULT_USER_CONSTANT)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_argument_row(self, selected=""):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        combo = QComboBox()
        combo.setMinimumWidth(260)
        combo.addItem("Выберите константу", "")
        for name in self.constants:
            combo.addItem(name, name)
        index = combo.findData(selected)
        if index >= 0:
            combo.setCurrentIndex(index)

        add_button = QPushButton("+")
        add_button.setObjectName("Secondary")
        add_button.setToolTip("Добавить новую константу")
        add_button.setFixedWidth(42)
        add_button.clicked.connect(lambda: self._add_constant(combo))

        remove_button = QPushButton("−")
        remove_button.setObjectName("Danger")
        remove_button.setFixedWidth(42)
        remove_button.setToolTip("Удалить аргумент")
        remove_button.clicked.connect(lambda: self._remove_argument_row(row))

        row_layout.addWidget(combo, 1)
        row_layout.addWidget(add_button)
        row_layout.addWidget(remove_button)
        self.arguments_layout.addWidget(row)
        self.argument_rows.append((row, combo))

    def _add_constant(self, target_combo):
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
        target_combo.setCurrentIndex(target_combo.findData(name))

    def _remove_argument_row(self, row):
        for index, (widget, _) in enumerate(self.argument_rows):
            if widget is row:
                self.argument_rows.pop(index)
                self.arguments_layout.removeWidget(widget)
                widget.deleteLater()
                break

    def _validate_and_accept(self):
        if not self.predicate_edit.text().strip():
            QMessageBox.warning(self, "Не указан предикат", "Введите имя предиката.")
            return
        if any(not combo.currentData() for _, combo in self.argument_rows):
            QMessageBox.warning(
                self, "Не выбрана константа",
                "Выберите константу для каждого аргумента или удалите лишнюю строку."
            )
            return
        self.accept()

    def atom_data(self):
        atom = {
            "predicate": self.predicate_edit.text().strip(),
            "arguments": [
                {"kind": "constant", "name": combo.currentData()}
                for _, combo in self.argument_rows if combo.currentData()
            ],
        }
        REPOSITORY.atom_from_dict(atom)
        return atom


class FormulaDialog(QDialog):
    def __init__(self, formula=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Логическая формула")
        self.resize(760, 580)
        layout = QVBoxLayout(self)
        title = QLabel("Редактор формулы")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        hint = QLabel(
            "Формула задаётся в формате JSON. Для визуального редактирования используйте конструктор формул."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.editor = QPlainTextEdit()
        self.editor.setObjectName("CodeEditor")
        self.editor.setPlainText(json.dumps(
            formula or {
                "kind": "forall",
                "variable": {"kind": "variable", "name": "x"},
                "formula": {
                    "kind": "implies",
                    "antecedent": {
                        "kind": "and",
                        "formulas": [
                            {"kind": "atom", "predicate": "T", "arguments": [{"kind": "variable", "name": "x"}]},
                            {"kind": "atom", "predicate": "K", "arguments": [{"kind": "variable", "name": "x"}]}
                        ]
                    },
                    "consequent": {"kind": "atom", "predicate": "M", "arguments": [{"kind": "variable", "name": "x"}]}
                }
            }, ensure_ascii=False, indent=2
        ))
        layout.addWidget(self.editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def formula_data(self):
        data = json.loads(self.editor.toPlainText())
        REPOSITORY.formula_from_dict(data)
        return data


class QuestionDialog(QDialog):
    def __init__(self, question=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Вопрос анкеты")
        self.resize(720, 500)
        layout = QVBoxLayout(self)
        self.editor = QPlainTextEdit(json.dumps(question or {
            "id": "q_new", "text": "Новый вопрос",
            "answers": [
                {"id": "yes", "label": "Да", "facts": []},
                {"id": "no", "label": "Нет", "facts": []},
                {"id": "skip", "label": "Затрудняюсь ответить", "facts": []}
            ]
        }, ensure_ascii=False, indent=2))
        self.editor.setObjectName("CodeEditor")
        layout.addWidget(self.editor, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def question_data(self):
        value = json.loads(self.editor.toPlainText())
        if not value.get("id") or not value.get("text") or not value.get("answers"):
            raise ValueError("У вопроса должны быть id, текст и хотя бы один вариант ответа.")
        for answer in value["answers"]:
            for fact in answer.get("facts", []):
                REPOSITORY.atom_from_dict(fact)
            for formula in answer.get("formulas", []):
                REPOSITORY.formula_from_dict(formula)
        return value



class ProofGraphView(QGraphicsView):
    """Scrollable, zoomable directed graph of a forward proof."""
    NODE_WIDTH = 292
    COLUMN_GAP = 92
    ROW_GAP = 34

    def __init__(self, initial_facts, result, parent=None):
        super().__init__(parent)
        self.setObjectName("ProofGraphView")
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QColor("#100e16"))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.graph_scene = QGraphicsScene(self)
        self.setScene(self.graph_scene)
        self._build_graph(tuple(initial_facts), result)

    def _build_graph(self, initial_facts, result):
        nodes = {}
        edges = []
        sequence = 0

        def add_node(key, kind, title, detail, rank, formula=None):
            nonlocal sequence
            if key in nodes:
                return
            nodes[key] = {"kind": kind, "title": title, "detail": detail,
                          "formula": formula, "rank": rank, "sequence": sequence}
            sequence += 1

        initial_set = set(initial_facts)
        consumed_facts = {
            evidence.atom
            for step in result.steps
            for evidence in step.premises
            if not evidence.negative
        }

        for step_index, step in enumerate(result.steps, 1):
            premise_keys = []
            premise_ranks = []
            for evidence in step.premises:
                if evidence.negative:
                    key = ("negative", evidence.atom, evidence.source_formula_index)
                    detail = "НЕ " + format_formula(evidence.atom)
                    if evidence.source_formula_index is not None:
                        detail += "\nОтрицательное свидетельство из формулы № " + str(evidence.source_formula_index)
                    add_node(
                        key, "negative", "ОТРИЦАТЕЛЬНОЕ СВИДЕТЕЛЬСТВО",
                        "", 0, Negation(evidence.atom)
                    )
                else:
                    key = ("fact", evidence.atom)
                    source_title = (
                        "ИСХОДНЫЙ ФАКТ" if evidence.atom in initial_set
                        else "ПРОМЕЖУТОЧНОЕ СЛЕДСТВИЕ"
                    )
                    add_node(key, "source", source_title, "", 0, evidence.atom)
                premise_keys.append(key)
                premise_ranks.append(nodes[key]["rank"])

            base_rank = max(premise_ranks, default=0)
            rule_key = ("rule", step_index)
            substitution_text = ""
            if step.substitutions:
                substitution_text = "Подстановка: " + ", ".join(
                    name + " = " + value for name, value in step.substitutions
                )
            add_node(
                rule_key, "rule",
                "ПРИМЕНЕНИЕ ФОРМУЛЫ № " + str(step.formula_index),
                substitution_text, base_rank + 1,
                step.grounded_formula or step.formula
            )
            for key in premise_keys:
                edges.append((key, rule_key, nodes[key]["kind"] == "negative"))

            conclusion_key = ("fact", step.conclusion)
            conclusion_title = (
                "ИТОГОВОЕ ЗАКЛЮЧЕНИЕ · ШАГ " + str(step_index)
                if step.conclusion not in consumed_facts
                else "ПОЛУЧЕНО · ШАГ " + str(step_index)
            )
            add_node(
                conclusion_key, "derived", conclusion_title,
                "", base_rank + 2, step.conclusion
            )
            edges.append((rule_key, conclusion_key, False))

        by_rank = {}
        for key, node in nodes.items():
            by_rank.setdefault(node["rank"], []).append((key, node))
        positions = {}
        dimensions = {}
        for rank, items in by_rank.items():
            items.sort(key=lambda pair: pair[1]["sequence"])
            y = 34
            for key, node in items:
                detail = escape(node["detail"]).replace("\n", "<br>")
                formula_html = (
                    '<div style="margin-top:8px; color:#f0ecf7;">'
                    + format_formula_html(node["formula"]) + '</div>'
                    if node["formula"] is not None else ""
                )
                html = (
                    '<div style="font-family:Segoe UI; line-height:1.35;">'
                    '<div style="font-size:10px; font-weight:700; letter-spacing:1px; color:#b9a8e0;">'
                    + escape(node["title"]) + '</div>'
                    + formula_html
                    + ('<div style="margin-top:8px; font-size:12px; color:#c9c1d5;">'
                       + detail + '</div>' if detail else "")
                    + '</div>'
                )
                text_item = QGraphicsTextItem()
                text_item.setHtml(html)
                text_item.setTextWidth(self.NODE_WIDTH - 28)
                height = max(104, text_item.boundingRect().height() + 25)
                x = rank * (self.NODE_WIDTH + self.COLUMN_GAP)
                positions[key] = (x, y)
                dimensions[key] = (self.NODE_WIDTH, height)
                node["html"] = html
                y += height + self.ROW_GAP

        for source_key, target_key, negative_edge in edges:
            sx, sy = positions[source_key]
            sw, sh = dimensions[source_key]
            tx, ty = positions[target_key]
            th = dimensions[target_key][1]
            start = QPointF(sx + sw, sy + sh / 2)
            end = QPointF(tx, ty + th / 2)
            path = QPainterPath(start)
            bend = max(42, (end.x() - start.x()) * 0.46)
            path.cubicTo(QPointF(start.x() + bend, start.y()),
                         QPointF(end.x() - bend, end.y()), end)
            color = QColor("#bd8cf5" if negative_edge else "#74618f")
            pen = QPen(color, 2.0 if negative_edge else 1.7)
            if negative_edge:
                pen.setStyle(Qt.PenStyle.DashLine)
            self.graph_scene.addPath(path, pen)
            arrow = QPolygonF([end, QPointF(end.x() - 11, end.y() - 6),
                               QPointF(end.x() - 11, end.y() + 6)])
            self.graph_scene.addPolygon(arrow, QPen(color), QBrush(color))

        palette = {
            "source": ("#211d2d", "#51436d"),
            "negative": ("#30202b", "#9b5877"),
            "rule": ("#29213b", "#8062b3"),
            "derived": ("#1d302b", "#4d9878"),
        }
        for key, node in nodes.items():
            x, y = positions[key]
            width, height = dimensions[key]
            background, border = palette[node["kind"]]
            # Keep card geometry local to the item. Child text coordinates are
            # relative to the card, while the card itself is positioned in the scene.
            card_path = QPainterPath()
            card_path.addRoundedRect(QRectF(0, 0, width, height), 13, 13)
            card = self.graph_scene.addPath(
                card_path, QPen(QColor(border), 1.5), QBrush(QColor(background)))
            card.setPos(x, y)
            card.setZValue(1)
            text_item = QGraphicsTextItem(card)
            text_item.setHtml(node["html"])
            text_item.setTextWidth(width - 28)
            text_item.setPos(14, 11)
            text_item.setZValue(2)

        if not nodes:
            self.graph_scene.addText("В базе пока нет исходных фактов и шагов вывода.")
        self.graph_scene.setSceneRect(
            self.graph_scene.itemsBoundingRect().adjusted(-48, -48, 48, 48))

    def fit_graph(self):
        self.fitInView(self.graph_scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_in(self):
        self.scale(1.18, 1.18)

    def zoom_out(self):
        self.scale(1 / 1.18, 1 / 1.18)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_graph()


class ProofGraphDialog(QDialog):
    def __init__(self, initial_facts, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Граф логического доказательства")
        self.resize(1180, 780)
        self.setMinimumSize(820, 560)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(14)

        heading_row = QHBoxLayout()
        heading = QVBoxLayout()
        title = QLabel("Как получено заключение")
        title.setObjectName("DialogTitle")
        subtitle = QLabel(
            str(len(initial_facts)) + " исходных фактов  ·  "
            + str(len(result.steps)) + " шагов вывода  ·  "
            + str(len(result.derived_facts - set(initial_facts))) + " новых следствий"
        )
        subtitle.setObjectName("Muted")
        heading.addWidget(title)
        heading.addWidget(subtitle)
        heading_row.addLayout(heading, 1)

        zoom_out = QPushButton("−")
        zoom_out.setObjectName("Secondary")
        zoom_out.setFixedWidth(38)
        zoom_in = QPushButton("+")
        zoom_in.setObjectName("Secondary")
        zoom_in.setFixedWidth(38)
        fit = QPushButton("Вписать граф")
        fit.setObjectName("Secondary")
        heading_row.addWidget(zoom_out)
        heading_row.addWidget(zoom_in)
        heading_row.addWidget(fit)
        root.addLayout(heading_row)

        legend = QHBoxLayout()
        legend.setSpacing(18)
        for color, label in (
            ("#51436d", "Исходный факт"),
            ("#8062b3", "Применённая формула"),
            ("#4d9878", "Полученное следствие"),
            ("#9b5877", "Отрицательное свидетельство"),
        ):
            entry = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet("color:" + color + "; font-size:15px;")
            text_label = QLabel(label)
            text_label.setObjectName("Muted")
            entry.addWidget(dot)
            entry.addWidget(text_label)
            legend.addLayout(entry)
        legend.addStretch()
        root.addLayout(legend)

        self.graph = ProofGraphView(initial_facts, result, self)
        root.addWidget(self.graph, 1)
        zoom_in.clicked.connect(self.graph.zoom_in)
        zoom_out.clicked.connect(self.graph.zoom_out)
        fit.clicked.connect(self.graph.fit_graph)

        footer = QHBoxLayout()
        hint = QLabel("Перетаскивайте поле мышью, чтобы перемещаться по графу.")
        hint.setObjectName("Muted")
        footer.addWidget(hint, 1)
        close = QPushButton("Закрыть")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)




class BackwardProofGraphView(QGraphicsView):
    """Goal-to-evidence graph for a backward proof, using the forward graph's visual language."""
    NODE_WIDTH = 310
    COLUMN_GAP = 96
    ROW_GAP = 28

    def __init__(self, trace, parent=None):
        super().__init__(parent)
        self.setObjectName("ProofGraphView")
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.setBackgroundBrush(QColor("#100e16"))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.graph_scene = QGraphicsScene(self)
        self.setScene(self.graph_scene)
        self._build_graph(trace)

    def _build_graph(self, trace):
        if trace is None:
            self.graph_scene.addText("Для этого запуска не удалось построить дерево доказательства.")
            return

        nodes = []
        edges = []

        def collect(node, depth=0, parent=None):
            key = len(nodes)
            nodes.append({"key": key, "node": node, "depth": depth})
            if parent is not None:
                edges.append((parent, key))
            for child in node.children:
                collect(child, depth + 1, key)

        collect(trace)
        by_depth = {}
        for item in nodes:
            by_depth.setdefault(item["depth"], []).append(item)

        positions = {}
        dimensions = {}
        html_by_key = {}
        for depth, items in by_depth.items():
            y = 34
            for item in items:
                node = item["node"]
                formula_text = format_formula(node.formula) if node.formula is not None else ""
                detail = escape(node.detail).replace("\n", "<br>")
                formula_html = (
                    '<div style="margin-top:7px; color:#f0ecf7;">'
                    + format_formula_html(node.formula) + '</div>'
                    if node.formula is not None else ""
                )
                status = (
                    '<span style="color:#86efac;">ПОДТВЕРЖДЕНО</span>'
                    if node.proved is True else
                    '<span style="color:#fda4af;">НЕ ПОДТВЕРЖДЕНО</span>'
                    if node.proved is False else
                    '<span style="color:#c4b5fd;">ПРОВЕРЯЕТСЯ</span>'
                )
                html = (
                    '<div style="font-family:Segoe UI; line-height:1.35;">'
                    '<div style="font-size:10px; font-weight:700; letter-spacing:1px; color:#b9a8e0;">'
                    + escape(node.title) + '</div>'
                    + formula_html
                    + ('<div style="margin-top:7px; font-size:11px; font-weight:700;">' + status + '</div>')
                    + ('<div style="margin-top:6px; font-size:12px; color:#c9c1d5;">' + detail + '</div>' if detail else "")
                    + '</div>'
                )
                text_item = QGraphicsTextItem()
                text_item.setHtml(html)
                text_item.setTextWidth(self.NODE_WIDTH - 28)
                height = max(112, text_item.boundingRect().height() + 26)
                x = depth * (self.NODE_WIDTH + self.COLUMN_GAP)
                positions[item["key"]] = (x, y)
                dimensions[item["key"]] = (self.NODE_WIDTH, height)
                html_by_key[item["key"]] = html
                y += height + self.ROW_GAP

        for source_key, target_key in edges:
            sx, sy = positions[source_key]
            sw, sh = dimensions[source_key]
            tx, ty = positions[target_key]
            th = dimensions[target_key][1]
            start = QPointF(sx + sw, sy + sh / 2)
            end = QPointF(tx, ty + th / 2)
            path = QPainterPath(start)
            bend = max(42, (end.x() - start.x()) * 0.46)
            path.cubicTo(QPointF(start.x() + bend, start.y()),
                         QPointF(end.x() - bend, end.y()), end)
            child = nodes[target_key]["node"]
            color = QColor("#9b5877" if child.proved is False else "#74618f")
            pen = QPen(color, 1.8)
            if child.proved is False:
                pen.setStyle(Qt.PenStyle.DashLine)
            self.graph_scene.addPath(path, pen)
            arrow = QPolygonF([end, QPointF(end.x() - 11, end.y() - 6),
                               QPointF(end.x() - 11, end.y() + 6)])
            self.graph_scene.addPolygon(arrow, QPen(color), QBrush(color))

        palette = {
            "goal": ("#20283b", "#6685bd"),
            "check": ("#292436", "#76628f"),
            "rule": ("#29213b", "#8062b3"),
            "fact": ("#1d302b", "#4d9878"),
            "negative_fact": ("#302d20", "#a88b4f"),
        }
        for item in nodes:
            key = item["key"]
            node = item["node"]
            x, y = positions[key]
            width, height = dimensions[key]
            background, border = palette.get(node.kind, ("#292436", "#76628f"))
            if node.proved is False:
                background, border = "#33212b", "#a65e70"
            card_path = QPainterPath()
            card_path.addRoundedRect(QRectF(0, 0, width, height), 13, 13)
            card = self.graph_scene.addPath(
                card_path, QPen(QColor(border), 1.5), QBrush(QColor(background)))
            card.setPos(x, y)
            card.setZValue(1)
            text_item = QGraphicsTextItem(card)
            text_item.setHtml(html_by_key[key])
            text_item.setTextWidth(width - 28)
            text_item.setPos(14, 11)
            text_item.setZValue(2)

        self.graph_scene.setSceneRect(
            self.graph_scene.itemsBoundingRect().adjusted(-48, -48, 48, 48))

    def fit_graph(self):
        self.fitInView(self.graph_scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom_in(self):
        self.scale(1.18, 1.18)

    def zoom_out(self):
        self.scale(1 / 1.18, 1 / 1.18)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit_graph()


class BackwardProofGraphDialog(QDialog):
    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Граф обратного доказательства")
        self.resize(1180, 780)
        self.setMinimumSize(820, 560)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 18)
        root.setSpacing(14)

        heading_row = QHBoxLayout()
        heading = QVBoxLayout()
        title = QLabel("Как проверялась цель")
        title.setObjectName("DialogTitle")
        subtitle = QLabel(
            ("Цель доказана" if result.proved else "Цель не доказана")
            + "  ·  " + format_formula(result.goal)
            + "  ·  " + str(len(result.rule_ids)) + " использованных формул"
        )
        subtitle.setObjectName("Muted")
        heading.addWidget(title)
        heading.addWidget(subtitle)
        heading_row.addLayout(heading, 1)

        zoom_out = QPushButton("−")
        zoom_out.setObjectName("Secondary")
        zoom_out.setFixedWidth(38)
        zoom_in = QPushButton("+")
        zoom_in.setObjectName("Secondary")
        zoom_in.setFixedWidth(38)
        fit = QPushButton("Вписать граф")
        fit.setObjectName("Secondary")
        heading_row.addWidget(zoom_out)
        heading_row.addWidget(zoom_in)
        heading_row.addWidget(fit)
        root.addLayout(heading_row)

        legend = QHBoxLayout()
        legend.setSpacing(18)
        for color, label in (
            ("#6685bd", "Целевая формула"),
            ("#8062b3", "Применяемая формула"),
            ("#4d9878", "Подтверждённый факт"),
            ("#a88b4f", "Явное отрицательное свидетельство"),
            ("#a65e70", "Неподтверждённая ветвь"),
        ):
            entry = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet("color:" + color + "; font-size:15px;")
            text_label = QLabel(label)
            text_label.setObjectName("Muted")
            entry.addWidget(dot)
            entry.addWidget(text_label)
            legend.addLayout(entry)
        legend.addStretch()
        root.addLayout(legend)

        self.graph = BackwardProofGraphView(result.trace, self)
        root.addWidget(self.graph, 1)
        zoom_in.clicked.connect(self.graph.zoom_in)
        zoom_out.clicked.connect(self.graph.zoom_out)
        fit.clicked.connect(self.graph.fit_graph)

        footer = QHBoxLayout()
        hint = QLabel("Граф читается слева направо: от цели к формулам и подтверждающим свидетельствам.")
        hint.setObjectName("Muted")
        footer.addWidget(hint, 1)
        close = QPushButton("Закрыть")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)

class DerivationDialog(QDialog):
    def __init__(self, title, lines, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Обоснование логического вывода")
        self.resize(820, 620)
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setObjectName("DialogTitle")
        layout.addWidget(heading)
        body = QPlainTextEdit()
        body.setReadOnly(True)
        body.setPlainText("\n".join(lines))
        layout.addWidget(body, 1)
        close = QPushButton("Закрыть")
        close.setObjectName("Primary")
        close.clicked.connect(self.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)


class QuestionnairePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.questions = []
        self.answers = {}
        self.index = 0
        self.active_kb = None
        self.active_data = None
        self.group = None
        self.last_details = []
        self.last_proof_result = None
        self.last_initial_facts = ()

        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)

        # The consultation screen is a single fixed-height composition:
        # no scroll area, compact spacing, and cards that share available space.
        outer = page_layout
        outer.setContentsMargins(28, 20, 28, 20)
        outer.setSpacing(14)
        outer.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Использование")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Ответьте на вопросы, чтобы получить результат")
        subtitle.setObjectName("Muted")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.base_combo = QComboBox()
        self.base_combo.setObjectName("BaseSelector")
        self.base_combo.setMinimumWidth(250)
        self.base_combo.setToolTip("Выбрать базу знаний")
        self.base_combo.currentIndexChanged.connect(self.load_selected_base)
        header.addWidget(self.base_combo)
        outer.addLayout(header)

        self.question_card = QFrame()
        self.question_card.setObjectName("Surface")
        self.question_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        apply_surface_shadow(self.question_card, blur=42, opacity=76, y_offset=12)
        qlayout = QVBoxLayout(self.question_card)
        qlayout.setContentsMargins(22, 16, 22, 18)
        qlayout.setSpacing(12)
        top = QHBoxLayout()
        self.question_step = QLabel("БАЗА ЗНАНИЙ")
        self.question_step.setObjectName("Eyebrow")
        top.addWidget(self.question_step)
        top.addStretch()
        self.progress_label = QLabel("База знаний")
        self.progress_label.setObjectName("Muted")
        top.addWidget(self.progress_label)
        qlayout.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        qlayout.addWidget(self.progress)
        self.question_label = QLabel("Выберите базу знаний, чтобы начать работу.")
        self.question_label.setObjectName("QuestionTitle")
        self.question_label.setWordWrap(True)
        qlayout.addWidget(self.question_label)
        self.answers_widget = QWidget()
        self.answers_layout = QHBoxLayout(self.answers_widget)
        self.answers_layout.setContentsMargins(0, 0, 0, 0)
        self.answers_layout.setSpacing(12)
        qlayout.addWidget(self.answers_widget)
        actions = QHBoxLayout()
        self.question_action = QPushButton("Начать анкету")
        self.question_action.setObjectName("Secondary")
        self.question_action.setEnabled(False)
        self.question_action.clicked.connect(self.next_action)
        self.run_button = QPushButton("Выполнить вывод")
        self.run_button.setObjectName("Primary")
        self.run_button.setEnabled(False)
        self.run_button.clicked.connect(self.run_inference)
        actions.addWidget(self.question_action)
        actions.addStretch()
        actions.addWidget(self.run_button)
        qlayout.addLayout(actions)
        outer.addWidget(self.question_card, 2)

        settings = QHBoxLayout()
        method_box = QVBoxLayout()
        method_label = QLabel("Стратегия вывода")
        method_label.setObjectName("FieldLabel")
        self.method_combo = QComboBox()
        self.method_combo.setObjectName("FieldCombo")
        for key, label in METHODS.items():
            self.method_combo.addItem(label, key)
        self.method_combo.currentIndexChanged.connect(self.update_goals)
        method_box.addWidget(method_label)
        method_box.addWidget(self.method_combo)
        settings.addLayout(method_box, 1)
        goal_box = QVBoxLayout()
        self.goal_label = QLabel("Цель доказательства")
        self.goal_label.setObjectName("FieldLabel")
        self.goal_combo = QComboBox()
        self.goal_combo.setObjectName("FieldCombo")
        goal_box.addWidget(self.goal_label)
        goal_box.addWidget(self.goal_combo)
        settings.addLayout(goal_box, 2)
        outer.addLayout(settings)

        self.result_card = QFrame()
        self.result_card.setObjectName("ResultSurface")
        self.result_card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        apply_surface_shadow(self.result_card, blur=30, opacity=54, y_offset=8)
        result_layout = QVBoxLayout(self.result_card)
        result_layout.setContentsMargins(20, 16, 20, 16)
        result_header = QHBoxLayout()
        result_title = QLabel("Результат")
        result_title.setObjectName("SectionTitle")
        result_header.addWidget(result_title)
        result_header.addStretch()
        self.details_button = QPushButton("Показать ход доказательства")
        self.details_button.setObjectName("TextButton")
        self.details_button.setEnabled(False)
        self.details_button.clicked.connect(self.show_details)
        result_header.addWidget(self.details_button)
        result_layout.addLayout(result_header)
        self.result_label = QLabel("Результат появится после запуска вывода.")
        self.result_label.setObjectName("ResultText")
        self.result_label.setWordWrap(True)
        result_layout.addWidget(self.result_label)
        self.derived_list = FormulaListWidget()
        self.derived_list.setObjectName("DerivedList")
        self.derived_list.setMaximumHeight(190)
        result_layout.addWidget(self.derived_list)
        outer.addWidget(self.result_card, 1)

        # All consultation widgets are laid out directly in the page.

    def refresh(self):
        selected = self.base_combo.currentData()
        self.base_combo.blockSignals(True)
        self.base_combo.clear()
        for path in self.window.database_paths():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.base_combo.addItem(data.get("name", path.stem), str(path))
            except Exception:
                continue
        index = self.base_combo.findData(selected)
        if index >= 0:
            self.base_combo.setCurrentIndex(index)
        self.base_combo.blockSignals(False)
        self.load_selected_base()

    def reset_page_state(self):
        """Clear all transient consultation state before another base is shown."""
        self.questions = []
        self.answers = {}
        self.index = 0
        self.group = None
        self.last_details = []
        self.last_proof_result = None
        self.last_initial_facts = ()
        self.active_kb = None
        self.active_data = None
        self._clear_answers()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.question_step.setText("БАЗА ЗНАНИЙ")
        self.progress_label.setText("Выберите базу знаний")
        self.question_label.setText("Выберите базу знаний, чтобы начать работу.")
        self.question_action.setText("Начать анкету")
        self.question_action.setEnabled(False)
        self.run_button.setEnabled(False)
        self.method_combo.setCurrentIndex(0)
        self.goal_combo.clear()
        self.goal_combo.setEnabled(False)
        self.result_label.setText("Результат появится после запуска вывода.")
        self.derived_list.clear()
        self.details_button.setEnabled(False)

    def load_selected_base(self, *_):
        self.reset_page_state()
        path = self.base_combo.currentData()
        if not path:
            self.progress_label.setText("Нет доступной базы")
            self.question_label.setText("Создайте или импортируйте базу знаний в конструкторе.")
            return
        try:
            self.active_data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.active_kb = REPOSITORY.load_data(self.active_data)
            self.populate_goals()
            question_count = len(self.active_data.get("questionnaire", {}).get("questions", []))
            self.progress_label.setText(
                f"{len(self.active_kb.facts)} фактов · {len(self.active_kb.formulas)} формул · {question_count} вопросов"
            )
            self.question_step.setText("БАЗА ВЫБРАНА")
            self.question_label.setText(
                "База загружена. Пройдите анкету или запустите логический вывод."
            )
            self.question_action.setEnabled(question_count > 0)
            self.run_button.setEnabled(True)
        except Exception as error:
            self.active_kb = None
            self.active_data = None
            self.progress_label.setText("Не удалось загрузить базу")
            self.question_label.setText(f"Ошибка загрузки базы: {error}")

    def populate_goals(self):
        self.goal_combo.clear()
        seen = set()

        def collect(formula):
            if isinstance(formula, Atom):
                if formula not in seen:
                    seen.add(formula)
                    self.goal_combo.addItem(format_formula(formula), formula)
            elif isinstance(formula, (Conjunction, Disjunction)):
                for child in formula.formulas:
                    collect(child)
            elif isinstance(formula, Implication):
                collect(formula.consequent)
            elif isinstance(formula, QuantifiedFormula):
                collect(formula.formula)
            elif isinstance(formula, (Negation, Biconditional)):
                if isinstance(formula, Negation):
                    collect(formula.formula)
                else:
                    collect(formula.left)
                    collect(formula.right)

        if self.active_kb:
            for formula in self.active_kb.formulas:
                collect(formula)
        backward = self.method_combo.currentData() == "backward"
        self.goal_label.setVisible(backward)
        self.goal_combo.setVisible(backward)
        self.goal_combo.setEnabled(backward)

    def update_goals(self, *_):
        backward = self.method_combo.currentData() == "backward"
        self.goal_label.setVisible(backward)
        self.goal_combo.setVisible(backward)
        self.goal_combo.setEnabled(backward)

    def next_action(self):
        if not self.questions:
            self.start_questionnaire()
            return
        selected = self.group.checkedButton() if self.group else None
        # An unanswered question is intentionally left unknown.
        self.answers[self.questions[self.index]["id"]] = (
            selected.property("answer_id") if selected else None
        )
        if self.index + 1 < len(self.questions):
            self.index += 1
            self.show_question()
        else:
            self.finish_questionnaire()

    def start_questionnaire(self):
        if not self.active_data:
            QMessageBox.information(self, "Нет базы", "Сначала выберите или создайте базу знаний.")
            return
        self.questions = self.active_data.get("questionnaire", {}).get("questions", [])
        if not self.questions:
            QMessageBox.information(self, "Нет анкеты", "В этой базе пока нет вопросов. Их можно добавить в редакторе.")
            return
        self.answers = {}
        self.index = 0
        self.show_question()

    def show_question(self):
        question = self.questions[self.index]
        self.question_step.setText("АНКЕТА")
        self.progress_label.setText(f"Вопрос {self.index + 1} из {len(self.questions)}")
        self.progress.setMaximum(len(self.questions))
        self.progress.setValue(self.index + 1)
        self.question_label.setText(question.get("text", "Вопрос"))
        self._clear_answers()
        self.group = QButtonGroup(self)
        answer_options = question.get("answers", [])
        for answer in answer_options:
            card = AnswerOptionCard(answer, self.group, self.answers_widget)
            card.radio.setProperty("answer_id", answer.get("id"))
            self.answers_layout.addWidget(card, 1)
        self.question_action.setText("Следующий вопрос" if self.index < len(self.questions) - 1 else "Завершить анкету")

    def _clear_answers(self):
        while self.answers_layout.count():
            item = self.answers_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def finish_questionnaire(self):
        path = Path(self.base_combo.currentData())
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            questions = {item["id"]: item for item in self.questions}
            facts = list(data.get("facts", []))
            formulas = list(data.get("formulas", data.get("axioms", [])))
            for question_id, answer_id in self.answers.items():
                question = questions[question_id]
                answer = next((item for item in question.get("answers", []) if item.get("id") == answer_id), None)
                if answer:
                    if question.get("fact"):
                        value = answer.get("value", {
                            "yes": "true", "no": "false", "unknown": "unknown"
                        }.get(answer_id, "unknown"))
                        atom = question["fact"]
                        if value == "true":
                            existing = {
                                json.dumps(item.get("atom", {}), ensure_ascii=False, sort_keys=True)
                                for item in facts
                            }
                            key = json.dumps(atom, ensure_ascii=False, sort_keys=True)
                            if key not in existing:
                                facts.append({"atom": atom, "source": "questionnaire"})
                        elif value == "false":
                            negative = {"kind": "not", "formula": {"kind": "atom", **atom}}
                            existing = {
                                json.dumps(item.get("formula", item), ensure_ascii=False, sort_keys=True)
                                for item in formulas
                            }
                            key = json.dumps(negative, ensure_ascii=False, sort_keys=True)
                            if key not in existing:
                                formulas.append({"formula": negative})
                        # "unknown" deliberately contributes no positive or negative evidence.
                    else:
                        # Backward compatibility for questionnaires created with the old JSON editor.
                        facts.extend({"atom": item, "source": "questionnaire"} for item in answer.get("facts", []))
                        formulas.extend({"formula": item} for item in answer.get("formulas", []))
            data["facts"] = facts
            data["formulas"] = formulas
            data.pop("rules", None)
            data["schema_version"] = 3
            self.active_data = data
            self.active_kb = REPOSITORY.load_data(data)
            self.populate_goals()
            self.questions = []
            self.question_action.setText("Пройти анкету снова")
            self.question_step.setText("АНКЕТА ЗАВЕРШЕНА")
            self.question_label.setText("Анкета завершена. Можно выполнить логический вывод.")
            self.progress.setValue(self.progress.maximum())
            self._clear_answers()
            self.run_inference()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка анкеты", str(error))

    def run_inference(self):
        if not self.active_kb:
            self.load_selected_base()
        if not self.active_kb:
            QMessageBox.information(self, "Нет базы", "Не удалось загрузить базу знаний.")
            return
        method = self.method_combo.currentData()
        goal = self.goal_combo.currentData()
        if method == "backward" and goal is None:
            QMessageBox.information(self, "Не выбрана цель", "Добавьте формулу с заключением или выберите цель.")
            return
        self.last_method = method
        try:
            self.derived_list.clear()
            self.last_details = []
            self.last_proof_result = None
            self.last_initial_facts = ()
            if method == "forward":
                result = ForwardChainingStrategy().infer(self.active_kb)
                initial = {fact.atom for fact in self.active_kb.facts}
                self.last_proof_result = result
                self.last_initial_facts = tuple(initial)
                derived = sorted(result.derived_facts - initial, key=format_formula)
                self.result_label.setText(
                    f"Получено новых следствий: {len(derived)}. "
                    f"Проверено итераций: {result.iterations}."
                    if derived else "Новых следствий из имеющихся фактов не получено."
                )
                for atom in derived:
                    self.derived_list.add_formula_html(
                        format_formula_html(atom, highlight_conclusion=True)
                    )
                self.last_details = [
                    f"Стратегия: {METHODS[method]}",
                    f"Исходных фактов: {len(initial)}",
                    f"Логических формул: {len(self.active_kb.formulas)}",
                    f"Итераций: {result.iterations}",
                    "",
                    "Полученные следствия:",
                ] + [format_formula(item.conclusion) for item in result.steps]
            else:
                result = BackwardChainingStrategy().prove(self.active_kb, goal)
                self.last_proof_result = result
                self.result_label.setText(
                    ("ЦЕЛЬ ДОКАЗАНА" if result.proved else "ЦЕЛЬ НЕ ДОКАЗАНА")
                    + f"\n{format_formula(goal)}\n{result.reason}"
                )
                self.last_details = [
                    f"Стратегия: {METHODS[method]}",
                    f"Цель: {format_formula(goal)}",
                    f"Результат: {'доказана' if result.proved else 'не доказана'}",
                    result.reason,
                    "",
                    "Использованные формулы:",
                    *result.rule_ids,
                    "",
                    "Подстановки:",
                    *[f"{name} = {value}" for name, value in result.substitutions],
                ]
            self.details_button.setEnabled(bool(self.last_details))
        except Exception as error:
            self.result_label.setText(f"Не удалось выполнить вывод: {type(error).__name__}: {error}")
            self.last_details = []
            self.details_button.setEnabled(False)

    def show_details(self):
        if self.last_proof_result is not None and getattr(self, "last_method", None) == "forward":
            ProofGraphDialog(self.last_initial_facts, self.last_proof_result, self).exec()
        elif self.last_proof_result is not None and getattr(self, "last_method", None) == "backward":
            BackwardProofGraphDialog(self.last_proof_result, self).exec()
        elif self.last_details:
            DerivationDialog("Ход логического доказательства", self.last_details, self).exec()


class KnowledgeBasePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.data = None
        self.path = None

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 28)
        root.setSpacing(18)
        heading = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Редактирование базы знаний")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Предикаты, формулы, вопросы и константы")
        subtitle.setObjectName("Muted")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        heading.addLayout(titles, 1)
        self.import_button = QPushButton("Импортировать")
        self.import_button.setObjectName("Secondary")
        self.import_button.clicked.connect(self.import_json)
        self.new_button = QPushButton("＋ Новая база")
        self.new_button.setObjectName("Primary")
        self.new_button.clicked.connect(self.create_database)
        heading.addWidget(self.import_button)
        heading.addWidget(self.new_button)
        root.addLayout(heading)

        split = QSplitter()
        split.setObjectName("EditorSplit")
        split.setHandleWidth(6)
        self.items = DatabaseListWidget()
        self.items.setObjectName("DatabaseList")
        self.items.setMinimumWidth(180)
        self.items.setMaximumWidth(230)
        self.items.setWordWrap(True)
        self.items.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items.setItemDelegate(WrappedTextItemDelegate(self.items))
        self.items.currentItemChanged.connect(self.select_database)
        split.addWidget(self.items)

        right = QFrame()
        right.setObjectName("EditorWorkspace")
        right.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        apply_surface_shadow(right, blur=26, opacity=38, y_offset=7)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(20, 18, 20, 18)
        right_layout.setSpacing(12)
        self.db_title = QLabel("Выберите базу знаний")
        self.db_title.setObjectName("SectionTitle")
        right_layout.addWidget(self.db_title)
        self.db_description = QLabel("")
        self.db_description.setObjectName("Muted")
        self.db_description.setWordWrap(True)
        right_layout.addWidget(self.db_description)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("EditorTabs")
        self.predicate_list = QListWidget()
        self.predicate_list.setObjectName("PredicateList")
        self.predicate_list.setWordWrap(True)
        self.predicate_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.predicate_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.predicate_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.predicate_list.setSpacing(5)
        self.formula_list = FormulaListWidget()
        self.formula_list.setObjectName("FormulaList")
        self.formula_list.setWordWrap(True)
        self.formula_list.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.formula_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.formula_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.formula_list.setSpacing(5)
        self.question_list = QListWidget()
        self.question_list.setObjectName("QuestionList")
        self.constant_list = QListWidget()
        self.constant_list.setObjectName("ConstantList")
        self.tabs.addTab(self._predicate_catalog_panel(), "Предикаты")
        self.tabs.addTab(self._list_panel(self.formula_list, self.add_formula, self.edit_formula, self.delete_formula), "Формулы")
        self.tabs.addTab(self._list_panel(self.question_list, self.add_question, self.edit_question, self.delete_question), "Анкета")
        self.tabs.addTab(self._list_panel(self.constant_list, self.add_constant, self.edit_constant, self.delete_constant), "Константы")
        right_layout.addWidget(self.tabs, 1)
        bottom = QHBoxLayout()
        self.json_button = QPushButton("Открыть JSON")
        self.json_button.clicked.connect(self.open_json)
        self.delete_db_button = QPushButton("Удалить базу")
        self.delete_db_button.setObjectName("Danger")
        self.delete_db_button.clicked.connect(self.delete_database)
        self.save_button = QPushButton("Сохранить")
        self.save_button.setObjectName("Primary")
        self.save_button.clicked.connect(self.save)
        bottom.addWidget(self.json_button)
        bottom.addWidget(self.delete_db_button)
        bottom.addStretch()
        bottom.addWidget(self.save_button)
        right_layout.addLayout(bottom)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([205, 1170])
        root.addWidget(split, 1)

    def _predicate_catalog_panel(self):
        """Read-only catalogue derived from every atom used by the knowledge base."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 14, 8, 8)
        hint = QLabel(
            "Каталог формируется автоматически по формулам, исходным фактам "
            "и вопросам анкеты. Арность показывает количество аргументов предиката."
        )
        hint.setObjectName("Muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(self.predicate_list, 1)
        return panel

    def _list_panel(self, listing, add, edit, delete):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 14, 8, 8)
        layout.addWidget(listing, 1)
        actions = QHBoxLayout()
        for label, callback, name in (
            ("Добавить", add, "Primary"),
            ("Изменить", edit, "Secondary"),
            ("Удалить", delete, "Danger"),
        ):
            button = QPushButton(label)
            button.setObjectName(name)
            button.clicked.connect(callback)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        return panel

    def current_path(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh(self):
        selected = self.current_path()
        self.items.clear()
        for path in self.window.database_paths():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                name = data.get("name", path.stem)
                item = QListWidgetItem(name)
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.items.addItem(item)
                if str(path) == selected:
                    self.items.setCurrentItem(item)
            except Exception:
                continue
        if self.items.count() and self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        if not self.items.count():
            self.data = None
            self.path = None
            self._render()

    def select_database(self, *_):
        path = self.current_path()
        if not path:
            return
        try:
            self.path = Path(path)
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            self._ensure_default_constant()
            # Normalize legacy production records into formulas immediately.
            kb = REPOSITORY.load_data(self.data)
            self.data["formulas"] = [{"formula": REPOSITORY.formula_to_dict(item)} for item in kb.formulas]
            self.data.pop("rules", None)
            self.data["schema_version"] = 3
            self._render()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка базы", str(error))

    def _render(self):
        self.predicate_list.clear()
        self.formula_list.clear()
        self.question_list.clear()
        self.constant_list.clear()
        if not self.data:
            self.db_title.setText("Базы знаний не найдены")
            self.db_description.setText("Создайте новую базу или импортируйте JSON-файл.")
            return
        self.db_title.setText(self.data.get("name", "Без названия"))
        self.db_description.setText(self.data.get("description", "Описание не задано."))
        catalog = self._predicate_catalog()
        for entry in catalog:
            if entry["arity"] is None:
                arities = ", ".join(str(value) for value in entry["arities"])
                label = (
                    f"⚠ {entry['name']} — конфликт арности: {arities}"
                    f"  ·  использований: {entry['occurrences']}"
                )
            elif entry["arity"] == 0:
                label = (
                    f"{entry['name']}()  ·  без аргументов"
                    f"  ·  использований: {entry['occurrences']}"
                )
            else:
                arguments = ", ".join(f"x{i}" for i in range(1, entry["arity"] + 1))
                label = (
                    f"{entry['name']}({arguments})  ·  аргументов: {entry['arity']}"
                    f"  ·  использований: {entry['occurrences']}"
                )
            item = QListWidgetItem(label)
            item.setToolTip(
                f"Использований в базе: {entry['occurrences']}"
                + ("\nПредикат встречается с разным количеством аргументов." if entry["arity"] is None else "")
            )
            self.predicate_list.addItem(item)
        for item in self.data.get("formulas", []):
            try:
                formula = REPOSITORY.formula_from_dict(item.get("formula", item))
                self.formula_list.add_formula_html(format_formula_html(formula))
            except Exception:
                self.formula_list.addItem("Некорректная формула")
        questions = self.data.get("questionnaire", {}).get("questions", [])
        for question in questions:
            self.question_list.addItem(question.get("text", question.get("id", "Вопрос")))
        for name in self._known_constants():
            self.constant_list.addItem(name)

        self.tabs.setTabText(0, f"Предикаты · {len(catalog)}")
        self.tabs.setTabText(1, f"Формулы · {self.formula_list.count()}")
        self.tabs.setTabText(2, f"Анкета · {self.question_list.count()}")
        self.tabs.setTabText(3, f"Константы · {self.constant_list.count()}")

    def _ensure_default_constant(self):
        constants = self.data.setdefault("constants", [])
        if DEFAULT_USER_CONSTANT not in constants:
            constants.insert(0, DEFAULT_USER_CONSTANT)

    def _known_constants(self):
        names = [DEFAULT_USER_CONSTANT]
        for name in self.data.get("constants", []):
            if name not in names:
                names.append(name)

        def collect(value):
            if isinstance(value, dict):
                if value.get("kind") == "constant":
                    name = value.get("name", "")
                    if name and name not in names:
                        names.append(name)
                for child in value.values():
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)

        collect(self.data)
        return names

    def _predicate_catalog(self):
        """Collect unique predicate signatures and occurrence counts from all KB sources."""
        predicates = {}

        def collect(value):
            if isinstance(value, dict):
                name = value.get("predicate")
                arguments = value.get("arguments")
                if isinstance(name, str) and name.strip() and isinstance(arguments, list):
                    entry = predicates.setdefault(
                        name.strip(), {"arities": set(), "occurrences": 0}
                    )
                    entry["arities"].add(len(arguments))
                    entry["occurrences"] += 1
                for child in value.values():
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)

        # Legacy rules are included for completeness; current files are migrated
        # to formulas when selected, while questionnaire atoms remain in the questionnaire.
        for source in (
            self.data.get("facts", []),
            self.data.get("formulas", self.data.get("axioms", [])),
            self.data.get("rules", []),
            self.data.get("questionnaire", {}).get("questions", []),
        ):
            collect(source)

        result = []
        for name, details in predicates.items():
            arities = sorted(details["arities"])
            result.append({
                "name": name,
                "arities": arities,
                "arity": arities[0] if len(arities) == 1 else None,
                "occurrences": details["occurrences"],
            })
        return sorted(result, key=lambda item: item["name"].casefold())

    def _known_predicates(self):
        """Return only unambiguous signatures for use in questionnaire construction."""
        return {
            item["name"]: item["arity"]
            for item in self._predicate_catalog()
            if item["arity"] is not None
        }

    def _constant_used_in_formulas(self, name):
        def contains(value):
            if isinstance(value, dict):
                if value.get("kind") == "constant" and value.get("name") == name:
                    return True
                return any(contains(child) for child in value.values())
            if isinstance(value, list):
                return any(contains(child) for child in value)
            return False

        return any(
            contains(item.get("formula", item))
            for item in self.data.get("formulas", [])
        )

    def _create_constant_from_fact(self):
        name, ok = QInputDialog.getText(self, "Новая константа", "Имя константы:")
        if not ok:
            return None
        name = name.strip()
        if not name:
            QMessageBox.information(self, "Пустое имя", "Имя константы не может быть пустым.")
            return None
        constants = self.data.setdefault("constants", [])
        if name in constants:
            QMessageBox.information(self, "Константа уже существует", "Выберите её из списка.")
            return name
        constants.append(name)
        self._render()
        return name

    def _require_data(self):
        if not self.data:
            QMessageBox.information(self, "Нет базы", "Сначала создайте или выберите базу знаний.")
            return False
        return True

    def add_constant(self):
        if not self._require_data():
            return
        name, ok = QInputDialog.getText(self, "Новая константа", "Имя константы:")
        if not ok:
            return
        name = name.strip()
        if not name:
            QMessageBox.information(self, "Пустое имя", "Имя константы не может быть пустым.")
            return
        if name in self._known_constants():
            QMessageBox.information(self, "Дубликат", "Такая константа уже существует.")
            return
        self.data.setdefault("constants", []).append(name)
        self._render()

    def edit_constant(self):
        if not self._require_data() or self.constant_list.currentRow() < 0:
            return
        old_name = self.constant_list.currentItem().text()
        if old_name == DEFAULT_USER_CONSTANT:
            QMessageBox.information(
                self, "Системная константа",
                "Константа «Пользователь» создаётся автоматически и не может быть переименована."
            )
            return
        new_name, ok = QInputDialog.getText(
            self, "Изменить константу", "Имя константы:", text=old_name
        )
        if not ok:
            return
        new_name = new_name.strip()
        if not new_name:
            QMessageBox.information(self, "Пустое имя", "Имя константы не может быть пустым.")
            return
        if new_name != old_name and new_name in self._known_constants():
            QMessageBox.information(self, "Дубликат", "Такая константа уже существует.")
            return
        if new_name != old_name and self._constant_used_in_formulas(old_name):
            QMessageBox.information(
                self, "Константа используется в формулах",
                "Переименование этой константы затронуло бы существующие формулы. "
                "Редактирование формул в этой операции не выполняется."
            )
            return
        constants = self.data.setdefault("constants", [])
        if old_name in constants:
            constants[constants.index(old_name)] = new_name
        else:
            constants.append(new_name)
        for fact in self.data.get("facts", []):
            for term in fact.get("atom", {}).get("arguments", []):
                if term.get("kind") == "constant" and term.get("name") == old_name:
                    term["name"] = new_name
        self._render()

    def delete_constant(self):
        if not self._require_data() or self.constant_list.currentRow() < 0:
            return
        name = self.constant_list.currentItem().text()
        if name == DEFAULT_USER_CONSTANT:
            QMessageBox.information(
                self, "Системная константа",
                "Константа «Пользователь» создаётся автоматически и не может быть удалена."
            )
            return
        used_in_facts = any(
            term.get("kind") == "constant" and term.get("name") == name
            for fact in self.data.get("facts", [])
            for term in fact.get("atom", {}).get("arguments", [])
        )
        used = used_in_facts or self._constant_used_in_formulas(name)
        if used:
            QMessageBox.information(
                self, "Константа используется",
                "Нельзя удалить константу, пока она указана в одном или нескольких фактах."
            )
            return
        self.data["constants"] = [
            value for value in self.data.get("constants", []) if value != name
        ]
        self._render()

    def add_formula(self):
        if not self._require_data():
            return
        dialog = FormulaBuilderDialog(
            facts=self.data.get("facts", []),
            formulas=self.data.get("formulas", []),
            constants=self._known_constants(),
            predicates=self._known_predicates(), parent=self
        )
        if dialog.exec():
            try:
                self.data.setdefault("formulas", []).append({"formula": dialog.formula_data()})
                self._render()
            except Exception as error:
                QMessageBox.warning(self, "Некорректная формула", str(error))

    def edit_formula(self):
        if not self._require_data() or self.formula_list.currentRow() < 0:
            return
        index = self.formula_list.currentRow()
        item = self.data["formulas"][index]
        dialog = FormulaBuilderDialog(
            item.get("formula", item), facts=self.data.get("facts", []),
            formulas=self.data.get("formulas", []),
            constants=self._known_constants(), predicates=self._known_predicates(),
            parent=self
        )
        if dialog.exec():
            try:
                self.data["formulas"][index] = {"formula": dialog.formula_data()}
                self._render()
            except Exception as error:
                QMessageBox.warning(self, "Некорректная формула", str(error))

    def delete_formula(self):
        if self._require_data() and self.formula_list.currentRow() >= 0:
            del self.data["formulas"][self.formula_list.currentRow()]
            self._render()

    def add_question(self):
        if not self._require_data():
            return
        questions = self.data.setdefault("questionnaire", {}).setdefault("questions", [])
        dialog = QuestionnaireQuestionDialog(
            constants=self._known_constants(),
            predicates=self._known_predicates(),
            add_constant_callback=self._create_constant_from_fact,
            existing_ids=[item.get("id") for item in questions],
            parent=self,
        )
        if dialog.exec():
            try:
                questions.append(dialog.question_data())
                self._render()
            except Exception as error:
                QMessageBox.warning(self, "Некорректный вопрос", str(error))

    def edit_question(self):
        if not self._require_data() or self.question_list.currentRow() < 0:
            return
        questions = self.data.setdefault("questionnaire", {}).setdefault("questions", [])
        index = self.question_list.currentRow()
        dialog = QuestionnaireQuestionDialog(
            questions[index], constants=self._known_constants(),
            predicates=self._known_predicates(),
            add_constant_callback=self._create_constant_from_fact,
            existing_ids=[item.get("id") for item in questions],
            parent=self,
        )
        if dialog.exec():
            try:
                questions[index] = dialog.question_data()
                self._render()
            except Exception as error:
                QMessageBox.warning(self, "Некорректный вопрос", str(error))

    def delete_question(self):
        if self._require_data() and self.question_list.currentRow() >= 0:
            del self.data["questionnaire"]["questions"][self.question_list.currentRow()]
            self._render()

    def save(self):
        if not self._require_data():
            return
        try:
            self._ensure_default_constant()
            self.data.pop("rules", None)
            self.data["schema_version"] = 3
            REPOSITORY.load_data(self.data)
            write_data(self.path, self.data)
            self.window.refresh_all()
            QMessageBox.information(self, "Сохранено", "База знаний сохранена в едином формате логических формул.")
        except Exception as error:
            QMessageBox.warning(self, "Ошибка сохранения", str(error))

    def open_json(self):
        if self.path and JsonEditorDialog(self.path, self).exec():
            self.window.refresh_all()

    def import_json(self):
        source, _ = QFileDialog.getOpenFileName(self, "Импорт базы знаний", "", "JSON (*.json)")
        if not source:
            return
        try:
            data = json.loads(Path(source).read_text(encoding="utf-8"))
            kb = REPOSITORY.load_data(data)
            data.setdefault("constants", [])
            if DEFAULT_USER_CONSTANT not in data["constants"]:
                data["constants"].insert(0, DEFAULT_USER_CONSTANT)
            data["formulas"] = [{"formula": REPOSITORY.formula_to_dict(item)} for item in kb.formulas]
            data.pop("rules", None)
            data["schema_version"] = 3
            target = self.window.database_dir / Path(source).name
            if target.exists():
                raise ValueError("База с таким именем уже существует.")
            write_data(target, data)
            self.window.refresh_all()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка импорта", str(error))

    def create_database(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Новая база знаний", str(self.window.database_dir / "new_base.json"), "JSON (*.json)"
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        data = {
            "schema_version": 3,
            "name": Path(path).stem,
            "description": "Новая база знаний на основе логики предикатов первого порядка.",
            "facts": [],
            "constants": [DEFAULT_USER_CONSTANT],
            "formulas": [],
            "questionnaire": {"questions": []},
        }
        try:
            REPOSITORY.load_data(data)
            write_data(path, data)
            self.window.refresh_all()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка создания", str(error))

    def delete_database(self):
        if not self.path:
            return
        answer = QMessageBox.question(
            self, "Удалить базу", f"Удалить «{self.path.name}»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if answer == QMessageBox.StandardButton.Yes:
            try:
                self.path.unlink()
                self.window.refresh_all()
            except Exception as error:
                QMessageBox.warning(self, "Ошибка удаления", str(error))


class MainWindow(QMainWindow):
    def __init__(self, root):
        super().__init__()
        self.root = Path(root)
        self.database_dir = self.root / "data"
        self.database_dir.mkdir(exist_ok=True)
        self.setWindowTitle("Экспертная система")
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.setMinimumSize(900, 600)
        self.resize(min(1080, screen.width()), min(800, int(screen.height() * 0.9)))
        self.move(
            screen.x() + (screen.width() - self.width()) // 2,
            screen.y() + (screen.height() - self.height()) // 2,
        )
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(248)
        side = QVBoxLayout(self.sidebar)
        side.setContentsMargins(14, 18, 14, 18)
        side.setSpacing(8)

        self.sidebar_toggle = QPushButton("☰")
        self.sidebar_toggle.setObjectName("SidebarToggle")
        self.sidebar_toggle.setFixedSize(42, 42)
        self.sidebar_toggle.setToolTip("Свернуть меню")
        self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        side.addWidget(self.sidebar_toggle, alignment=Qt.AlignmentFlag.AlignLeft)

        brand = QLabel("Экспертная система")
        brand.setObjectName("Brand")
        brand.setWordWrap(True)
        side.addWidget(brand)
        side.addSpacing(12)

        self.stack = QStackedWidget()
        self.questionnaire = QuestionnairePage(self)
        self.editor = KnowledgeBasePage(self)
        self.stack.addWidget(self.questionnaire)
        self.stack.addWidget(self.editor)

        self.nav = []
        self.nav_items = [
            ("◈", "Использование", 0),
            ("▤", "Редактирование базы знаний", 1),
        ]
        for icon, label, index in self.nav_items:
            button = QPushButton(f"{icon}   {label}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setToolTip(label)
            button.clicked.connect(lambda checked=False, i=index: self.switch_page(i))
            side.addWidget(button)
            self.nav.append(button)
        side.addStretch()
        layout.addWidget(self.sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        style = self.root / "expert_system" / "presentation" / "style.qss"
        if style.exists():
            self.setStyleSheet(style.read_text(encoding="utf-8"))
        self.refresh_all()
        self.switch_page(0)

    def toggle_sidebar(self):
        collapsed = self.sidebar.width() > 100
        self.sidebar.setFixedWidth(76 if collapsed else 248)
        self.sidebar_toggle.setToolTip("Развернуть меню" if collapsed else "Свернуть меню")
        self.sidebar_toggle.setText("☰")
        self.sidebar_toggle.setFixedWidth(42)
        self.findChild(QLabel, "Brand").setVisible(not collapsed)
        for button, (icon, label, _) in zip(self.nav, self.nav_items):
            button.setText(icon if collapsed else f"{icon}   {label}")
            button.setToolTip(label)
            button.setStyleSheet("text-align: center; padding: 12px 4px;" if collapsed else "")

    def database_paths(self):
        return sorted(self.database_dir.glob("*.json"))

    def refresh_all(self):
        self.questionnaire.refresh()
        self.editor.refresh()

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.nav):
            button.setChecked(position == index)
