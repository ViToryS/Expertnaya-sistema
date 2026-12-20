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
    """Цветной HTML для предпросмотра и богатого отображения."""
    def span(kind, text):
        color = COLORS.get(kind, COLORS["text"])
        return f'<span style="color:{color}; font-weight:600;">{text}</span>'

    def wrap_parens(html):
        return f'{span("paren", "(")}{html}{span("paren", ")")}'

    if isinstance(formula, Atom):
        name = display_name(formula.predicate)
        args = ", ".join(format_term(item) for item in formula.arguments)
        body = f"{name}({args})" if args else name
        return span("atom", body)

    if isinstance(formula, Negation):
        return (
            f'{span("not", "¬")}'
            f'{wrap_parens(format_formula_html(formula.formula))}'
        )

    if isinstance(formula, Conjunction):
        parts = []
        for item in formula.formulas:
            part = format_formula_html(item)
            if _needs_parens(item):
                part = wrap_parens(part)
            parts.append(part)
        joiner = f' {span("and", "∧")} '
        return joiner.join(parts)

    if isinstance(formula, Disjunction):
        parts = []
        for item in formula.formulas:
            part = format_formula_html(item)
            if _needs_parens(item):
                part = wrap_parens(part)
            parts.append(part)
        joiner = f' {span("or", "∨")} '
        return joiner.join(parts)

    if isinstance(formula, Implication):
        left = format_formula_html(formula.antecedent)
        right = format_formula_html(formula.consequent)
        return (
            f'{wrap_parens(left)} '
            f'{span("implies", "→")} '
            f'{wrap_parens(right)}'
        )

    if isinstance(formula, Biconditional):
        left = format_formula_html(formula.left)
        right = format_formula_html(formula.right)
        return (
            f'{wrap_parens(left)} '
            f'{span("iff", "↔")} '
            f'{wrap_parens(right)}'
        )

    if isinstance(formula, QuantifiedFormula):
        is_forall = formula.quantifier.value == "forall"
        quant = "∀" if is_forall else "∃"
        kind = "forall" if is_forall else "exists"
        var = format_term(formula.variable)
        return (
            f'{span(kind, quant + var)}. '
            f'{format_formula_html(formula.formula)}'
        )

    return str(formula)


def _needs_parens(formula):
    return isinstance(formula, (Conjunction, Disjunction, Implication, Biconditional))
