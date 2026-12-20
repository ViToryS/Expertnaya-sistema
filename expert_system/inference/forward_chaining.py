from dataclasses import dataclass
from typing import Protocol

from expert_system.inference.unification import unify_atoms, substitute_atom
from expert_system.domain.terms import Variable, FunctionTerm
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, formula_conclusions,
)


class InferenceStrategy(Protocol):
    def infer(self, knowledge_base):
        ...


@dataclass(frozen=True)
class DerivationStep:
    rule_id: str
    premises: tuple
    conclusion: object


@dataclass(frozen=True)
class InferenceResult:
    derived_facts: frozenset
    steps: tuple
    iterations: int


class ForwardChainingStrategy:
    """Forward chaining for Horn rules and supported compound formula axioms."""

    def __init__(self, max_iterations=1000):
        self.max_iterations = max_iterations

    def infer(self, knowledge_base):
        facts = {fact.atom for fact in knowledge_base.facts}
        negative_facts = explicit_negative_atoms(knowledge_base)
        domain = collect_constants(knowledge_base)
        steps = []
        iterations = 0

        for rule in knowledge_base.rules:
            bound = set()
            for premise in rule.premises:
                bound.update(self._variables(premise))
            required = self._variables(rule.conclusion)
            if not required.issubset(bound):
                raise ValueError(
                    f"В правиле {rule.rule_id} есть переменные заключения, не связанные посылками."
                )

        while iterations < self.max_iterations:
            iterations += 1
            additions = []
            for rule in knowledge_base.rules:
                matches = [(dict(), [])]
                for premise in rule.premises:
                    next_matches = []
                    for substitution, matched in matches:
                        for fact in tuple(facts):
                            result = unify_atoms(premise, fact, substitution)
                            if result is not None:
                                next_matches.append((result, matched + [fact]))
                    matches = next_matches
                    if not matches:
                        break
                for substitution, matched in matches:
                    conclusion = substitute_atom(rule.conclusion, substitution)
                    if conclusion not in facts:
                        additions.append((
                            conclusion,
                            DerivationStep(rule.rule_id, tuple(matched), conclusion),
                        ))

            new_facts = set()
            for atom, step in additions:
                if atom not in facts and atom not in new_facts:
                    new_facts.add(atom)
                    steps.append(step)

            formula_additions = formula_conclusions(
                knowledge_base, facts | new_facts, negative_facts, domain
            )
            for atom in formula_additions:
                if atom not in facts and atom not in new_facts:
                    new_facts.add(atom)
                    steps.append(DerivationStep(
                        "FORMULA", (), atom
                    ))

            if not new_facts:
                break
            facts.update(new_facts)

        return InferenceResult(frozenset(facts), tuple(steps), iterations)

    def _variables(self, atom):
        result = set()

        def visit(term):
            if isinstance(term, Variable):
                result.add(term)
            elif isinstance(term, FunctionTerm):
                for item in term.arguments:
                    visit(item)

        for term in atom.arguments:
            visit(term)
        return result
