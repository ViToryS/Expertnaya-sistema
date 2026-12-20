from dataclasses import dataclass, field
from expert_system.domain.formulas import Atom, Formula


@dataclass(frozen=True)
class Fact:
    atom: Atom
    source: str = "user"


@dataclass(frozen=True)
class InferenceRule:
    rule_id: str
    premises: tuple
    conclusion: Atom
    description: str = ""

    def __post_init__(self):
        if not self.rule_id or not self.premises:
            raise ValueError("У правила должен быть идентификатор и хотя бы одна посылка.")
        if not all(isinstance(item, Atom) for item in self.premises):
            raise TypeError("Посылки совместимого правила должны быть атомами.")
        if not isinstance(self.conclusion, Atom):
            raise TypeError("Заключение совместимого правила должно быть атомом.")


@dataclass
class KnowledgeBase:
    name: str
    facts: set = field(default_factory=set)
    rules: list = field(default_factory=list)
    description: str = ""
    formulas: list = field(default_factory=list)

    def all_formulas(self):
        return [fact.atom for fact in self.facts] + [rule_formula(rule) for rule in self.rules] + list(self.formulas)


def rule_formula(rule):
    from expert_system.domain.formulas import Conjunction, Implication
    premise = rule.premises[0] if len(rule.premises) == 1 else Conjunction(rule.premises)
    return Implication(premise, rule.conclusion)
