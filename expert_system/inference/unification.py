from expert_system.domain.formulas import Atom
from expert_system.domain.terms import Constant, FunctionTerm, Variable


def resolve(term, substitution):
    while isinstance(term, Variable) and term in substitution:
        term = substitution[term]
    if isinstance(term, FunctionTerm):
        return FunctionTerm(term.name, tuple(resolve(item, substitution) for item in term.arguments))
    return term


def occurs(variable, term, substitution):
    term = resolve(term, substitution)
    if term == variable:
        return True
    return isinstance(term, FunctionTerm) and any(occurs(variable, item, substitution) for item in term.arguments)


def unify_terms(left, right, substitution=None):
    result = dict(substitution or {})
    left = resolve(left, result)
    right = resolve(right, result)
    if left == right:
        return result
    if isinstance(left, Variable):
        if occurs(left, right, result):
            return None
        result[left] = right
        return result
    if isinstance(right, Variable):
        if occurs(right, left, result):
            return None
        result[right] = left
        return result
    if isinstance(left, Constant) and isinstance(right, Constant):
        return None
    if isinstance(left, FunctionTerm) and isinstance(right, FunctionTerm):
        if left.name != right.name or len(left.arguments) != len(right.arguments):
            return None
        for first, second in zip(left.arguments, right.arguments):
            result = unify_terms(first, second, result)
            if result is None:
                return None
        return result
    return None


def unify_atoms(left, right, substitution=None):
    if left.predicate != right.predicate or len(left.arguments) != len(right.arguments):
        return None
    result = dict(substitution or {})
    for first, second in zip(left.arguments, right.arguments):
        result = unify_terms(first, second, result)
        if result is None:
            return None
    return result


def substitute_term(term, substitution):
    return resolve(term, substitution)


def substitute_atom(atom, substitution):
    return Atom(atom.predicate, tuple(resolve(item, substitution) for item in atom.arguments))


def substitute_formula(formula, substitution):
    from expert_system.domain.formulas import Atom, Negation, Conjunction, Disjunction, Implication, Biconditional, QuantifiedFormula
    if isinstance(formula, Atom):
        return substitute_atom(formula, substitution)
    if isinstance(formula, Negation):
        return Negation(substitute_formula(formula.formula, substitution))
    if isinstance(formula, Conjunction):
        return Conjunction(tuple(substitute_formula(item, substitution) for item in formula.formulas))
    if isinstance(formula, Disjunction):
        return Disjunction(tuple(substitute_formula(item, substitution) for item in formula.formulas))
    if isinstance(formula, Implication):
        return Implication(substitute_formula(formula.antecedent, substitution), substitute_formula(formula.consequent, substitution))
    if isinstance(formula, Biconditional):
        return Biconditional(substitute_formula(formula.left, substitution), substitute_formula(formula.right, substitution))
    if isinstance(formula, QuantifiedFormula):
        filtered = {key: value for key, value in substitution.items() if key != formula.variable}
        return QuantifiedFormula(formula.quantifier, formula.variable, substitute_formula(formula.formula, filtered))
    raise TypeError(f"Неизвестная формула: {type(formula).__name__}")
