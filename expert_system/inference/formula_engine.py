from itertools import product

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication,
    Biconditional, Quantifier, QuantifiedFormula,
)
from expert_system.domain.terms import Constant, Variable, FunctionTerm
from expert_system.inference.unification import substitute_formula


UNKNOWN = None


def collect_constants(knowledge_base):
    constants = set()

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
        for arg in fact.atom.arguments:
            term(arg)
    for rule in knowledge_base.rules:
        for atom in (*rule.premises, rule.conclusion):
            for arg in atom.arguments:
                term(arg)
    for formula in knowledge_base.formulas:
        visit(formula)
    return tuple(sorted(constants, key=lambda value: value.name))


def explicit_negative_atoms(knowledge_base, domain=None):
    domain = tuple(domain if domain is not None else collect_constants(knowledge_base))
    negative = set()

    def visit(formula):
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            atom = formula.formula
            variables = _free_variables(atom)
            assignments = product(domain, repeat=len(variables)) if variables else [()]
            for values in assignments:
                negative.add(_substitute_atom(atom, dict(zip(variables, values))))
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


def _free_variables(formula):
    found = set()

    def term(item):
        if isinstance(item, Variable):
            found.add(item)
        elif isinstance(item, FunctionTerm):
            for arg in item.arguments:
                term(arg)

    def visit(node):
        if isinstance(node, Atom):
            for arg in node.arguments:
                term(arg)
        elif isinstance(node, Negation):
            visit(node.formula)
        elif isinstance(node, (Conjunction, Disjunction)):
            for child in node.formulas:
                visit(child)
        elif isinstance(node, Implication):
            visit(node.antecedent)
            visit(node.consequent)
        elif isinstance(node, Biconditional):
            visit(node.left)
            visit(node.right)
        elif isinstance(node, QuantifiedFormula):
            visit(node.formula)
            found.discard(node.variable)

    visit(formula)
    return tuple(sorted(found, key=lambda value: value.name))


def _substitute_atom(atom, substitution):
    return substitute_formula(atom, substitution)


def evaluate_formula(formula, positive_facts, negative_facts, domain):
    """Three-valued logic: True, False, or None (unknown)."""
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
            )),
            positive_facts, negative_facts, domain,
        )
    if isinstance(formula, QuantifiedFormula):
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
        result = []
        for child in formula.formulas:
            result.extend(_consequent_atoms(child))
        return tuple(result)
    # From A -> (B or C) neither B nor C follows independently.
    return ()


def _ground_implication(formula, domain, positive, negative):
    additions = set()
    variables = _free_variables(formula)
    assignments = product(domain, repeat=len(variables)) if variables else [()]
    for values in assignments:
        substitution = dict(zip(variables, values))
        grounded = substitute_formula(formula, substitution)
        if not isinstance(grounded, Implication):
            continue
        if evaluate_formula(grounded.antecedent, positive, negative, domain) is True:
            additions.update(_consequent_atoms(grounded.consequent))
    return additions


def formula_conclusions(knowledge_base, positive, negative, domain):
    additions = set()

    def inspect(formula):
        if isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                for value in domain:
                    inspect(substitute_formula(formula.formula, {formula.variable: value}))
            return
        if isinstance(formula, Implication):
            additions.update(_ground_implication(formula, domain, positive, negative))
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                inspect(child)

    for formula in knowledge_base.formulas:
        inspect(formula)
    return additions
