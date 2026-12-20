import re
from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional, QuantifiedFormula,
)
from expert_system.domain.terms import Variable, Constant, FunctionTerm


# Цвета для HTML-отображения (тёмная тема приложения)
COLORS = {
    "atom": "#7dd3fc",       # светло-голубой — предикаты
    "not": "#fb7185",        # розово-красный — отрицание
    "and": "#86efac",        # зелёный — конъюнкция
    "or": "#fcd34d",         # жёлтый — дизъюнкция
    "implies": "#c4b5fd",    # фиолетовый — импликация
    "iff": "#f9a8d4",        # розовый — эквивалентность
    "forall": "#67e8f9",     # циан — ∀
    "exists": "#a5b4fc",     # индиго — ∃
    "paren": "#9ca3af",      # серый — скобки
    "text": "#e9e2f3",
}


def display_name(value):
    value = value.replace("_", " ")
    value = re.sub(r"(?<=[а-яёa-z])(?=[А-ЯЁA-Z])", " ", value)
    return value


def format_term(term):
    if isinstance(term, (Variable, Constant)):
        return display_name(term.name)
    if isinstance(term, FunctionTerm):
        name = display_name(term.name)
        return f"{name}({', '.join(format_term(item) for item in term.arguments)})"
    return str(term)


def format_formula(formula):
    """Плоский читаемый текст (для списков, логов, plain preview)."""
    if isinstance(formula, Atom):
        name = display_name(formula.predicate)
        args = ", ".join(format_term(item) for item in formula.arguments)
        return f"{name}({args})" if args else name
    if isinstance(formula, Negation):
        return f"¬({format_formula(formula.formula)})"
    if isinstance(formula, Conjunction):
        parts = [format_formula(item) for item in formula.formulas]
        return " ∧ ".join(
            f"({p})" if _needs_parens(item) else p
            for item, p in zip(formula.formulas, parts)
        )
    if isinstance(formula, Disjunction):
        parts = [format_formula(item) for item in formula.formulas]
        return " ∨ ".join(
            f"({p})" if _needs_parens(item) else p
            for item, p in zip(formula.formulas, parts)
        )
    if isinstance(formula, Implication):
        left = format_formula(formula.antecedent)
        right = format_formula(formula.consequent)
        return f"({left}) → ({right})"
    if isinstance(formula, Biconditional):
        left = format_formula(formula.left)
        right = format_formula(formula.right)
        return f"({left}) ↔ ({right})"
    if isinstance(formula, QuantifiedFormula):
        quantifier = "∀" if formula.quantifier.value == "forall" else "∃"
        return f"{quantifier}{format_term(formula.variable)}. {format_formula(formula.formula)}"
    return str(formula)


def format_formula_pretty(formula, indent=0):
    """Многострочное представление для сложных формул."""
    pad = "  " * indent
    if isinstance(formula, Atom):
        return pad + format_formula(formula)
    if isinstance(formula, Negation):
        inner = format_formula_pretty(formula.formula, indent + 1)
        return f"{pad}¬\n{inner}"
    if isinstance(formula, Conjunction):
        lines = [f"{pad}∧"]
        for item in formula.formulas:
            lines.append(format_formula_pretty(item, indent + 1))
        return "\n".join(lines)
    if isinstance(formula, Disjunction):
        lines = [f"{pad}∨"]
        for item in formula.formulas:
            lines.append(format_formula_pretty(item, indent + 1))
        return "\n".join(lines)
    if isinstance(formula, Implication):
        return (
            f"{pad}→\n"
            f"{pad}  ЕСЛИ:\n{format_formula_pretty(formula.antecedent, indent + 2)}\n"
            f"{pad}  ТО:\n{format_formula_pretty(formula.consequent, indent + 2)}"
        )
    if isinstance(formula, Biconditional):
        return (
            f"{pad}↔\n"
            f"{pad}  ЛЕВАЯ:\n{format_formula_pretty(formula.left, indent + 2)}\n"
            f"{pad}  ПРАВАЯ:\n{format_formula_pretty(formula.right, indent + 2)}"
        )
    if isinstance(formula, QuantifiedFormula):
        quantifier = "∀" if formula.quantifier.value == "forall" else "∃"
        var = format_term(formula.variable)
        return f"{pad}{quantifier}{var}.\n{format_formula_pretty(formula.formula, indent + 1)}"
    return pad + str(formula)


def format_formula_html(formula):
    """Компактная семантическая запись формулы для интерфейса приложения."""
    from html import escape

    def badge(text, kind):
        color, background = {
            "not": ("#fecdd3", "#542632"),
            "and": ("#bbf7d0", "#203d31"),
            "or": ("#fde68a", "#493a1d"),
            "implies": ("#ddd6fe", "#35294f"),
            "iff": ("#fbcfe8", "#4b2940"),
            "forall": ("#a5f3fc", "#1d3d46"),
            "exists": ("#c7d2fe", "#2d3154"),
        }[kind]
        return (
            f'<span style="color:{color}; background-color:{background}; '
            f'font-size:9pt; font-weight:700; padding:2px 6px; '
            f'border-radius:5px;">{escape(text)}</span>'
        )

    def atom_html(atom):
        name = escape(display_name(atom.predicate))
        args = ", ".join(escape(format_term(item)) for item in atom.arguments)
        if args:
            return (
                f'<span style="color:#8bd5f5; font-weight:650;">{name}</span>'
                f'<span style="color:#aaa2b8;">(</span>{args}'
                f'<span style="color:#aaa2b8;">)</span>'
            )
        return f'<span style="color:#8bd5f5; font-weight:650;">{name}</span>'

    if isinstance(formula, Atom):
        return atom_html(formula)

    if isinstance(formula, Negation):
        inner = format_formula_html(formula.formula)
        if _needs_parens(formula.formula):
            inner = f'<span style="color:#aaa2b8;">(</span>{inner}<span style="color:#aaa2b8;">)</span>'
        return f'{badge("НЕ", "not")} {inner}'

    if isinstance(formula, Conjunction):
        parts = []
        for item in formula.formulas:
            part = format_formula_html(item)
            if _needs_parens(item):
                part = f'<span style="color:#aaa2b8;">(</span>{part}<span style="color:#aaa2b8;">)</span>'
            parts.append(part)
        return f' {badge("И", "and")} '.join(parts)

    if isinstance(formula, Disjunction):
        parts = []
        for item in formula.formulas:
            part = format_formula_html(item)
            if _needs_parens(item):
                part = f'<span style="color:#aaa2b8;">(</span>{part}<span style="color:#aaa2b8;">)</span>'
            parts.append(part)
        return f' {badge("ИЛИ", "or")} '.join(parts)

    if isinstance(formula, Implication):
        left = format_formula_html(formula.antecedent)
        right = format_formula_html(formula.consequent)
        if _needs_parens(formula.antecedent):
            left = f'<span style="color:#aaa2b8;">(</span>{left}<span style="color:#aaa2b8;">)</span>'
        if _needs_parens(formula.consequent):
            right = f'<span style="color:#aaa2b8;">(</span>{right}<span style="color:#aaa2b8;">)</span>'
        return f'{badge("ЕСЛИ", "implies")} {left} {badge("ТО", "implies")} {right}'

    if isinstance(formula, Biconditional):
        left = format_formula_html(formula.left)
        right = format_formula_html(formula.right)
        return (
            f'{left} {badge("ТОГДА И ТОЛЬКО ТОГДА, КОГДА", "iff")} {right}'
        )

    if isinstance(formula, QuantifiedFormula):
        is_forall = formula.quantifier.value == "forall"
        kind = "forall" if is_forall else "exists"
        variable = escape(format_term(formula.variable))
        label = f"ДЛЯ КАЖДОГО {variable}" if is_forall else f"СУЩЕСТВУЕТ {variable}"
        inner = format_formula_html(formula.formula)
        return f'{badge(label, kind)} {inner}'

    return escape(str(formula))

def _needs_parens(formula):
    return isinstance(formula, (Conjunction, Disjunction, Implication, Biconditional))
