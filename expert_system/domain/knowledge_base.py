from dataclasses import dataclass, field
from expert_system.domain.formulas import Atom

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

@dataclass
class KnowledgeBase:
    name: str
    facts: set = field(default_factory=set)
    rules: list = field(default_factory=list)
    description: str = ""
