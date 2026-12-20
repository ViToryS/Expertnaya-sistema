from dataclasses import dataclass

from expert_system.inference.unification import unify_atoms, substitute_atom, substitute_formula
from expert_system.domain.terms import Variable, FunctionTerm
from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    QuantifiedFormula,
)
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, evaluate_formula,
)


@dataclass(frozen=True)
class BackwardProof:
    proved: bool
    goal: object
    rule_ids: tuple
    substitutions: tuple
    reason: str


class BackwardChainingStrategy:
    def __init__(self, max_depth=100, max_branches=5000):
        self.max_depth = max_depth
        self.max_branches = max_branches
        self._branches = 0

    def prove(self, knowledge_base, goal):
        self._branches = 0
        if isinstance(goal, Atom):
            proof = self._prove_goal(knowledge_base, goal, {}, (), 0, set())
            if proof is None:
                return BackwardProof(
                    False, goal, (), (),
                    "Доказательство не найдено в пределах заданных ограничений.",
                )
            rule_ids, substitutions = proof
            return BackwardProof(
                True, goal, rule_ids, substitutions,
                "Цель доказана обратным выводом.",
            )

        positive = {fact.atom for fact in knowledge_base.facts}
        domain = collect_constants(knowledge_base)
        negative = explicit_negative_atoms(knowledge_base, domain)
        rule_ids = []
        grounded_goal = self._ground_quantifiers(goal, domain)
        for atom in self._atoms(grounded_goal):
            proof = self._prove_goal(knowledge_base, atom, {}, (), 0, set())
            if proof is not None:
                rule_ids.extend(proof[0])
                positive.add(atom)
        value = evaluate_formula(grounded_goal, positive, negative, domain)
        if value is True:
            return BackwardProof(
                True, goal, tuple(dict.fromkeys(rule_ids)), (),
                "Составная цель доказана обратной проверкой её атомарных подцелей.",
            )
        if value is False:
            reason = "Составная цель опровергнута явными отрицательными фактами."
        else:
            reason = "Цель не доказана: для её оценки не хватает фактов."
        return BackwardProof(False, goal, tuple(dict.fromkeys(rule_ids)), (), reason)

    def _ground_quantifiers(self, formula, domain):
        if isinstance(formula, QuantifiedFormula):
            instances = [
                self._ground_quantifiers(
                    substitute_formula(formula.formula, {formula.variable: value}), domain
                )
                for value in domain
            ]
            if formula.quantifier.value == "forall":
                return Conjunction(tuple(instances))
            return Disjunction(tuple(instances))
        if isinstance(formula, Negation):
            return Negation(self._ground_quantifiers(formula.formula, domain))
        if isinstance(formula, Conjunction):
            return Conjunction(tuple(self._ground_quantifiers(item, domain) for item in formula.formulas))
        if isinstance(formula, Disjunction):
            return Disjunction(tuple(self._ground_quantifiers(item, domain) for item in formula.formulas))
        if isinstance(formula, Implication):
            return Implication(
                self._ground_quantifiers(formula.antecedent, domain),
                self._ground_quantifiers(formula.consequent, domain),
            )
        if isinstance(formula, Biconditional):
            return Biconditional(
                self._ground_quantifiers(formula.left, domain),
                self._ground_quantifiers(formula.right, domain),
            )
        return formula

    def _atoms(self, formula):
        if isinstance(formula, Atom):
            return (formula,)
        if isinstance(formula, Negation):
            return self._atoms(formula.formula)
        if isinstance(formula, (Conjunction, Disjunction)):
            return tuple(atom for child in formula.formulas for atom in self._atoms(child))
        if isinstance(formula, Implication):
            return self._atoms(formula.antecedent) + self._atoms(formula.consequent)
        if isinstance(formula, Biconditional):
            return self._atoms(formula.left) + self._atoms(formula.right)
        if isinstance(formula, QuantifiedFormula):
            return self._atoms(formula.formula)
        return ()

    def _prove_goal(self, kb, goal, substitution, used_rules, depth, ancestors):
        if depth > self.max_depth or self._branches >= self.max_branches:
            return None
        self._branches += 1
        current_goal = substitute_atom(goal, substitution)
        if current_goal in ancestors:
            return None

        for fact in kb.facts:
            match = unify_atoms(current_goal, fact.atom, substitution)
            if match is not None:
                return used_rules, (match,)

        for rule in kb.rules:
            fresh_rule = self._fresh_rule(rule, depth, self._branches)
            match = unify_atoms(current_goal, fresh_rule.conclusion, substitution)
            if match is None:
                continue
            current_substitution = match
            collected_rules = used_rules + (rule.rule_id,)
            collected_substitutions = ()
            success = True
            for premise in fresh_rule.premises:
                result = self._prove_goal(
                    kb, premise, current_substitution, collected_rules,
                    depth + 1, ancestors | {current_goal},
                )
                if result is None:
                    success = False
                    break
                collected_rules, premise_substitutions = result
                collected_substitutions += premise_substitutions
                if premise_substitutions:
                    current_substitution = premise_substitutions[-1]
            if success:
                return collected_rules, collected_substitutions + (current_substitution,)
        formula_proof = self._prove_formula_implications(
            kb, current_goal, substitution, used_rules, depth, ancestors | {current_goal}
        )
        if formula_proof is not None:
            return formula_proof
        return None

    def _prove_formula_implications(self, kb, goal, substitution, used_rules, depth, ancestors):
        domain = collect_constants(kb)

        def expand(formula):
            if isinstance(formula, QuantifiedFormula):
                if formula.quantifier.value == "forall":
                    for value in domain:
                        yield from expand(substitute_formula(
                            formula.formula, {formula.variable: value}
                        ))
                return
            if isinstance(formula, Conjunction):
                for child in formula.formulas:
                    yield from expand(child)
                return
            if isinstance(formula, Implication):
                yield formula

        def consequent_atoms(formula):
            if isinstance(formula, Atom):
                return (formula,)
            if isinstance(formula, Conjunction):
                return tuple(atom for child in formula.formulas for atom in consequent_atoms(child))
            return ()

        for axiom in kb.formulas:
            for implication in expand(axiom):
                for conclusion in consequent_atoms(implication.consequent):
                    match = unify_atoms(goal, conclusion, substitution)
                    if match is None:
                        continue
                    antecedent = substitute_formula(implication.antecedent, match)
                    if self._prove_formula_condition(kb, antecedent, depth + 1, ancestors):
                        return used_rules + ("FORMULA",), (match,)
        return None

    def _prove_formula_condition(self, kb, formula, depth, ancestors):
        if depth > self.max_depth:
            return False
        if isinstance(formula, Atom):
            return self._prove_goal(kb, formula, {}, (), depth, ancestors) is not None
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            negative = explicit_negative_atoms(kb, collect_constants(kb))
            return formula.formula in negative
        if isinstance(formula, Conjunction):
            return all(
                self._prove_formula_condition(kb, child, depth + 1, ancestors)
                for child in formula.formulas
            )
        if isinstance(formula, Disjunction):
            return any(
                self._prove_formula_condition(kb, child, depth + 1, ancestors)
                for child in formula.formulas
            )
        if isinstance(formula, Implication):
            value = evaluate_formula(
                formula, {fact.atom for fact in kb.facts},
                explicit_negative_atoms(kb, collect_constants(kb)), collect_constants(kb)
            )
            return value is True
        return False

    def _fresh_rule(self, rule, depth, branch):
        from expert_system.domain.knowledge_base import InferenceRule
        mapping = {}

        def fresh(atom):
            def term(value):
                if isinstance(value, Variable):
                    mapping.setdefault(value, Variable(f"{value.name}_{depth}_{branch}"))
                    return mapping[value]
                if isinstance(value, FunctionTerm):
                    return FunctionTerm(value.name, tuple(term(item) for item in value.arguments))
                return value
            return Atom(atom.predicate, tuple(term(item) for item in atom.arguments))

        return InferenceRule(
            rule.rule_id,
            tuple(fresh(item) for item in rule.premises),
            fresh(rule.conclusion),
            rule.description,
        )
