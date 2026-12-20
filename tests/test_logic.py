from expert_system.domain.formulas import Atom, Implication, Quantifier, QuantifiedFormula, Conjunction
from expert_system.domain.knowledge_base import Fact, KnowledgeBase
from expert_system.domain.terms import Constant, Variable
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository


def test_forward_and_backward_use_only_formulas():
    person = Constant("person")
    x = Variable("x")
    interest = Atom("Interest", (person,))
    technical = Atom("Technical", (person,))
    axiom = QuantifiedFormula(
        Quantifier.UNIVERSAL, x,
        Implication(Atom("Interest", (x,)), Atom("Technical", (x,)))
    )
    kb = KnowledgeBase("test", {Fact(interest)}, formulas=[axiom])
    assert technical in ForwardChainingStrategy().infer(kb).derived_facts
    assert BackwardChainingStrategy().prove(kb, technical).proved
    assert not hasattr(kb, "rules")


def test_legacy_productions_are_migrated_to_formulas():
    repository = JsonKnowledgeBaseRepository()
    data = {
        "schema_version": 2,
        "name": "legacy",
        "facts": [],
        "rules": [{
            "id": "r1",
            "premises": [{"predicate": "Interest", "arguments": [{"kind": "variable", "name": "x"}]}],
            "conclusion": {"predicate": "Technical", "arguments": [{"kind": "variable", "name": "x"}]}
        }]
    }
    kb = repository.load_data(data)
    assert len(kb.formulas) == 1
    assert isinstance(kb.formulas[0], QuantifiedFormula)
    assert not hasattr(kb, "rules")


def test_formula_json_roundtrip():
    repository = JsonKnowledgeBaseRepository()
    x = Variable("x")
    formula = QuantifiedFormula(
        Quantifier.UNIVERSAL, x,
        Implication(Atom("Human", (x,)), Atom("Mortal", (x,))),
    )
    data = {
        "schema_version": 3, "name": "Тест",
        "formulas": [{"formula": repository.formula_to_dict(formula)}],
    }
    loaded = repository.load_data(data)
    assert loaded.formulas == [formula]
