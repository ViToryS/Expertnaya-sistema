from expert_system.domain.formulas import Atom, Negation, Implication, Quantifier, QuantifiedFormula, Conjunction, Disjunction
from expert_system.domain.knowledge_base import Fact, InferenceRule, KnowledgeBase
from expert_system.domain.terms import Constant, Variable
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.inference.resolution import FirstOrderResolution
from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository


def test_forward_and_backward_horn():
    x = Variable("x")
    person = Constant("person")
    interest = Atom("Interest", (person,))
    technical = Atom("Technical", (person,))
    kb = KnowledgeBase("test", {Fact(interest)}, [InferenceRule("r1", (Atom("Interest", (x,)),), Atom("Technical", (x,)))])
    assert technical in ForwardChainingStrategy().infer(kb).derived_facts
    assert BackwardChainingStrategy().prove(kb, technical).proved


def test_resolution_modus_ponens():
    x = Variable("x")
    person = Constant("person")
    interest = Atom("Interest", (person,))
    technical = Atom("Technical", (person,))
    kb = KnowledgeBase("test", {Fact(interest)}, [InferenceRule("r1", (Atom("Interest", (x,)),), Atom("Technical", (x,)))])
    assert FirstOrderResolution().prove(kb, technical).proved


def test_resolution_negative_fact():
    a = Constant("a")
    p = Atom("P", (a,))
    kb = KnowledgeBase("test", formulas=[Negation(p)])
    assert FirstOrderResolution().prove(kb, Negation(p)).proved


def test_resolution_universal_quantifier():
    x = Variable("x")
    a = Constant("a")
    px = Atom("P", (x,))
    pa = Atom("P", (a,))
    kb = KnowledgeBase("test", formulas=[QuantifiedFormula(Quantifier.UNIVERSAL, x, px)])
    assert FirstOrderResolution().prove(kb, pa).proved


def test_resolution_existential_quantifier():
    x = Variable("x")
    px = Atom("P", (x,))
    exists_p = QuantifiedFormula(Quantifier.EXISTENTIAL, x, px)
    a = Constant("a")
    kb = KnowledgeBase("test", {Fact(Atom("P", (a,)))})
    assert FirstOrderResolution().prove(kb, exists_p).proved


def test_formula_json_roundtrip():
    repository = JsonKnowledgeBaseRepository()
    x = Variable("x")
    formula = QuantifiedFormula(Quantifier.UNIVERSAL, x, Implication(Atom("Human", (x,)), Atom("Mortal", (x,))))
    data = {"schema_version": 2, "name": "Тест", "formulas": [{"formula": repository.formula_to_dict(formula)}]}
    loaded = repository.load_data(data)
    assert loaded.formulas == [formula]


def test_resolution_disjunction_and_negation():
    a = Constant("a")
    p = Atom("P", (a,))
    q = Atom("Q", (a,))
    kb = KnowledgeBase("test", {Fact(p)}, formulas=[Disjunction((Negation(p), q))])
    assert FirstOrderResolution().prove(kb, q).proved


def test_resolution_skolemization():
    x = Variable("x")
    y = Variable("y")
    relation = Atom("Related", (x, y))
    formula = QuantifiedFormula(Quantifier.UNIVERSAL, x, QuantifiedFormula(Quantifier.EXISTENTIAL, y, relation))
    clauses = FirstOrderResolution().to_clauses(formula)
    assert len(clauses) == 1
    skolem_term = clauses[0][0].atom.arguments[1]
    from expert_system.domain.terms import FunctionTerm
    assert isinstance(skolem_term, FunctionTerm)
    assert skolem_term.name.startswith("skolem_")
    assert skolem_term.arguments == (Variable("x_1"),)


def test_formatting_separates_camel_case_and_underscores():
    from expert_system.inference.formatting import format_formula
    formula = Atom("Подходит_DataScience", (Constant("Пользователь_1"),))
    assert format_formula(formula) == "Подходит Data Science (Пользователь 1)"
