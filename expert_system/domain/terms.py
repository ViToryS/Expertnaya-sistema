from dataclasses import dataclass


class Term:
    pass


@dataclass(frozen=True)
class Variable(Term):
    name: str


@dataclass(frozen=True)
class Constant(Term):
    name: str


@dataclass(frozen=True)
class FunctionTerm(Term):
    name: str
    arguments: tuple = ()
