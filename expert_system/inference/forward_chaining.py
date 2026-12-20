from dataclasses import dataclass
from typing import Protocol

from expert_system.domain.formulas import Atom
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, formula_conclusions,
)


class InferenceStrategy(Protocol):
    def infer(self, knowledge_base):
        ...


@dataclass(frozen=True)
class DerivationStep:
    formula_index: int
    formula: object
    conclusion: Atom


@dataclass(frozen=True)
class InferenceResult:
    derived_facts: frozenset
    steps: tuple
    iterations: int


class ForwardChainingStrategy:
    """Forward logical consequence generation from formulas (finite-domain fragment)."""

    def __init__(self, max_iterations=1000):
        self.max_iterations = max_iterations

    def infer(self, knowledge_base):
        facts = {fact.atom for fact in knowledge_base.facts}
        negative = explicit_negative_atoms(knowledge_base)
        domain = collect_constants(knowledge_base)
        steps = []

        for iteration in range(1, self.max_iterations + 1):
            additions = formula_conclusions(knowledge_base, facts, negative, domain)
            new_facts = additions - facts
            if not new_facts:
                return InferenceResult(frozenset(facts), tuple(steps), iteration)
            for atom in sorted(new_facts, key=repr):
                source = next(
                    (index for index, formula in enumerate(knowledge_base.formulas, 1)
                     if formula_conclusions_for_one(formula, facts | new_facts, negative, domain, atom)),
                    0,
                )
                formula = knowledge_base.formulas[source - 1] if source else None
                steps.append(DerivationStep(source, formula, atom))
            facts.update(new_facts)

        raise RuntimeError("Прямой вывод превысил ограничение итераций; возможна бесконечная область термов.")


def formula_conclusions_for_one(formula, positive, negative, domain, target):
    from expert_system.domain.knowledge_base import KnowledgeBase
    from expert_system.inference.formula_engine import formula_conclusions
    temporary = KnowledgeBase("temporary", formulas=[formula])
    return target in formula_conclusions(temporary, positive, negative, domain)
