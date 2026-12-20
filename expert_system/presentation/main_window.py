import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton,
    QStackedWidget, QComboBox, QMessageBox, QFileDialog, QPlainTextEdit,
    QGroupBox, QRadioButton, QButtonGroup, QDialog, QDialogButtonBox,
    QSplitter, QListWidget, QListWidgetItem
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.inference.forward_chaining import ForwardChainingStrategy


def atom_text(atom):
    args = [item.get("name", "") for item in atom.get("arguments", [])]
    return f'{atom.get("predicate", "Предикат")}({", ".join(args)})' if args else atom.get("predicate", "Предикат")


class JsonEditorDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.setWindowTitle("Редактор JSON")
        self.resize(850, 650)
        layout = QVBoxLayout(self)
        self.editor = QPlainTextEdit(self.path.read_text(encoding="utf-8"))
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.editor)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def save(self):
        try:
            data = json.loads(self.editor.toPlainText())
            JsonKnowledgeBaseRepository().load_from_data(data)
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.accept()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка JSON", str(error))


class QuestionnairePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.questions = []
        self.answers = {}
        self.index = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(17)

        title = QLabel("Опросник")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        intro = QLabel("Выберите базу знаний и ответьте на вопросы. Ответы будут преобразованы в факты для логического вывода.")
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        group = QGroupBox("Активная база знаний")
        row = QHBoxLayout(group)
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self.update_description)
        self.description = QLabel()
        self.description.setWordWrap(True)
        row.addWidget(self.combo, 1)
        row.addWidget(self.description, 2)
        layout.addWidget(group)

        self.question_box = QGroupBox("Готовы начать?")
        self.question_layout = QVBoxLayout(self.question_box)
        self.question_label = QLabel("После нажатия кнопки появятся вопросы выбранной базы знаний.")
        self.question_label.setWordWrap(True)
        self.question_layout.addWidget(self.question_label)
        layout.addWidget(self.question_box, 1)

        self.action = QPushButton("Начать опрос")
        self.action.setObjectName("Primary")
        self.action.clicked.connect(self.next_action)
        layout.addWidget(self.action, alignment=Qt.AlignmentFlag.AlignLeft)
        self.result = QLabel()
        self.result.setWordWrap(True)
        layout.addWidget(self.result)

    def refresh(self):
        current = self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        for path in self.window.database_paths():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.combo.addItem(data.get("name", path.stem), str(path))
            except Exception:
                pass
        index = self.combo.findData(current)
        if index >= 0:
            self.combo.setCurrentIndex(index)
        self.combo.blockSignals(False)
        self.update_description()

    def update_description(self):
        path = self.combo.currentData()
        if not path:
            self.description.setText("Нет доступных баз знаний.")
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.description.setText(data.get("description", "Описание не задано."))
        except Exception:
            self.description.setText("Не удалось прочитать описание базы.")

    def next_action(self):
        if not self.questions:
            self.start()
            return
        self.save_answer()
        if self.index + 1 < len(self.questions):
            self.index += 1
            self.show_question()
        else:
            self.finish()

    def start(self):
        path = self.combo.currentData()
        if not path:
            QMessageBox.information(self, "Нет базы", "Сначала добавьте базу знаний в редакторе.")
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.questions = data.get("questionnaire", {}).get("questions", [])
            if not self.questions:
                QMessageBox.information(self, "Нет вопросов", "В этой базе пока нет вопросов опросника.")
                return
            self.answers = {}
            self.index = 0
            self.show_question()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка", str(error))

    def show_question(self):
        question = self.questions[self.index]
        self.question_label.setText(f'{self.index + 1} / {len(self.questions)}\n\n{question.get("text", "Вопрос")}')
        while self.question_layout.count() > 1:
            item = self.question_layout.takeAt(1)
            if item.widget():
                item.widget().deleteLater()
        self.group = QButtonGroup(self)
        self.radios = []
        for answer in question.get("answers", []):
            radio = QRadioButton(answer.get("label", "Ответ"))
            radio.setProperty("answer_id", answer.get("id"))
            self.group.addButton(radio)
            self.question_layout.addWidget(radio)
            self.radios.append(radio)
        self.action.setText("Далее" if self.index < len(self.questions) - 1 else "Завершить опрос")
        self.result.clear()

    def save_answer(self):
        selected = self.group.checkedButton() if hasattr(self, "group") else None
        if selected:
            self.answers[self.questions[self.index].get("id")] = selected.property("answer_id")

    def finish(self):
        self.save_answer()
        path = Path(self.combo.currentData())
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            by_id = {q.get("id"): q for q in self.questions}
            facts = []
            for question_id, answer_id in self.answers.items():
                for answer in by_id.get(question_id, {}).get("answers", []):
                    if answer.get("id") == answer_id:
                        facts.extend(answer.get("facts", []))
            data["facts"] = [{"atom": fact, "source": "questionnaire"} for fact in facts]
            kb = JsonKnowledgeBaseRepository().load_data(data)
            result = ForwardChainingStrategy().infer(kb)
            initial = {fact.atom for fact in kb.facts}
            output = []
            for atom in result.derived_facts:
                if atom not in initial:
                    names = [getattr(term, "name", "?") for term in atom.arguments]
                    output.append(f'{atom.predicate}({", ".join(names)})' if names else atom.predicate)
            self.result.setText("Выводы системы:\n• " + "\n• ".join(sorted(output)) if output else "Новых выводов по выбранным ответам нет.")
            self.question_label.setText("Опрос завершён. Можно пройти его ещё раз.")
            self.action.setText("Пройти ещё раз")
            self.questions = []
        except Exception as error:
            QMessageBox.warning(self, "Ошибка вывода", str(error))
            self.questions = []


class KnowledgeBasePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(15)
        title = QLabel("Редактор баз знаний")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        intro = QLabel("Просматривайте факты и правила, импортируйте базы и редактируйте исходный JSON. Логическая запись доступна для точной настройки.")
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        split = QSplitter()
        self.items = QListWidget()
        self.items.currentItemChanged.connect(self.show_database)
        split.addWidget(self.items)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        self.info = QPlainTextEdit()
        self.info.setReadOnly(True)
        right_layout.addWidget(self.info)
        buttons = QHBoxLayout()
        for label, callback in (
            ("Открыть JSON", self.open_json),
            ("Импорт JSON", self.import_json),
            ("Создать базу", self.create_database),
            ("Удалить базу", self.delete_database)
        ):
            button = QPushButton(label)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        right_layout.addLayout(buttons)
        split.addWidget(right)
        split.setSizes([280, 750])
        layout.addWidget(split, 1)

    def current_path(self):
        item = self.items.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh(self):
        selected = self.current_path()
        self.items.clear()
        for path in self.window.database_paths():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                item = QListWidgetItem(data.get("name", path.stem))
                item.setData(Qt.ItemDataRole.UserRole, str(path))
                self.items.addItem(item)
                if str(path) == selected:
                    self.items.setCurrentItem(item)
            except Exception:
                pass
        if self.items.count() and self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        self.show_database()

    def show_database(self, *args):
        path = self.current_path()
        if not path:
            self.info.setPlainText("Базы знаний пока не добавлены.")
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            lines = [data.get("name", "Без названия"), "", data.get("description", ""), "",
                     f'Исходные факты: {len(data.get("facts", []))}']
            for fact in data.get("facts", []):
                lines.append("  • " + atom_text(fact.get("atom", {})))
            lines.extend(["", f'Правила: {len(data.get("rules", []))}'])
            for rule in data.get("rules", []):
                premises = " И ".join(atom_text(x) for x in rule.get("premises", []))
                variables = []
                for atom in rule.get("premises", []) + [rule.get("conclusion", {})]:
                    for term in atom.get("arguments", []):
                        if term.get("kind") == "variable" and term.get("name") not in variables:
                            variables.append(term.get("name"))
                quantifier = f'Для всех {", ".join(variables)}: ' if variables else ""
                lines.append(f'{rule.get("id", "R")}: {quantifier}ЕСЛИ {premises}, ТО {atom_text(rule.get("conclusion", {}))}')
                if rule.get("description"):
                    lines.append("  " + rule["description"])
            questions = data.get("questionnaire", {}).get("questions", [])
            lines.extend(["", f"Вопросы: {len(questions)}"])
            for question in questions:
                lines.append("  • " + question.get("text", ""))
            self.info.setPlainText("\n".join(lines))
        except Exception as error:
            self.info.setPlainText(str(error))

    def open_json(self):
        path = self.current_path()
        if path and JsonEditorDialog(path, self).exec():
            self.refresh()
            self.window.refresh_all()

    def import_json(self):
        source, _ = QFileDialog.getOpenFileName(self, "Импорт базы", "", "JSON (*.json)")
        if not source:
            return
        try:
            data = json.loads(Path(source).read_text(encoding="utf-8"))
            JsonKnowledgeBaseRepository().load_data(data)
            target = self.window.database_dir / Path(source).name
            if target.exists():
                raise ValueError("Файл с таким именем уже существует в папке data.")
            target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.window.refresh_all()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка импорта", str(error))

    def create_database(self):
        path, _ = QFileDialog.getSaveFileName(self, "Создать базу", str(self.window.database_dir / "new_base.json"), "JSON (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        data = {"schema_version": 1, "name": Path(path).stem, "description": "Новая база знаний.",
                "facts": [], "rules": [], "questionnaire": {"questions": []}}
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.window.refresh_all()

    def delete_database(self):
        path = self.current_path()
        if not path:
            return
        answer = QMessageBox.question(self, "Удаление", f"Удалить файл «{Path(path).name}»?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            try:
                Path(path).unlink()
                self.window.refresh_all()
            except Exception as error:
                QMessageBox.warning(self, "Ошибка", str(error))


class MainWindow(QMainWindow):
    def __init__(self, root):
        super().__init__()
        self.root = Path(root)
        self.database_dir = self.root / "data"
        self.database_dir.mkdir(exist_ok=True)
        self.setWindowTitle("Forma — экспертная система")
        self.resize(1280, 820)
        self.setMinimumSize(980, 650)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(245)
        side = QVBoxLayout(sidebar)
        brand = QLabel("FORMA.")
        brand.setObjectName("Brand")
        side.addWidget(brand)
        caption = QLabel("LOGIC • KNOWLEDGE • AI")
        caption.setObjectName("Muted")
        side.addWidget(caption)
        side.addSpacing(28)

        self.stack = QStackedWidget()
        self.questionnaire = QuestionnairePage(self)
        self.editor = KnowledgeBasePage(self)
        self.stack.addWidget(self.questionnaire)
        self.stack.addWidget(self.editor)

        self.nav = []
        for label, index in (("◈   Опросник", 0), ("▤   Базы знаний", 1)):
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.switch_page(i))
            side.addWidget(button)
            self.nav.append(button)
        side.addStretch()
        footer = QLabel("FORMAL LOGIC WORKSPACE\nВерсия 0.1")
        footer.setObjectName("Muted")
        side.addWidget(footer)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        style = self.root / "expert_system" / "presentation" / "style.qss"
        self.setStyleSheet(style.read_text(encoding="utf-8"))
        self.refresh_all()
        self.switch_page(0)

    def database_paths(self):
        return sorted(self.database_dir.glob("*.json"))

    def refresh_all(self):
        self.questionnaire.refresh()
        self.editor.refresh()

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)
        for position, button in enumerate(self.nav):
            button.setChecked(position == index)
