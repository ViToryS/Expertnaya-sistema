from itertools import product

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication,
    Biconditional, Quantifier, QuantifiedFormula,
)
from expert_system.domain.terms import Constant, Variable, FunctionTerm
from expert_system.inference.unification import substitute_formula, substitute_atom


UNKNOWN = None


def collect_constants(knowledge_base):
    constants = set()

    def visit_term(term):
        if isinstance(term, Constant):
            constants.add(term)
        elif isinstance(term, FunctionTerm):
            for argument in term.arguments:
                visit_term(argument)

    def visit_formula(formula):
        if isinstance(formula, Atom):
            for argument in formula.arguments:
                visit_term(argument)
        elif isinstance(formula, Negation):
            visit_formula(formula.formula)
        elif isinstance(formula, (Conjunction, Disjunction)):
            for item in formula.formulas:
                visit_formula(item)
        elif isinstance(formula, Implication):
            visit_formula(formula.antecedent)
            visit_formula(formula.consequent)
        elif isinstance(formula, Biconditional):
            visit_formula(formula.left)
            visit_formula(formula.right)
        elif isinstance(formula, QuantifiedFormula):
            visit_formula(formula.formula)

    for fact in knowledge_base.facts:
        for term in fact.atom.arguments:
            visit_term(term)
    for rule in knowledge_base.rules:
        for atom in (*rule.premises, rule.conclusion):
            for term in atom.arguments:
                visit_term(term)
    for formula in knowledge_base.formulas:
        visit_formula(formula)
    return tuple(sorted(constants, key=lambda item: item.name))


def explicit_negative_atoms(knowledge_base):
    result = set()

    def visit(formula):
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            result.add(formula.formula)
        elif isinstance(formula, (Conjunction, Disjunction)):
            for item in formula.formulas:
                visit(item)
        elif isinstance(formula, QuantifiedFormula):
            visit(formula.formula)

    for formula in knowledge_base.formulas:
        visit(formula)
    return result


def evaluate_formula(formula, positive_facts, negative_facts, domain):
    """Three-valued evaluation: missing knowledge is UNKNOWN, not false."""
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
        if any(value is False for value in values):
            return False
        return True if all(value is True for value in values) else UNKNOWN

    if isinstance(formula, Disjunction):
        values = [evaluate_formula(item, positive_facts, negative_facts, domain) for item in formula.formulas]
        if any(value is True for value in values):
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
        forward = Implication(formula.left, formula.right)
        backward = Implication(formula.right, formula.left)
        return evaluate_formula(Conjunction((forward, backward)), positive_facts, negative_facts, domain)

    if isinstance(formula, QuantifiedFormula):
        values = [
            evaluate_formula(
                substitute_formula(formula.formula, {formula.variable: item}),
                positive_facts, negative_facts, domain,
            )
            for item in domain
        ]
        if formula.quantifier == Quantifier.UNIVERSAL:
            if any(value is False for value in values):
                return False
            return True if all(value is True for value in values) else UNKNOWN
        if any(value is True for value in values):
            return True
        return False if all(value is False for value in values) else UNKNOWN

    raise TypeError(f"Неизвестный тип формулы: {type(formula).__name__}")


def _variables(formula):
    found = set()

    def term_visit(term):
        if isinstance(term, Variable):
            found.add(term)
        elif isinstance(term, FunctionTerm):
            for item in term.arguments:
                term_visit(item)

    def visit(node):
        if isinstance(node, Atom):
            for item in node.arguments:
                term_visit(item)
        elif isinstance(node, Negation):
            visit(node.formula)
        elif isinstance(node, (Conjunction, Disjunction)):
            for item in node.formulas:
                visit(item)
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
    return tuple(sorted(found, key=lambda item: item.name))


def _consequent_atoms(formula):
    if isinstance(formula, Atom):
        return (formula,)
    if isinstance(formula, Conjunction):
        result = []
        for item in formula.formulas:
            result.extend(_consequent_atoms(item))
        return tuple(result)
    # A disjunction is a valid formula, but it does not license choosing
    # one arbitrary disjunct as a fact.
    return ()


def formula_derived_atoms(knowledge_base, positive_facts, negative_facts):
    """Return atoms licensed by universally quantified implications in axioms."""
    domain = collect_constants(knowledge_base)
    if not domain:
        return set()
    additions = set()

    def inspect(formula):
        if isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                for value in domain:
                    inspect(substitute_formula(formula.formula, {formula.variable: value}))
            return
        if isinstance(formula, Implication):
            variables = _variables(formula.antecedent) + tuple(
                item for item in _variables(formula.consequent)
                if item not in _variables(formula.antecedent)
            )
            unique_variables = tuple(dict.fromkeys(variables))
            substitutions = product(domain, repeat=len(unique_variables)) if unique_variables else [()]
            for values in substitutions:
                substitution = dict(zip(unique_variables, values))
                antecedent = substitute_formula(formula.antecedent, substitution)
                if evaluate_formula(antecedent, positive_facts, negative_facts, domain) is True:
                    consequent = substitute_formula(formula.consequent, substitution)
                    additions.update(_consequent_atoms(consequent))
            return
        if isinstance(formula, Conjunction):
            for item in formula.formulas:
                inspect(item)

    for item in knowledge_base.formulas:
        inspect(item)
    return additions


def prove_formula(formula, positive_facts, negative_facts, domain):
    return evaluate_formula(formula, positive_facts, negative_facts, domain) is True
