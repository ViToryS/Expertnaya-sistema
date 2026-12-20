from itertools import product

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication,
    Biconditional, Quantifier, QuantifiedFormula,
)
from expert_system.domain.terms import Constant, Variable, FunctionTerm
from expert_system.inference.unification import substitute_formula


UNKNOWN = None


def collect_constants(knowledge_base):
    constants = set(getattr(knowledge_base, "constants", set()))

    def term(item):
        if isinstance(item, Constant):
            constants.add(item)
        elif isinstance(item, FunctionTerm):
            for arg in item.arguments:
                term(arg)

    def visit(formula):
        if isinstance(formula, Atom):
            for arg in formula.arguments:
                term(arg)
        elif isinstance(formula, Negation):
            visit(formula.formula)
        elif isinstance(formula, (Conjunction, Disjunction)):
            for child in formula.formulas:
                visit(child)
        elif isinstance(formula, Implication):
            visit(formula.antecedent)
            visit(formula.consequent)
        elif isinstance(formula, Biconditional):
            visit(formula.left)
            visit(formula.right)
        elif isinstance(formula, QuantifiedFormula):
            visit(formula.formula)

    for fact in knowledge_base.facts:
        visit(fact.atom)
    for formula in knowledge_base.formulas:
        visit(formula)
    return tuple(sorted(constants, key=lambda value: value.name))


def _free_variables(formula):
    def visit(node, bound):
        found = set()
        def term(item):
            if isinstance(item, Variable) and item not in bound:
                found.add(item)
            elif isinstance(item, FunctionTerm):
                for arg in item.arguments:
                    term(arg)
        if isinstance(node, Atom):
            for arg in node.arguments:
                term(arg)
        elif isinstance(node, Negation):
            found.update(visit(node.formula, bound))
        elif isinstance(node, (Conjunction, Disjunction)):
            for child in node.formulas:
                found.update(visit(child, bound))
        elif isinstance(node, Implication):
            found.update(visit(node.antecedent, bound))
            found.update(visit(node.consequent, bound))
        elif isinstance(node, Biconditional):
            found.update(visit(node.left, bound))
            found.update(visit(node.right, bound))
        elif isinstance(node, QuantifiedFormula):
            found.update(visit(node.formula, bound | {node.variable}))
        return found
    return tuple(sorted(visit(formula, set()), key=lambda value: value.name))


def explicit_negative_atoms(knowledge_base, domain=None):
    domain = tuple(domain if domain is not None else collect_constants(knowledge_base))
    negative = set()

    def visit(formula):
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            atom = formula.formula
            variables = _free_variables(atom)
            assignments = product(domain, repeat=len(variables)) if variables else [()]
            for values in assignments:
                negative.add(substitute_formula(atom, dict(zip(variables, values))))
        elif isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                for value in domain:
                    visit(substitute_formula(formula.formula, {formula.variable: value}))
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                visit(child)

    for formula in knowledge_base.formulas:
        visit(formula)
    return negative


def evaluate_formula(formula, positive_facts, negative_facts, domain):
    """Three-valued evaluation: True, False, or None (unknown)."""
    if isinstance(formula, Atom):
        if formula in positive_facts:
            return True
        if formula in negative_facts:
            return False
        return UNKNOWN
    if isinstance(formula, Negation):
        value = evaluate_formula(formula.formula, positive_facts, negative_facts, domain)
        return UNKNOWN if value is UNKNOWN else not value
    if isinstance(formula, Conjunction):
        values = [evaluate_formula(item, positive_facts, negative_facts, domain) for item in formula.formulas]
        if False in values:
            return False
        return True if all(value is True for value in values) else UNKNOWN
    if isinstance(formula, Disjunction):
        values = [evaluate_formula(item, positive_facts, negative_facts, domain) for item in formula.formulas]
        if True in values:
            return True
        return False if all(value is False for value in values) else UNKNOWN
    if isinstance(formula, Implication):
        left = evaluate_formula(formula.antecedent, positive_facts, negative_facts, domain)
        right = evaluate_formula(formula.consequent, positive_facts, negative_facts, domain)
        if left is False or right is True:
            return True
        if left is True and right is False:
            return False
        return UNKNOWN
    if isinstance(formula, Biconditional):
        return evaluate_formula(
            Conjunction((
                Implication(formula.left, formula.right),
                Implication(formula.right, formula.left),
            )), positive_facts, negative_facts, domain,
        )
    if isinstance(formula, QuantifiedFormula):
        if not domain:
            return UNKNOWN
        values = [
            evaluate_formula(
                substitute_formula(formula.formula, {formula.variable: value}),
                positive_facts, negative_facts, domain,
            )
            for value in domain
        ]
        if formula.quantifier == Quantifier.UNIVERSAL:
            if False in values:
                return False
            return True if all(value is True for value in values) else UNKNOWN
        if True in values:
            return True
        return False if all(value is False for value in values) else UNKNOWN
    raise TypeError(f"Неизвестный тип формулы: {type(formula).__name__}")


def _consequent_atoms(formula):
    if isinstance(formula, Atom):
        return (formula,)
    if isinstance(formula, Conjunction):
        return tuple(atom for child in formula.formulas for atom in _consequent_atoms(child))
    return ()


def formula_conclusions(knowledge_base, positive, negative, domain):
    """Apply universal instantiation and modus ponens to formula axioms."""
    additions = set()

    def inspect(formula):
        if isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                for value in domain:
                    inspect(substitute_formula(formula.formula, {formula.variable: value}))
            return
        if isinstance(formula, Biconditional):
            inspect(Implication(formula.left, formula.right))
            inspect(Implication(formula.right, formula.left))
        elif isinstance(formula, Implication):
            variables = _free_variables(formula)
            assignments = product(domain, repeat=len(variables)) if variables else [()]
            for values in assignments:
                grounded = substitute_formula(formula, dict(zip(variables, values)))
                if evaluate_formula(grounded.antecedent, positive, negative, domain) is True:
                    additions.update(_consequent_atoms(grounded.consequent))
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                inspect(child)

    for formula in knowledge_base.formulas:
        inspect(formula)
    return additions
