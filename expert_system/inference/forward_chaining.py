from dataclasses import dataclass
from expert_system.inference.unification import unify_atoms, substitute_atom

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
    def __init__(self, max_iterations=1000):
        self.max_iterations = max_iterations

    def infer(self, knowledge_base):
        facts = {fact.atom for fact in knowledge_base.facts}
        steps = []
        iterations = 0
        while iterations < self.max_iterations:
            iterations += 1
            additions = []
            for rule in knowledge_base.rules:
                matches = [(dict(), [])]
                for premise in rule.premises:
                    next_matches = []
                    for substitution, matched in matches:
                        for fact in facts:
                            result = unify_atoms(premise, fact, substitution)
                            if result is not None:
                                next_matches.append((result, matched + [fact]))
                    matches = next_matches
                    if not matches:
                        break
                for substitution, matched in matches:
                    conclusion = substitute_atom(rule.conclusion, substitution)
                    if conclusion not in facts:
                        additions.append((conclusion, DerivationStep(rule.rule_id, tuple(matched), conclusion)))
            if not additions:
                break
            for atom, step in additions:
                if atom not in facts:
                    facts.add(atom)
                    steps.append(step)
        return InferenceResult(frozenset(facts), tuple(steps), iterations)
