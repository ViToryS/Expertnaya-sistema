from dataclasses import dataclass, field

from expert_system.domain.formulas import Atom, Formula


@dataclass(frozen=True)
class Fact:
    """An asserted ground atomic formula."""
    atom: Atom
    source: str = "user"


@dataclass
class KnowledgeBase:
    """A first-order knowledge base: ground facts and logical formulas only."""
    name: str
    facts: set = field(default_factory=set)
    description: str = ""
    formulas: list[Formula] = field(default_factory=list)
    constants: set = field(default_factory=set)

    def all_formulas(self):
        return [fact.atom for fact in self.facts] + list(self.formulas)
