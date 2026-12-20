from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Implication, Quantifier, QuantifiedFormula,
)
from expert_system.domain.knowledge_base import Fact, KnowledgeBase
from expert_system.domain.terms import Constant, Variable
from expert_system.inference.forward_chaining import ForwardChainingStrategy
from expert_system.inference.backward_chaining import BackwardChainingStrategy
from expert_system.inference.formula_engine import evaluate_formula, collect_constants


def make_formula_kb(include_negative=True):
    person = Constant("person")
    x = Variable("x")
    programmer = Atom("Programmer", (person,))
    math = Atom("LikesMath", (person,))
    dislikes = Atom("DislikesAlgorithms", (person,))
    suitable = Atom("SuitableForAlgorithmicDevelopment", (person,))
    formula = QuantifiedFormula(
        Quantifier.UNIVERSAL, x,
        Implication(
            Conjunction((
                Atom("Programmer", (x,)),
                Atom("LikesMath", (x,)),
                Negation(Atom("DislikesAlgorithms", (x,))),
            )),
            Atom("SuitableForAlgorithmicDevelopment", (x,)),
        ),
    )
    formulas = [formula]
    if include_negative:
        formulas.append(Negation(dislikes))
    return KnowledgeBase("formula test", {Fact(programmer), Fact(math)}, formulas=formulas), suitable, dislikes


def test_forward_chaining_derives_from_universal_compound_formula():
    kb, suitable, _ = make_formula_kb()
    assert suitable in ForwardChainingStrategy().infer(kb).derived_facts


def test_missing_negative_fact_is_unknown_not_false():
    kb, suitable, _ = make_formula_kb(include_negative=False)
    positive = {fact.atom for fact in kb.facts}
    value = evaluate_formula(kb.formulas[0].formula, positive, set(), collect_constants(kb))
    assert value is None
    assert suitable not in ForwardChainingStrategy().infer(kb).derived_facts


def test_explicit_positive_dislike_blocks_negated_condition():
    kb, suitable, dislikes = make_formula_kb(include_negative=False)
    kb.facts.add(Fact(dislikes))
    assert suitable not in ForwardChainingStrategy().infer(kb).derived_facts


def test_backward_chaining_proves_compound_goal():
    kb, suitable, _ = make_formula_kb()
    assert BackwardChainingStrategy().prove(kb, suitable).proved


def test_backward_conjunction_uses_same_object_for_all_variables():
    x = Variable("x")
    a = Constant("a")
    b = Constant("b")
    kb = KnowledgeBase(
        "same-object test",
        {Fact(Atom("A", (a,))), Fact(Atom("B", (b,)))},
        formulas=[QuantifiedFormula(
            Quantifier.UNIVERSAL,
            x,
            Implication(
                Conjunction((Atom("A", (x,)), Atom("B", (x,)))),
                Atom("C", (x,)),
            ),
        )],
    )
    assert not BackwardChainingStrategy().prove(kb, Atom("C", (Variable("person"),))).proved


def test_empty_domain_does_not_make_universal_formula_true():
    x = Variable("x")
    formula = QuantifiedFormula(
        Quantifier.UNIVERSAL, x, Atom("ExistsSomething", (x,))
    )
    assert evaluate_formula(formula, set(), set(), ()) is None


def test_biconditional_can_produce_consequences_in_both_directions():
    a = Constant("a")
    x = Variable("x")
    kb = KnowledgeBase(
        "iff test",
        {Fact(Atom("A", (a,)))},
        formulas=[QuantifiedFormula(
            Quantifier.UNIVERSAL, x,
            __import__("expert_system.domain.formulas", fromlist=["Biconditional"]).Biconditional(
                Atom("A", (x,)), Atom("B", (x,))
            ),
        )],
    )
    assert Atom("B", (a,)) in ForwardChainingStrategy().infer(kb).derived_facts
