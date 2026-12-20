from expert_system.domain.formulas import Atom
from expert_system.domain.terms import Constant, FunctionTerm, Variable

def resolve(term, substitution):
    while isinstance(term, Variable) and term in substitution:
        term = substitution[term]
    if isinstance(term, FunctionTerm):
        return FunctionTerm(term.name, tuple(resolve(x, substitution) for x in term.arguments))
    return term

def occurs(variable, term, substitution):
    term = resolve(term, substitution)
    if term == variable:
        return True
    if isinstance(term, FunctionTerm):
        return any(occurs(variable, x, substitution) for x in term.arguments)
    return False

def unify_terms(left, right, substitution=None):
    result = dict(substitution or {})
    left, right = resolve(left, result), resolve(right, result)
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
        for a, b in zip(left.arguments, right.arguments):
            result = unify_terms(a, b, result)
            if result is None:
                return None
        return result
    return None

def unify_atoms(left, right, substitution=None):
    if left.predicate != right.predicate or len(left.arguments) != len(right.arguments):
        return None
    result = dict(substitution or {})
    for a, b in zip(left.arguments, right.arguments):
        result = unify_terms(a, b, result)
        if result is None:
            return None
    return result

def substitute_atom(atom, substitution):
    return Atom(atom.predicate, tuple(resolve(x, substitution) for x in atom.arguments))
