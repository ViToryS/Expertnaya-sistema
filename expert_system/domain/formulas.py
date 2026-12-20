from dataclasses import dataclass
from enum import Enum
from expert_system.domain.terms import Variable


class Formula:
    pass


@dataclass(frozen=True)
class Atom(Formula):
    predicate: str
    arguments: tuple = ()


@dataclass(frozen=True)
class Negation(Formula):
    formula: Formula


@dataclass(frozen=True)
class Conjunction(Formula):
    formulas: tuple


@dataclass(frozen=True)
class Disjunction(Formula):
    formulas: tuple


@dataclass(frozen=True)
class Implication(Formula):
    antecedent: Formula
    consequent: Formula


@dataclass(frozen=True)
class Biconditional(Formula):
    left: Formula
    right: Formula


class Quantifier(str, Enum):
    UNIVERSAL = "forall"
    EXISTENTIAL = "exists"


@dataclass(frozen=True)
class QuantifiedFormula(Formula):
    quantifier: Quantifier
    variable: Variable
    formula: Formula
