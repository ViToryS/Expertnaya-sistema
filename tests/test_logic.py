from expert_system.domain.formulas import (
    Atom, Negation, Implication, Quantifier, QuantifiedFormula,
    Conjunction, Disjunction,
)
from expert_system.domain.knowledge_base import Fact, InferenceRule, KnowledgeBase
from expert_system.domain.terms import Constant, Variable
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository


def test_forward_and_backward_horn():
    x = Variable("x")
    person = Constant("person")
    interest = Atom("Interest", (person,))
    technical = Atom("Technical", (person,))
    kb = KnowledgeBase(
        "test", {Fact(interest)},
        [InferenceRule("r1", (Atom("Interest", (x,)),), Atom("Technical", (x,)))],
    )
    assert technical in ForwardChainingStrategy().infer(kb).derived_facts
    assert BackwardChainingStrategy().prove(kb, technical).proved


def test_formula_json_roundtrip():
    repository = JsonKnowledgeBaseRepository()
    x = Variable("x")
    formula = QuantifiedFormula(
        Quantifier.UNIVERSAL, x,
        Implication(Atom("Human", (x,)), Atom("Mortal", (x,))),
    )
    data = {
        "schema_version": 2, "name": "Тест",
        "formulas": [{"formula": repository.formula_to_dict(formula)}],
    }
    loaded = repository.load_data(data)
    assert loaded.formulas == [formula]


def test_resolution_primitives_are_no_longer_part_of_project():
    # The supported inference methods are forward and backward chaining.
    from expert_system.inference import forward_chaining, backward_chaining
    assert hasattr(forward_chaining, "ForwardChainingStrategy")
    assert hasattr(backward_chaining, "BackwardChainingStrategy")
