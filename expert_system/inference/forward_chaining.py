from dataclasses import dataclass
from itertools import product
from typing import Protocol

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    Quantifier, QuantifiedFormula,
)
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, evaluate_formula, _free_variables,
)
from expert_system.inference.unification import substitute_formula


class InferenceStrategy(Protocol):
    def infer(self, knowledge_base):
        ...


@dataclass(frozen=True)
class PremiseEvidence:
    """One positive or explicit-negative piece of evidence used by a rule."""
    atom: Atom
    negative: bool = False
    source_formula_index: int | None = None


@dataclass(frozen=True)
class DerivationStep:
    formula_index: int
    formula: object
    conclusion: Atom
    premises: tuple = ()
    iteration: int = 1
    grounded_formula: object | None = None
    substitutions: tuple = ()


@dataclass(frozen=True)
class InferenceResult:
    derived_facts: frozenset
    steps: tuple
    iterations: int


def _negative_sources(knowledge_base, domain):
    sources = {}

    def visit(formula, index):
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            atom = formula.formula
            variables = _free_variables(atom)
            assignments = product(domain, repeat=len(variables)) if variables else [()]
            for values in assignments:
                grounded = substitute_formula(atom, dict(zip(variables, values)))
                sources.setdefault(grounded, index)
        elif isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                for value in domain:
                    visit(substitute_formula(formula.formula, {formula.variable: value}), index)
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                visit(child, index)

    for index, formula in enumerate(knowledge_base.formulas, 1):
        visit(formula, index)
    return sources


def _unique_evidence(items):
    result = []
    seen = set()
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return tuple(result)


def _explain_true(formula, positive, negative, negative_sources, domain):
    """Return the minimal available evidence that makes a formula true."""
    if evaluate_formula(formula, positive, negative, domain) is not True:
        return None
    if isinstance(formula, Atom):
        return (PremiseEvidence(formula),) if formula in positive else None
    if isinstance(formula, Negation):
        return _explain_false(formula.formula, positive, negative, negative_sources, domain)
    if isinstance(formula, Conjunction):
        parts = [
            _explain_true(child, positive, negative, negative_sources, domain)
            for child in formula.formulas
        ]
        return _unique_evidence(item for part in parts for item in (part or ()))
    if isinstance(formula, Disjunction):
        for child in formula.formulas:
            evidence = _explain_true(child, positive, negative, negative_sources, domain)
            if evidence is not None:
                return evidence
    if isinstance(formula, Implication):
        evidence = _explain_false(
            formula.antecedent, positive, negative, negative_sources, domain
        )
        if evidence is not None:
            return evidence
        return _explain_true(
            formula.consequent, positive, negative, negative_sources, domain
        )
    if isinstance(formula, Biconditional):
        expanded = Conjunction((
            Implication(formula.left, formula.right),
            Implication(formula.right, formula.left),
        ))
        return _explain_true(expanded, positive, negative, negative_sources, domain)
    if isinstance(formula, QuantifiedFormula):
        instances = [
            substitute_formula(formula.formula, {formula.variable: value})
            for value in domain
        ]
        if formula.quantifier == Quantifier.UNIVERSAL:
            parts = [
                _explain_true(item, positive, negative, negative_sources, domain)
                for item in instances
            ]
            return _unique_evidence(item for part in parts for item in (part or ()))
        for item in instances:
            evidence = _explain_true(item, positive, negative, negative_sources, domain)
            if evidence is not None:
                return evidence
    return None


def _explain_false(formula, positive, negative, negative_sources, domain):
    """Return evidence for falsity, including explicit negative atoms."""
    if evaluate_formula(formula, positive, negative, domain) is not False:
        return None
    if isinstance(formula, Atom):
        if formula in negative:
            return (PremiseEvidence(
                formula, True, negative_sources.get(formula)
            ),)
        return None
    if isinstance(formula, Negation):
        return _explain_true(formula.formula, positive, negative, negative_sources, domain)
    if isinstance(formula, Conjunction):
        for child in formula.formulas:
            evidence = _explain_false(child, positive, negative, negative_sources, domain)
            if evidence is not None:
                return evidence
    if isinstance(formula, Disjunction):
        parts = [
            _explain_false(child, positive, negative, negative_sources, domain)
            for child in formula.formulas
        ]
        return _unique_evidence(item for part in parts for item in (part or ()))
    if isinstance(formula, Implication):
        left = _explain_true(
            formula.antecedent, positive, negative, negative_sources, domain
        )
        right = _explain_false(
            formula.consequent, positive, negative, negative_sources, domain
        )
        if left is not None and right is not None:
            return _unique_evidence((*left, *right))
    if isinstance(formula, Biconditional):
        expanded = Conjunction((
            Implication(formula.left, formula.right),
            Implication(formula.right, formula.left),
        ))
        return _explain_false(expanded, positive, negative, negative_sources, domain)
    if isinstance(formula, QuantifiedFormula):
        instances = [
            substitute_formula(formula.formula, {formula.variable: value})
            for value in domain
        ]
        if formula.quantifier == Quantifier.UNIVERSAL:
            for item in instances:
                evidence = _explain_false(item, positive, negative, negative_sources, domain)
                if evidence is not None:
                    return evidence
        else:
            parts = [
                _explain_false(item, positive, negative, negative_sources, domain)
                for item in instances
            ]
            return _unique_evidence(item for part in parts for item in (part or ()))
    return None


def _rule_instances(formula, formula_index, domain):
    """Yield grounded implications and their variable substitutions."""
    if isinstance(formula, QuantifiedFormula):
        if formula.quantifier == Quantifier.UNIVERSAL:
            for value in domain:
                yield from _rule_instances(
                    substitute_formula(formula.formula, {formula.variable: value}),
                    formula_index, domain,
                )
        return
    if isinstance(formula, Biconditional):
        yield from _rule_instances(
            Implication(formula.left, formula.right), formula_index, domain
        )
        yield from _rule_instances(
            Implication(formula.right, formula.left), formula_index, domain
        )
        return
    if isinstance(formula, Conjunction):
        for child in formula.formulas:
            yield from _rule_instances(child, formula_index, domain)
        return
    if isinstance(formula, Implication):
        variables = _free_variables(formula)
        assignments = product(domain, repeat=len(variables)) if variables else [()]
        for values in assignments:
            substitution = dict(zip(variables, values))
            yield (
                substitute_formula(formula, substitution),
                tuple((variable.name, value.name)
                      for variable, value in substitution.items()),
            )


def _consequent_atoms(formula):
    if isinstance(formula, Atom):
        return (formula,)
    if isinstance(formula, Conjunction):
        return tuple(atom for child in formula.formulas for atom in _consequent_atoms(child))
    return ()


class ForwardChainingStrategy:
    """Forward consequence generation with an exact provenance trace."""

    def __init__(self, max_iterations=1000):
        self.max_iterations = max_iterations

    def infer(self, knowledge_base):
        facts = {fact.atom for fact in knowledge_base.facts}
        negative = explicit_negative_atoms(knowledge_base)
        domain = collect_constants(knowledge_base)
        negative_sources = _negative_sources(knowledge_base, domain)
        steps = []

        for iteration in range(1, self.max_iterations + 1):
            additions = []
            pending = set()
            for formula_index, formula in enumerate(knowledge_base.formulas, 1):
                for grounded, substitutions in _rule_instances(
                    formula, formula_index, domain
                ):
                    if not isinstance(grounded, Implication):
                        continue
                    evidence = _explain_true(
                        grounded.antecedent, facts, negative,
                        negative_sources, domain,
                    )
                    if evidence is None:
                        continue
                    for conclusion in _consequent_atoms(grounded.consequent):
                        if conclusion in facts or conclusion in pending:
                            continue
                        pending.add(conclusion)
                        additions.append(DerivationStep(
                            formula_index=formula_index,
                            formula=formula,
                            conclusion=conclusion,
                            premises=evidence,
                            iteration=iteration,
                            grounded_formula=grounded,
                            substitutions=substitutions,
                        ))
            if not additions:
                return InferenceResult(frozenset(facts), tuple(steps), iteration)
            steps.extend(additions)
            facts.update(step.conclusion for step in additions)

        raise RuntimeError(
            "Прямой вывод превысил ограничение итераций; "
            "возможна бесконечная область термов."
        )
