from dataclasses import dataclass, field

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    Quantifier, QuantifiedFormula,
)
from expert_system.inference.formula_engine import (
    collect_constants, explicit_negative_atoms, evaluate_formula,
)
from expert_system.inference.unification import (
    unify_atoms, substitute_formula,
)


@dataclass
class BackwardTraceNode:
    """One node in the goal-directed proof tree shown in the UI."""
    kind: str
    formula: object | None
    title: str
    detail: str = ""
    proved: bool | None = None
    formula_index: int | None = None
    children: list = field(default_factory=list)


@dataclass(frozen=True)
class BackwardProof:
    proved: bool
    goal: object
    rule_ids: tuple
    substitutions: tuple
    reason: str
    trace: BackwardTraceNode | None = None


class BackwardChainingStrategy:
    """Goal-directed proof using only the formula set and asserted facts."""

    def __init__(self, max_depth=100, max_branches=5000):
        self.max_depth = max_depth
        self.max_branches = max_branches
        self._branches = 0
        self._trace_root = None

    def prove(self, knowledge_base, goal):
        self._branches = 0
        self._trace_root = None
        domain = collect_constants(knowledge_base)
        negative = explicit_negative_atoms(knowledge_base, domain)
        positive = {fact.atom for fact in knowledge_base.facts}
        proved, used, substitutions = self._prove_formula(
            knowledge_base, goal, positive, negative, domain, 0, set()
        )
        if proved:
            reason = "Цель доказана из фактов и логических формул базы знаний."
        else:
            reason = "Цель не доказана: в базе недостаточно подтверждающих фактов."
        return BackwardProof(
            proved, goal, tuple(dict.fromkeys(used)), tuple(substitutions),
            reason, self._trace_root,
        )

    def _new_trace_node(self, formula, parent, kind=None, title=None,
                        detail="", formula_index=None):
        if kind is None:
            kind = "goal" if isinstance(formula, Atom) else "check"
        if title is None:
            title = ("ЦЕЛЬ ДОКАЗАТЕЛЬСТВА" if parent is None else "ПОДЦЕЛЬ") if kind == "goal" else "ПРОВЕРКА ФОРМУЛЫ"
        node = BackwardTraceNode(
            kind=kind, formula=formula, title=title, detail=detail,
            formula_index=formula_index,
        )
        if parent is not None:
            parent.children.append(node)
        elif self._trace_root is None:
            self._trace_root = node
        return node

    @staticmethod
    def _substitution_text(substitution):
        return ", ".join(
            f"{variable.name} = {value.name}"
            for variable, value in substitution.items()
        )

    def _prove_formula(self, kb, formula, positive, negative, domain,
                       depth, ancestors, trace_parent=None):
        node = self._new_trace_node(formula, trace_parent)
        if depth > self.max_depth:
            node.detail = "Превышена максимальная глубина поиска."
            node.proved = False
            return False, [], []
        if self._branches >= self.max_branches:
            node.detail = "Достигнут лимит проверяемых ветвей."
            node.proved = False
            return False, [], []
        self._branches += 1

        if isinstance(formula, Atom):
            return self._prove_atom(
                kb, formula, positive, negative, domain, depth, ancestors, node
            )
        if isinstance(formula, Negation):
            value = evaluate_formula(formula, positive, negative, domain)
            node.proved = value is True
            if isinstance(formula.formula, Atom) and formula.formula in negative:
                node.children.append(BackwardTraceNode(
                    "negative_fact", formula.formula, "ЯВНОЕ ОТРИЦАТЕЛЬНОЕ СВИДЕТЕЛЬСТВО",
                    "В базе явно задано отрицание этого атома.", value is True,
                ))
            else:
                node.detail = (
                    "Отрицание подтверждено текущими свидетельствами."
                    if value is True else
                    "Недостаточно явных свидетельств для подтверждения отрицания."
                )
            return value is True, [], []
        if isinstance(formula, Conjunction):
            used, substitutions = [], []
            for child in formula.formulas:
                ok, child_used, child_subs = self._prove_formula(
                    kb, child, positive, negative, domain, depth + 1,
                    ancestors, node,
                )
                used += child_used
                substitutions += child_subs
                if not ok:
                    node.proved = False
                    node.detail = "Конъюнкция не доказана: не подтверждена одна из посылок."
                    return False, used, substitutions
            node.proved = True
            node.detail = "Подтверждены все части конъюнкции."
            return True, used, substitutions
        if isinstance(formula, Disjunction):
            used_attempts, substitutions_attempts = [], []
            for child in formula.formulas:
                ok, used, substitutions = self._prove_formula(
                    kb, child, positive, negative, domain, depth + 1,
                    ancestors, node,
                )
                if ok:
                    node.proved = True
                    node.detail = "Дизъюнкция доказана через подтверждённую ветвь."
                    return True, used, substitutions
                used_attempts += used
                substitutions_attempts += substitutions
            node.proved = False
            node.detail = "Ни одна ветвь дизъюнкции не доказана."
            return False, used_attempts, substitutions_attempts
        if isinstance(formula, (Implication, Biconditional)):
            value = evaluate_formula(formula, positive, negative, domain)
            node.proved = value is True
            node.detail = (
                "Формула истинна при текущей оценке базы знаний."
                if value is True else
                "Формула не подтверждена текущей оценкой базы знаний."
            )
            return value is True, [], []
        if isinstance(formula, QuantifiedFormula):
            if not domain:
                node.proved = False
                node.detail = "Область объектов пуста."
                return False, [], []
            if formula.quantifier == Quantifier.UNIVERSAL:
                used, substitutions = [], []
                for value in domain:
                    instance = substitute_formula(
                        formula.formula, {formula.variable: value}
                    )
                    ok, child_used, child_subs = self._prove_formula(
                        kb, instance, positive, negative, domain, depth + 1,
                        ancestors, node,
                    )
                    used += child_used
                    substitutions += child_subs + [(formula.variable.name, value.name)]
                    if not ok:
                        node.proved = False
                        node.detail = "Не подтверждён один из экземпляров универсального квантора."
                        return False, used, substitutions
                node.proved = True
                node.detail = "Подтверждены все объекты конечной области."
                return True, used, substitutions
            for value in domain:
                instance = substitute_formula(
                    formula.formula, {formula.variable: value}
                )
                ok, used, substitutions = self._prove_formula(
                    kb, instance, positive, negative, domain, depth + 1,
                    ancestors, node,
                )
                if ok:
                    node.proved = True
                    node.detail = "Найден объект, подтверждающий существование."
                    return True, used, substitutions + [(formula.variable.name, value.name)]
            node.proved = False
            node.detail = "Не найден объект, подтверждающий существование."
            return False, [], []
        node.proved = False
        node.detail = "Неподдерживаемый тип формулы."
        return False, [], []

    def _prove_atom(self, kb, goal, positive, negative, domain, depth,
                    ancestors, trace_node):
        for fact in positive:
            match = unify_atoms(goal, fact)
            if match is not None:
                trace_node.proved = True
                trace_node.detail = "Цель непосредственно сопоставлена с исходным фактом."
                trace_node.children.append(BackwardTraceNode(
                    "fact", fact, "ИСХОДНЫЙ ФАКТ",
                    self._substitution_text(match) or "Совпадение без подстановки.",
                    True,
                ))
                return True, [], list(match.items())

        marker = repr(goal)
        if marker in ancestors:
            trace_node.proved = False
            trace_node.detail = "Обнаружен цикл: эта цель уже проверяется выше по ветви."
            return False, [], []

        matched_rule = False
        for index, axiom in enumerate(kb.formulas, 1):
            for instance in self._universal_instances(axiom, domain):
                for implication in self._implications(instance):
                    for consequent in self._atomic_consequents(implication.consequent):
                        match = unify_atoms(goal, consequent)
                        if match is None:
                            continue
                        matched_rule = True
                        antecedent = substitute_formula(implication.antecedent, match)
                        substitution_text = self._substitution_text(match)
                        rule_node = BackwardTraceNode(
                            "rule", implication,
                            f"ФОРМУЛА № {index}",
                            ("Унификация: " + substitution_text)
                            if substitution_text else "Заключение формулы совпало с целью.",
                            None, index,
                        )
                        trace_node.children.append(rule_node)
                        ok, used, substitutions = self._prove_formula(
                            kb, antecedent, positive, negative, domain,
                            depth + 1, ancestors | {marker}, rule_node,
                        )
                        rule_node.proved = ok
                        if ok:
                            rule_node.detail = (
                                (rule_node.detail + "\n" if rule_node.detail else "")
                                + "Посылка формулы доказана."
                            )
                            trace_node.proved = True
                            trace_node.detail = "Цель доказана через логическую формулу."
                            return (
                                True,
                                [f"Формула {index}"] + used,
                                list(match.items()) + substitutions,
                            )
                        rule_node.detail += "\nПосылка формулы не доказана."
        trace_node.proved = False
        trace_node.detail = (
            "Подходящие формулы найдены, но их посылки не доказаны."
            if matched_rule else
            "Нет исходного факта или формулы, заключение которой совпадает с целью."
        )
        return False, [], []

    def _universal_instances(self, formula, domain):
        if isinstance(formula, QuantifiedFormula) and formula.quantifier == Quantifier.UNIVERSAL:
            for value in domain:
                yield from self._universal_instances(
                    substitute_formula(formula.formula, {formula.variable: value}), domain
                )
        else:
            yield formula

    def _implications(self, formula):
        if isinstance(formula, Implication):
            yield formula
        elif isinstance(formula, Biconditional):
            yield Implication(formula.left, formula.right)
            yield Implication(formula.right, formula.left)
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                yield from self._implications(child)

    def _atomic_consequents(self, formula):
        if isinstance(formula, Atom):
            yield formula
        elif isinstance(formula, Conjunction):
            for child in formula.formulas:
                yield from self._atomic_consequents(child)
