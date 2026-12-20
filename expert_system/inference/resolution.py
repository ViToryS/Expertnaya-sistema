from dataclasses import dataclass
from itertools import product
from expert_system.domain.formulas import Atom, Negation, Conjunction, Disjunction, Implication, Biconditional, Quantifier, QuantifiedFormula
from expert_system.domain.terms import Variable, Constant, FunctionTerm
from expert_system.inference.unification import unify_atoms, substitute_atom


@dataclass(frozen=True)
class Literal:
    positive: bool
    atom: Atom


@dataclass(frozen=True)
class ResolutionResult:
    proved: bool
    clauses: tuple
    steps: tuple
    reason: str


class FirstOrderResolution:
    def __init__(self, max_steps=5000, max_clauses=10000):
        self.max_steps = max_steps
        self.max_clauses = max_clauses
        self._counter = 0

    def prove(self, knowledge_base, goal):
        formulas = knowledge_base.all_formulas() + [Negation(goal)]
        clauses = []
        for formula in formulas:
            clauses.extend(self.to_clauses(formula))
        return self.resolve(clauses)

    def to_clauses(self, formula):
        self._counter = 0
        formula = self._eliminate_connectives(formula)
        formula = self._to_nnf(formula)
        formula = self._standardize_bound_variables(formula)
        formula = self._skolemize(formula, ())
        formula = self._drop_universal(formula)
        return self._cnf(formula)

    def _eliminate_connectives(self, formula):
        if isinstance(formula, Atom):
            return formula
        if isinstance(formula, Negation):
            return Negation(self._eliminate_connectives(formula.formula))
        if isinstance(formula, Conjunction):
            return Conjunction(tuple(self._eliminate_connectives(x) for x in formula.formulas))
        if isinstance(formula, Disjunction):
            return Disjunction(tuple(self._eliminate_connectives(x) for x in formula.formulas))
        if isinstance(formula, Implication):
            return Disjunction((Negation(self._eliminate_connectives(formula.antecedent)), self._eliminate_connectives(formula.consequent)))
        if isinstance(formula, Biconditional):
            left = self._eliminate_connectives(formula.left)
            right = self._eliminate_connectives(formula.right)
            return Conjunction((Disjunction((Negation(left), right)), Disjunction((Negation(right), left))))
        if isinstance(formula, QuantifiedFormula):
            return QuantifiedFormula(formula.quantifier, formula.variable, self._eliminate_connectives(formula.formula))
        raise TypeError(f"Неизвестный тип формулы: {type(formula).__name__}")

    def _to_nnf(self, formula, negative=False):
        if isinstance(formula, Atom):
            return Negation(formula) if negative else formula
        if isinstance(formula, Negation):
            return self._to_nnf(formula.formula, not negative)
        if isinstance(formula, QuantifiedFormula):
            quantifier = formula.quantifier
            if negative:
                quantifier = Quantifier.EXISTENTIAL if quantifier == Quantifier.UNIVERSAL else Quantifier.UNIVERSAL
            return QuantifiedFormula(quantifier, formula.variable, self._to_nnf(formula.formula, negative))
        if isinstance(formula, Conjunction):
            cls = Disjunction if negative else Conjunction
            return cls(tuple(self._to_nnf(x, negative) for x in formula.formulas))
        if isinstance(formula, Disjunction):
            cls = Conjunction if negative else Disjunction
            return cls(tuple(self._to_nnf(x, negative) for x in formula.formulas))
        raise TypeError(f"Формула не приведена к форме без импликаций: {type(formula).__name__}")

    def _replace_variable(self, formula, old, new):
        from expert_system.inference.unification import substitute_formula
        return substitute_formula(formula, {old: new})

    def _standardize_bound_variables(self, formula):
        if isinstance(formula, QuantifiedFormula):
            self._counter += 1
            new_variable = Variable(f"{formula.variable.name}_{self._counter}")
            inner = self._replace_variable(formula.formula, formula.variable, new_variable)
            return QuantifiedFormula(formula.quantifier, new_variable, self._standardize_bound_variables(inner))
        if isinstance(formula, Conjunction):
            return Conjunction(tuple(self._standardize_bound_variables(x) for x in formula.formulas))
        if isinstance(formula, Disjunction):
            return Disjunction(tuple(self._standardize_bound_variables(x) for x in formula.formulas))
        if isinstance(formula, Negation):
            return Negation(self._standardize_bound_variables(formula.formula))
        return formula

    def _skolemize(self, formula, universal_variables):
        if isinstance(formula, QuantifiedFormula):
            if formula.quantifier == Quantifier.UNIVERSAL:
                return self._skolemize(formula.formula, universal_variables + (formula.variable,))
            self._counter += 1
            name = f"skolem_{self._counter}"
            replacement = FunctionTerm(name, tuple(universal_variables)) if universal_variables else Constant(name)
            inner = self._replace_variable(formula.formula, formula.variable, replacement)
            return self._skolemize(inner, universal_variables)
        if isinstance(formula, Conjunction):
            return Conjunction(tuple(self._skolemize(x, universal_variables) for x in formula.formulas))
        if isinstance(formula, Disjunction):
            return Disjunction(tuple(self._skolemize(x, universal_variables) for x in formula.formulas))
        if isinstance(formula, Negation):
            return Negation(self._skolemize(formula.formula, universal_variables))
        return formula

    def _drop_universal(self, formula):
        if isinstance(formula, QuantifiedFormula):
            return self._drop_universal(formula.formula)
        if isinstance(formula, Conjunction):
            return Conjunction(tuple(self._drop_universal(x) for x in formula.formulas))
        if isinstance(formula, Disjunction):
            return Disjunction(tuple(self._drop_universal(x) for x in formula.formulas))
        return formula

    def _cnf(self, formula):
        if isinstance(formula, Atom):
            return [(Literal(True, formula),)]
        if isinstance(formula, Negation) and isinstance(formula.formula, Atom):
            return [(Literal(False, formula.formula),)]
        if isinstance(formula, Conjunction):
            result = []
            for item in formula.formulas:
                result.extend(self._cnf(item))
            return result
        if isinstance(formula, Disjunction):
            result = [()]
            for item in formula.formulas:
                item_clauses = self._cnf(item)
                result = [left + right for left, right in product(result, item_clauses)]
            return result
        raise ValueError("Не удалось преобразовать формулу в КНФ.")

    def resolve(self, initial_clauses):
        clauses = []
        known = set()
        for clause in initial_clauses:
            normalized = self._normalize_clause(clause)
            if normalized is None:
                continue
            for factored in self._factor(normalized):
                key = self._clause_key(factored)
                if key not in known:
                    known.add(key)
                    clauses.append(factored)
        steps = []
        if () in clauses:
            return ResolutionResult(True, tuple(clauses), (), "Получена пустая резольвента.")
        index = 0
        while index < len(clauses) and len(steps) < self.max_steps and len(clauses) < self.max_clauses:
            current = clauses[index]
            for other_index in range(index):
                other = clauses[other_index]
                for resolvent in self._resolve_pair(current, other):
                    normalized = self._normalize_clause(resolvent)
                    if normalized is None:
                        continue
                    steps.append((current, other, normalized))
                    if not normalized:
                        return ResolutionResult(True, tuple(clauses + [normalized]), tuple(steps), "Получена пустая резольвента.")
                    for factored in self._factor(normalized):
                        key = self._clause_key(factored)
                        if key not in known:
                            known.add(key)
                            clauses.append(factored)
                            if len(clauses) >= self.max_clauses:
                                break
                if len(clauses) >= self.max_clauses:
                    break
            index += 1
        reason = "Достигнут лимит вывода." if len(steps) >= self.max_steps or len(clauses) >= self.max_clauses else "Новых резольвент больше не получено."
        return ResolutionResult(False, tuple(clauses), tuple(steps), reason)


    def _factor(self, clause):
        pending = [clause]
        results = []
        seen = set()
        while pending and len(results) + len(pending) < 1000:
            current = pending.pop()
            key = self._clause_key(current)
            if key in seen:
                continue
            seen.add(key)
            results.append(current)
            for i, first in enumerate(current):
                for j in range(i + 1, len(current)):
                    second = current[j]
                    if first.positive != second.positive:
                        continue
                    substitution = unify_atoms(first.atom, second.atom)
                    if substitution is None:
                        continue
                    merged = tuple(Literal(item.positive, substitute_atom(item.atom, substitution)) for index, item in enumerate(current) if index != j)
                    normalized = self._normalize_clause(merged)
                    if normalized is not None and self._clause_key(normalized) not in seen:
                        pending.append(normalized)
        return results

    def _resolve_pair(self, first, second):
        first = self._rename_clause(first, "a")
        second = self._rename_clause(second, "b")
        for i, left in enumerate(first):
            for j, right in enumerate(second):
                if left.positive == right.positive:
                    continue
                substitution = unify_atoms(left.atom, right.atom)
                if substitution is None:
                    continue
                remainder = first[:i] + first[i + 1:] + second[:j] + second[j + 1:]
                yield tuple(Literal(item.positive, substitute_atom(item.atom, substitution)) for item in remainder)

    def _rename_clause(self, clause, suffix):
        mapping = {}
        for literal in clause:
            for variable in self._variables(literal.atom):
                mapping.setdefault(variable, Variable(f"{variable.name}_{suffix}_{self._counter}"))
        return tuple(Literal(item.positive, substitute_atom(item.atom, mapping)) for item in clause)

    def _variables(self, atom):
        result = set()
        def visit(term):
            if isinstance(term, Variable):
                result.add(term)
            elif isinstance(term, FunctionTerm):
                for argument in term.arguments:
                    visit(argument)
        for argument in atom.arguments:
            visit(argument)
        return result

    def _normalize_clause(self, clause):
        unique = {}
        for literal in clause:
            key = (literal.positive, literal.atom)
            opposite = (not literal.positive, literal.atom)
            if opposite in unique:
                return None
            unique[key] = literal
        return tuple(unique.values())

    def _clause_key(self, clause):
        return frozenset((item.positive, repr(item.atom)) for item in clause)
