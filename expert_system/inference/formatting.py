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


def format_formula_html(formula, highlight_conclusion=False):
    """Render formulas as indented logical blocks, similar to formatted code."""
    from html import escape

    def badge(text, kind):
        palette = {
            "not": ("#fecdd3", "#542632"),
            "and": ("#bbf7d0", "#203d31"),
            "or": ("#fde68a", "#493a1d"),
            "implies": ("#ddd6fe", "#35294f"),
            "iff": ("#fbcfe8", "#4b2940"),
        }
        color, background = palette[kind]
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

    def row(value, depth=0, extra=""):
        return (
            f'<p style="margin-top:0px; margin-bottom:6px; '
            f'margin-left:{depth * 22}px; {extra}">{value}</p>'
        )

    def inline(node):
        if isinstance(node, Atom):
            return atom_html(node)
        if isinstance(node, Negation) and isinstance(node.formula, Atom):
            return badge("НЕ", "not") + " " + atom_html(node.formula)
        return None

    def render_conclusion(node, depth):
        value = render(node, depth + 1)
        return (
            f'<div style="margin-left:{(depth + 1) * 22}px; margin-top:2px; '
            f'margin-bottom:7px; padding:8px 11px; background-color:#263b35; '
            f'border:1px solid #47745f; border-radius:8px; '
            f'color:#d1fae5; font-size:14pt; font-weight:650;">{value}</div>'
        )

    def render(node, depth=0):
        if isinstance(node, Atom):
            return row(atom_html(node), depth)
        if isinstance(node, QuantifiedFormula):
            label = "Для всех" if node.quantifier.value == "forall" else "Существует"
            variable = escape(format_term(node.variable))
            header = row(
                f'<span style="color:#e9e2f3; font-size:13pt; font-weight:400;">'
                f'{label} {variable}</span>',
                depth,
                "margin-bottom:9px;",
            )
            return header + render(node.formula, depth + 1)
        if isinstance(node, Implication):
            return (
                row(badge("ЕСЛИ", "implies"), depth, "margin-bottom:7px;")
                + render(node.antecedent, depth + 1)
                + row(badge("ТО", "implies"), depth, "margin-top:5px; margin-bottom:7px;")
                + render_conclusion(node.consequent, depth)
            )
        if isinstance(node, (Conjunction, Disjunction)):
            operator = "И" if isinstance(node, Conjunction) else "ИЛИ"
            kind = "and" if isinstance(node, Conjunction) else "or"
            parts = []
            for index, child in enumerate(node.formulas):
                marker = "" if index == 0 else badge(operator, kind) + " "
                simple = inline(child)
                if simple is not None:
                    parts.append(row(marker + simple, depth))
                else:
                    if marker:
                        parts.append(row(marker, depth, "margin-bottom:2px;"))
                    parts.append(render(child, depth + 1))
            return "".join(parts)
        if isinstance(node, Negation):
            simple = inline(node.formula)
            if simple is not None:
                return row(simple, depth)
            return row(badge("НЕ", "not"), depth) + render(node.formula, depth + 1)
        if isinstance(node, Biconditional):
            return (
                render(node.left, depth + 1)
                + row(badge("ТОГДА И ТОЛЬКО ТОГДА, КОГДА", "iff"), depth)
                + render(node.right, depth + 1)
            )
        return row(escape(str(node)), depth)

    rendered = render(formula)
    if highlight_conclusion:
        return (
            '<div style="padding:9px 12px; background-color:#263b35; '
            'border:1px solid #47745f; border-radius:9px; '
            'color:#d1fae5; font-size:14pt; font-weight:650;">'
            + rendered + '</div>'
        )
    return rendered

def _needs_parens(formula):
    return isinstance(formula, (Conjunction, Disjunction, Implication, Biconditional))
