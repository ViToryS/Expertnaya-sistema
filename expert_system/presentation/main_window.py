import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QGuiApplication
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton,
    QStackedWidget, QComboBox, QMessageBox, QFileDialog, QPlainTextEdit,
    QDialog, QDialogButtonBox, QSplitter, QListWidget, QListWidgetItem,
    QFormLayout, QInputDialog, QTabWidget, QProgressBar, QRadioButton,
    QButtonGroup, QScrollArea, QLineEdit, QGroupBox, QLayout, QSizePolicy,
    QGraphicsDropShadowEffect
)

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.inference.formatting import format_formula, format_formula_pretty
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
