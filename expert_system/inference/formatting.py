import re
from expert_system.domain.formulas import Atom, Negation, Conjunction, Disjunction, Implication, Biconditional, QuantifiedFormula
from expert_system.domain.terms import Variable, Constant, FunctionTerm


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
    if isinstance(formula, Atom):
        name = display_name(formula.predicate)
        args = ", ".join(format_term(item) for item in formula.arguments)
        return f"{name} ({args})" if args else name
    if isinstance(formula, Negation):
        return f"НЕ ({format_formula(formula.formula)})"
    if isinstance(formula, Conjunction):
        return " И ".join(f"({format_formula(item)})" for item in formula.formulas)
    if isinstance(formula, Disjunction):
        return " ИЛИ ".join(f"({format_formula(item)})" for item in formula.formulas)
    if isinstance(formula, Implication):
        return f"ЕСЛИ {format_formula(formula.antecedent)}, ТО {format_formula(formula.consequent)}"
    if isinstance(formula, Biconditional):
        return f"({format_formula(formula.left)}) ТОГДА И ТОЛЬКО ТОГДА ({format_formula(formula.right)})"
    if isinstance(formula, QuantifiedFormula):
        quantifier = "Для всех" if formula.quantifier.value == "forall" else "Существует"
        return f"{quantifier} {format_term(formula.variable)}: {format_formula(formula.formula)}"
    return str(formula)
