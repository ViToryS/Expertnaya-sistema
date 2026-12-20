from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Implication, Biconditional, Quantifier, QuantifiedFormula,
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
            Biconditional(
                Atom("A", (x,)), Atom("B", (x,))
            ),
        )],
    )
    assert Atom("B", (a,)) in ForwardChainingStrategy().infer(kb).derived_facts



def test_forward_trace_records_exact_premises_and_chained_derivations():
    person = Constant("person")
    a = Atom("A", (person,))
    b = Atom("B", (person,))
    c = Atom("C", (person,))
    x = Variable("x")
    kb = KnowledgeBase(
        "proof trace",
        {Fact(a)},
        formulas=[
            QuantifiedFormula(
                Quantifier.UNIVERSAL, x,
                Implication(Atom("A", (x,)), Atom("B", (x,))),
            ),
            QuantifiedFormula(
                Quantifier.UNIVERSAL, x,
                Implication(Atom("B", (x,)), Atom("C", (x,))),
            ),
        ],
    )

    result = ForwardChainingStrategy().infer(kb)

    assert [step.conclusion for step in result.steps] == [b, c]
    assert result.steps[0].formula_index == 1
    assert result.steps[0].premises[0].atom == a
    assert result.steps[0].premises[0].negative is False
    assert result.steps[0].iteration == 1
    assert result.steps[1].formula_index == 2
    assert result.steps[1].premises[0].atom == b
    assert result.steps[1].iteration == 2
    assert result.steps[1].grounded_formula.antecedent == b


def test_forward_trace_keeps_all_conjunctive_premises_and_negative_evidence():
    kb, suitable, dislikes = make_formula_kb()
    result = ForwardChainingStrategy().infer(kb)

    step = next(item for item in result.steps if item.conclusion == suitable)
    assert {item.atom for item in step.premises} == {
        Atom("Programmer", (Constant("person"),)),
        Atom("LikesMath", (Constant("person"),)),
        dislikes,
    }
    negative = next(item for item in step.premises if item.negative)
    assert negative.atom == dislikes
    assert negative.source_formula_index == 2
