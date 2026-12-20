from dataclasses import dataclass
from expert_system.inference.unification import unify_atoms, substitute_atom
from expert_system.domain.terms import Variable, FunctionTerm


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
        proof = self._prove_goal(knowledge_base, goal, {}, (), 0, set())
        if proof is None:
            reason = "Доказательство не найдено в пределах заданных ограничений."
            return BackwardProof(False, goal, (), (), reason)
        rule_ids, substitutions = proof
        return BackwardProof(True, goal, rule_ids, substitutions, "Цель доказана обратным выводом.")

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
                result = self._prove_goal(kb, premise, current_substitution, collected_rules, depth + 1, ancestors | {current_goal})
                if result is None:
                    success = False
                    break
                collected_rules, premise_substitutions = result
                collected_substitutions += premise_substitutions
                if premise_substitutions:
                    current_substitution = premise_substitutions[-1]
            if success:
                return collected_rules, collected_substitutions + (current_substitution,)
        return None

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
            from expert_system.domain.formulas import Atom
            return Atom(atom.predicate, tuple(term(item) for item in atom.arguments))
        return InferenceRule(rule.rule_id, tuple(fresh(item) for item in rule.premises), fresh(rule.conclusion), rule.description)
