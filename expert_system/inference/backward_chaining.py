from dataclasses import dataclass

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    Quantifier, QuantifiedFormula,
)
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, evaluate_formula,
)
from expert_system.inference.unification import (
    unify_atoms, substitute_formula, substitute_atom,
)


@dataclass(frozen=True)
class BackwardProof:
    proved: bool
    goal: object
    rule_ids: tuple
    substitutions: tuple
    reason: str


class BackwardChainingStrategy:
    """Goal-directed proof using only the formula set and asserted facts."""

    def __init__(self, max_depth=100, max_branches=5000):
        self.max_depth = max_depth
        self.max_branches = max_branches
        self._branches = 0

    def prove(self, knowledge_base, goal):
        self._branches = 0
        domain = collect_constants(knowledge_base)
        negative = explicit_negative_atoms(knowledge_base, domain)
        positive = {fact.atom for fact in knowledge_base.facts}
        proved, used, substitutions = self._prove_formula(
            knowledge_base, goal, positive, negative, domain, 0, set()
        )
        if proved:
            return BackwardProof(True, goal, tuple(dict.fromkeys(used)), tuple(substitutions),
                                 "Цель доказана из фактов и логических формул базы знаний.")
        return BackwardProof(False, goal, tuple(dict.fromkeys(used)), tuple(substitutions),
                             "Цель не доказана: в базе недостаточно подтверждающих фактов.")

    def _prove_formula(self, kb, formula, positive, negative, domain, depth, ancestors):
        if depth > self.max_depth or self._branches >= self.max_branches:
            return False, [], []
        self._branches += 1

        if isinstance(formula, Atom):
            return self._prove_atom(kb, formula, positive, negative, domain, depth, ancestors)
        if isinstance(formula, Negation):
            value = self._prove_formula(kb, formula.formula, positive, negative, domain, depth + 1, ancestors)
            if value[0]:
                return False, value[1], value[2]
            if isinstance(formula.formula, Atom) and formula.formula in negative:
                return True, [], []
            return False, [], []
        if isinstance(formula, Conjunction):
            used, substitutions = [], []
            for child in formula.formulas:
                ok, child_used, child_subs = self._prove_formula(
                    kb, child, positive, negative, domain, depth + 1, ancestors
                )
                if not ok:
                    return False, used + child_used, substitutions + child_subs
                used += child_used
                substitutions += child_subs
            return True, used, substitutions
        if isinstance(formula, Disjunction):
            for child in formula.formulas:
                ok, used, substitutions = self._prove_formula(
                    kb, child, positive, negative, domain, depth + 1, ancestors
                )
                if ok:
                    return True, used, substitutions
            return False, [], []
        if isinstance(formula, Implication):
            antecedent = self._prove_formula(kb, formula.antecedent, positive, negative, domain, depth + 1, ancestors)
            if not antecedent[0]:
                return True, antecedent[1], antecedent[2]
            return self._prove_formula(kb, formula.consequent, positive, negative, domain, depth + 1, ancestors)
        if isinstance(formula, Biconditional):
            left = self._prove_formula(kb, formula.left, positive, negative, domain, depth + 1, ancestors)
            right = self._prove_formula(kb, formula.right, positive, negative, domain, depth + 1, ancestors)
            return left[0] == right[0], left[1] + right[1], left[2] + right[2]
        if isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                used, substitutions = [], []
                for value in domain:
                    instance = substitute_formula(formula.formula, {formula.variable: value})
                    ok, child_used, child_subs = self._prove_formula(
                        kb, instance, positive, negative, domain, depth + 1, ancestors
                    )
                    if not ok:
                        return False, used + child_used, substitutions + child_subs
                    used += child_used
                    substitutions += child_subs + [(formula.variable.name, value.name)]
                return True, used, substitutions
            for value in domain:
                instance = substitute_formula(formula.formula, {formula.variable: value})
                ok, used, substitutions = self._prove_formula(
                    kb, instance, positive, negative, domain, depth + 1, ancestors
                )
                if ok:
                    return True, used, substitutions + [(formula.variable.name, value.name)]
            return False, [], []
        return False, [], []

    def _prove_atom(self, kb, goal, positive, negative, domain, depth, ancestors):
        for fact in positive:
            match = unify_atoms(goal, fact)
            if match is not None:
                return True, [], list(match.items())

        marker = repr(goal)
        if marker in ancestors:
            return False, [], []

        for index, axiom in enumerate(kb.formulas, 1):
            for instance in self._universal_instances(axiom, domain):
                implications = self._implications(instance)
                for implication in implications:
                    consequent_atoms = self._atomic_consequents(implication.consequent)
                    for consequent in consequent_atoms:
                        match = unify_atoms(goal, consequent)
                        if match is None:
                            continue
                        antecedent = substitute_formula(implication.antecedent, match)
                        ok, used, substitutions = self._prove_formula(
                            kb, antecedent, positive, negative, domain, depth + 1, ancestors | {marker}
                        )
                        if ok:
                            return True, [f"Формула {index}"] + used, list(match.items()) + substitutions
        return False, [], []

    def _universal_instances(self, formula, domain):
        if isinstance(formula, QuantifiedFormula) and formula.quantifier == Quantifier.UNIVERSAL:
            for value in domain:
                yield from self._universal_instances(
                    substitute_formula(formula.formula, {formula.variable: value}), domain
                )
        else:
            yield formula

    def _implications(self, formula):
        if isinstance(formula, Implication):
            yield formula
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                yield from self._implications(child)

    def _atomic_consequents(self, formula):
        if isinstance(formula, Atom):
            yield formula
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                yield from self._atomic_consequents(child)
