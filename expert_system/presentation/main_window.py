import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton,
    QStackedWidget, QComboBox, QMessageBox, QFileDialog, QPlainTextEdit,
    QGroupBox, QRadioButton, QButtonGroup, QDialog, QDialogButtonBox,
    QSplitter, QListWidget, QListWidgetItem, QFormLayout
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.inference.mixed_chaining import MixedChainingStrategy
from expert_system.inference.resolution import FirstOrderResolution
from expert_system.inference.formatting import format_formula


METHODS = {
    "forward": "Прямой вывод",
    "backward": "Обратный вывод",
    "mixed": "Смешанный вывод",
    "resolution": "Метод резолюций",
}


def atom_text(atom):
    args = [item.get("name", "") for item in atom.get("arguments", [])]
    return f'{atom.get("predicate", "Предикат")}({", ".join(args)})' if args else atom.get("predicate", "Предикат")


def result_text(atom):
    return format_formula(atom)


class JsonEditorDialog(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.setWindowTitle(f"Редактирование базы — {self.path.name}")
        self.resize(900, 700)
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
            JsonKnowledgeBaseRepository().load_data(data)
            self.path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.accept()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка базы знаний", str(error))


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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 28)
        layout.setSpacing(13)

        title = QLabel("Консультация и логический вывод")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        intro = QLabel(
            "Выберите базу знаний, пройдите опрос или используйте уже сохранённые факты. "
            "После этого выберите алгоритм логического вывода и, если требуется, цель доказательства."
        )
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        base_group = QGroupBox("База знаний")
        base_layout = QHBoxLayout(base_group)
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self.update_description)
        self.description = QLabel("Выберите базу знаний.")
        self.description.setWordWrap(True)
        base_layout.addWidget(self.combo, 1)
        base_layout.addWidget(self.description, 2)
        layout.addWidget(base_group)

        inference_group = QGroupBox("Параметры логического вывода")
        inference_layout = QFormLayout(inference_group)
        self.method_combo = QComboBox()
        for key, label in METHODS.items():
            self.method_combo.addItem(label, key)
        self.method_combo.currentIndexChanged.connect(self.update_method_help)
        self.goal_combo = QComboBox()
        self.goal_combo.setMinimumWidth(360)
        self.method_hint = QLabel("Прямой вывод автоматически получает все достижимые следствия.")
        self.method_hint.setWordWrap(True)
        inference_layout.addRow("Метод:", self.method_combo)
        inference_layout.addRow("Цель доказательства:", self.goal_combo)
        inference_layout.addRow("Принцип работы:", self.method_hint)
        layout.addWidget(inference_group)

        self.question_box = QGroupBox("Опрос")
        self.question_layout = QVBoxLayout(self.question_box)
        self.question_label = QLabel("Нажмите «Начать опрос», чтобы получить факты из ответов.")
        self.question_label.setWordWrap(True)
        self.question_layout.addWidget(self.question_label)
        layout.addWidget(self.question_box, 1)

        actions = QHBoxLayout()
        self.action = QPushButton("Начать опрос")
        self.action.setObjectName("Primary")
        self.action.clicked.connect(self.next_action)
        self.run_button = QPushButton("Выполнить логический вывод")
        self.run_button.clicked.connect(self.run_inference)
        actions.addWidget(self.action)
        actions.addWidget(self.run_button)
        actions.addStretch()
        layout.addLayout(actions)

        self.result = QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlaceholderText("Здесь появятся результаты вывода и объяснение доказательства.")
        layout.addWidget(self.result, 2)

    def refresh(self):
        current = self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        for path in self.window.database_paths():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.combo.addItem(data.get("name", path.stem), str(path))
            except Exception:
                continue
        index = self.combo.findData(current)
        if index >= 0:
            self.combo.setCurrentIndex(index)
        self.combo.blockSignals(False)
        self.update_description()
        self.load_selected_base()

    def update_description(self, *_):
        path = self.combo.currentData()
        if not path:
            self.description.setText("Нет доступных баз знаний. Создайте или импортируйте базу в разделе «Базы знаний».")
            self.goal_combo.clear()
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.description.setText(data.get("description", "Описание не задано."))
            self.load_selected_base()
        except Exception as error:
            self.description.setText(f"Не удалось прочитать базу: {error}")

    def load_selected_base(self):
        path = self.combo.currentData()
        if not path:
            self.active_kb = None
            self.active_data = None
            self.goal_combo.clear()
            return
        try:
            self.active_data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.active_kb = JsonKnowledgeBaseRepository().load_data(self.active_data)
            self.populate_goals()
        except Exception as error:
            self.active_kb = None
            self.goal_combo.clear()
            self.result.setPlainText(f"Ошибка загрузки базы знаний:\n{error}")

    def populate_goals(self):
        self.goal_combo.clear()
        if not self.active_kb:
            return
        seen = set()
        for rule in self.active_kb.rules:
            goal = rule.conclusion
            key = repr(goal)
            if key not in seen:
                self.goal_combo.addItem(result_text(goal), goal)
                seen.add(key)
        for formula in self.active_kb.formulas:
            # Формулы могут не быть атомами; цель в интерфейсе выбирается из атомарных заключений правил.
            continue
        self.update_method_help()

    def update_method_help(self, *_):
        method = self.method_combo.currentData()
        hints = {
            "forward": "Прямой вывод: от исходных фактов последовательно применяются правила до насыщения базы.",
            "backward": "Обратный вывод: система проверяет выбранную цель и рекурсивно доказывает её посылки.",
            "mixed": "Смешанный вывод: сначала строятся прямые следствия, затем для выбранной цели запускается обратное доказательство.",
            "resolution": "Резолюции: отрицание цели добавляется к базе, формулы преобразуются в КНФ; доказательство достигается получением пустой резольвенты.",
        }
        self.method_hint.setText(hints.get(method, ""))
        self.goal_combo.setEnabled(method != "forward")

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
            QMessageBox.information(self, "Нет базы", "Сначала создайте или импортируйте базу знаний.")
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.questions = data.get("questionnaire", {}).get("questions", [])
            if not self.questions:
                QMessageBox.information(self, "Нет вопросов", "В выбранной базе нет опросника. Можно запустить вывод по сохранённым фактам.")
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
        for answer in question.get("answers", []):
            radio = QRadioButton(answer.get("label", "Ответ"))
            radio.setProperty("answer_id", answer.get("id"))
            self.group.addButton(radio)
            self.question_layout.addWidget(radio)
        self.action.setText("Далее" if self.index < len(self.questions) - 1 else "Завершить опрос")
        self.result.clear()

    def save_answer(self):
        selected = self.group.checkedButton() if self.group else None
        if selected:
            self.answers[self.questions[self.index].get("id")] = selected.property("answer_id")

    def finish(self):
        self.save_answer()
        path = Path(self.combo.currentData())
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            questions_by_id = {q.get("id"): q for q in self.questions}
            selected_facts = []
            for question_id, answer_id in self.answers.items():
                question = questions_by_id.get(question_id, {})
                answer = next((a for a in question.get("answers", []) if a.get("id") == answer_id), None)
                if answer:
                    selected_facts.extend(answer.get("facts", []))
            # Результаты опроса заменяют пользовательские факты только в оперативной копии.
            # Файл базы знаний на диске не перезаписывается.
            data["facts"] = [{"atom": fact, "source": "questionnaire"} for fact in selected_facts]
            self.active_data = data
            self.active_kb = JsonKnowledgeBaseRepository().load_data(data)
            self.populate_goals()
            self.question_label.setText("Опрос завершён. Ответы преобразованы в факты. Можно повторить опрос или запустить другой метод вывода.")
            self.action.setText("Пройти опрос ещё раз")
            self.questions = []
            self.run_inference()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка формирования фактов", str(error))
            self.questions = []

    def run_inference(self):
        if not self.active_kb:
            self.load_selected_base()
        if not self.active_kb:
            QMessageBox.information(self, "Нет базы", "Не удалось загрузить базу знаний.")
            return
        method = self.method_combo.currentData()
        goal = self.goal_combo.currentData()
        if method != "forward" and goal is None:
            QMessageBox.information(self, "Не выбрана цель", "Для выбранного метода необходимо выбрать цель из списка заключений правил.")
            return
        try:
            lines = [f"База знаний: {self.active_kb.name}", f"Метод: {METHODS[method]}", f"Исходных фактов: {len(self.active_kb.facts)}", f"Правил: {len(self.active_kb.rules)}", ""]
            if method == "forward":
                result = ForwardChainingStrategy().infer(self.active_kb)
                initial = {fact.atom for fact in self.active_kb.facts}
                derived = sorted((item for item in result.derived_facts if item not in initial), key=result_text)
                lines += [f"Итераций: {result.iterations}", f"Получено новых фактов: {len(derived)}", "", "Выведенные факты:"]
                lines += [f"  • {result_text(item)}" for item in derived] or ["  Новых фактов не получено."]
                if result.steps:
                    lines += ["", "Ход вывода:"]
                    for step in result.steps:
                        premises = " И ".join(result_text(item) for item in step.premises)
                        lines.append(f"  {step.rule_id}: {premises} → {result_text(step.conclusion)}")
            elif method == "backward":
                result = BackwardChainingStrategy().prove(self.active_kb, goal)
                lines += [f"Цель: {result_text(goal)}", f"Результат: {'ДОКАЗАНА' if result.proved else 'НЕ ДОКАЗАНА'}", result.reason]
                if result.rule_ids:
                    lines += ["", "Использованные правила: " + " → ".join(result.rule_ids)]
            elif method == "mixed":
                result = MixedChainingStrategy().prove(self.active_kb, goal)
                lines += [f"Цель: {result_text(goal)}", f"Результат: {'ДОКАЗАНА' if result.proved else 'НЕ ДОКАЗАНА'}"]
                fwd = result.forward_result
                initial = {fact.atom for fact in self.active_kb.facts}
                derived = sorted((item for item in fwd.derived_facts if item not in initial), key=result_text)
                lines += [f"Прямой этап: {len(derived)} новых фактов за {fwd.iterations} итераций."]
                lines += ["Обратный этап: " + result.backward_result.reason]
                if result.backward_result.rule_ids:
                    lines += ["Использованные правила: " + " → ".join(result.backward_result.rule_ids)]
            elif method == "resolution":
                result = FirstOrderResolution().prove(self.active_kb, goal)
                lines += [f"Цель: {result_text(goal)}", f"Результат: {'ДОКАЗАНА' if result.proved else 'НЕ ДОКАЗАНА'}", result.reason]
                lines += [f"Клауз в результате: {len(result.clauses)}", f"Шагов резолюции: {len(result.steps)}"]
                if result.steps:
                    lines += ["", "Последние шаги резолюции:"]
                    for left, right, resolvent in result.steps[-12:]:
                        def clause_text(clause):
                            if not clause:
                                return "□"
                            return " ∨ ".join(("" if literal.positive else "¬") + result_text(literal.atom) for literal in clause)
                        lines.append(f"  ({clause_text(left)}) + ({clause_text(right)}) → ({clause_text(resolvent)})")
            self.result.setPlainText("\n".join(lines))
        except Exception as error:
            self.result.setPlainText(f"Ошибка выполнения логического вывода:\n{type(error).__name__}: {error}")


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
        intro = QLabel("Создавайте базы, просматривайте факты и правила, импортируйте JSON и редактируйте структуру базы знаний. Для полной настройки доступен исходный JSON.")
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
        for label, callback in (("Открыть и редактировать JSON", self.open_json), ("Импорт JSON", self.import_json), ("Создать базу", self.create_database), ("Удалить базу", self.delete_database)):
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
                continue
        if self.items.count() and self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        self.show_database()

    def show_database(self, *_):
        path = self.current_path()
        if not path:
            self.info.setPlainText("Базы знаний пока не добавлены.")
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            lines = [data.get("name", "Без названия"), "", data.get("description", ""), "", f'Исходные факты: {len(data.get("facts", []))}']
            for fact in data.get("facts", []):
                lines.append("  • " + atom_text(fact.get("atom", {})))
            lines.extend(["", f'Правила: {len(data.get("rules", []))}'])
            for rule in data.get("rules", []):
                premises = " И ".join(atom_text(x) for x in rule.get("premises", []))
                lines.append(f'{rule.get("id", "R")}: ЕСЛИ {premises}, ТО {atom_text(rule.get("conclusion", {}))}')
                if rule.get("description"):
                    lines.append("  " + rule["description"])
            formulas = data.get("formulas", data.get("axioms", []))
            lines.extend(["", f"Логические формулы/аксиомы: {len(formulas)}"])
            questions = data.get("questionnaire", {}).get("questions", [])
            lines.extend(["", f"Вопросы опросника: {len(questions)}"])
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
        data = {"schema_version": 1, "name": Path(path).stem, "description": "Новая база знаний.", "facts": [], "rules": [], "questionnaire": {"questions": []}}
        try:
            JsonKnowledgeBaseRepository().load_data(data)
            Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.window.refresh_all()
        except Exception as error:
            QMessageBox.warning(self, "Ошибка создания", str(error))

    def delete_database(self):
        path = self.current_path()
        if not path:
            return
        answer = QMessageBox.question(self, "Удаление", f"Удалить файл «{Path(path).name}»?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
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
        self.setWindowTitle("Forma — формально-логическая экспертная система")
        self.resize(1360, 900)
        self.setMinimumSize(1050, 700)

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
        caption = QLabel("FORMAL LOGIC WORKSPACE")
        caption.setObjectName("Muted")
        side.addWidget(caption)
        side.addSpacing(28)

        self.stack = QStackedWidget()
        self.questionnaire = QuestionnairePage(self)
        self.editor = KnowledgeBasePage(self)
        self.stack.addWidget(self.questionnaire)
        self.stack.addWidget(self.editor)

        self.nav = []
        for label, index in (("◈   Консультация и вывод", 0), ("▤   Базы знаний", 1)):
            button = QPushButton(label)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.switch_page(i))
            side.addWidget(button)
            self.nav.append(button)
        side.addStretch()
        footer = QLabel("FORWARD • BACKWARD\nMIXED • RESOLUTION")
        footer.setObjectName("Muted")
        side.addWidget(footer)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        style = self.root / "expert_system" / "presentation" / "style.qss"
        if style.exists():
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
