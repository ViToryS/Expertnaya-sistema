import json
from pathlib import Path

from expert_system.domain.formulas import (
    Atom, Negation, Conjunction, Disjunction, Implication, Biconditional,
    Quantifier, QuantifiedFormula,
)
from expert_system.domain.knowledge_base import Fact, KnowledgeBase
from expert_system.domain.terms import (
    Constant, FunctionTerm, Variable, DEFAULT_USER_CONSTANT,
)


class JsonKnowledgeBaseRepository:
    """JSON persistence. Legacy productions are migrated to FOL formulas on load."""

    def load(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return self.load_data(data)

    def load_from_data(self, data):
        return self.load_data(data)

    def load_data(self, data):
        if data.get("schema_version") not in (1, 2, 3) or not data.get("name"):
            raise ValueError("Неверная версия формата или отсутствует название базы.")

        facts = {
            Fact(self.atom_from_dict(item["atom"]), item.get("source", "user"))
            for item in data.get("facts", [])
        }
        formulas = [
            self.formula_from_dict(item.get("formula", item))
            for item in data.get("formulas", data.get("axioms", []))
        ]

        # The declared object catalog is part of the finite domain. Also recover
        # constants referenced by legacy facts, formulas, and questionnaire data.
        constants = {
            Constant(name) for name in data.get("constants", [])
            if isinstance(name, str) and name.strip()
        }

        def collect_constants(value):
            if isinstance(value, dict):
                if value.get("kind") == "constant" and value.get("name"):
                    constants.add(Constant(value["name"]))
                for child in value.values():
                    collect_constants(child)
            elif isinstance(value, list):
                for child in value:
                    collect_constants(child)

        collect_constants(data)
        constants.add(Constant(DEFAULT_USER_CONSTANT))

        # Backward compatibility only: old production records are translated once
        # into universally quantified implications. They are never kept as rules.
        for index, item in enumerate(data.get("rules", []), start=1):
            premises = tuple(self.atom_from_dict(atom) for atom in item.get("premises", []))
            if not premises:
                raise ValueError(f"Старая запись rules[{index - 1}] не содержит посылок.")
            conclusion = self.atom_from_dict(item["conclusion"])
            antecedent = premises[0] if len(premises) == 1 else Conjunction(premises)
            implication = Implication(antecedent, conclusion)
            variables = self._variables_in(implication)
            if variables:
                for variable in reversed(variables):
                    implication = QuantifiedFormula(Quantifier.UNIVERSAL, variable, implication)
            formulas.append(implication)

        return KnowledgeBase(
            name=data["name"],
            facts=facts,
            description=data.get("description", ""),
            formulas=formulas,
            constants=constants,
        )

    def save(self, knowledge_base, path):
        data = {
            "schema_version": 3,
            "name": knowledge_base.name,
            "description": knowledge_base.description,
            "constants": sorted(item.name for item in knowledge_base.constants),
            "facts": [
                {"atom": self.atom_to_dict(item.atom), "source": item.source}
                for item in sorted(knowledge_base.facts, key=repr)
            ],
            "formulas": [
                {"formula": self.formula_to_dict(item)}
                for item in knowledge_base.formulas
            ],
        }
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def _variables_in(self, formula):
        found = set()

        def term(value):
            if isinstance(value, Variable):
                found.add(value)
            elif isinstance(value, FunctionTerm):
                for child in value.arguments:
                    term(child)

        def visit(node):
            if isinstance(node, Atom):
                for arg in node.arguments:
                    term(arg)
            elif isinstance(node, Negation):
                visit(node.formula)
            elif isinstance(node, (Conjunction, Disjunction)):
                for child in node.formulas:
                    visit(child)
            elif isinstance(node, Implication):
                visit(node.antecedent)
                visit(node.consequent)
            elif isinstance(node, Biconditional):
                visit(node.left)
                visit(node.right)
            elif isinstance(node, QuantifiedFormula):
                visit(node.formula)
                found.discard(node.variable)

        visit(formula)
        return tuple(sorted(found, key=lambda value: value.name))

    def atom_from_dict(self, data):
        return Atom(data["predicate"], tuple(self.term_from_dict(item) for item in data.get("arguments", [])))

    def term_from_dict(self, data):
        kind = data.get("kind")
        if kind == "variable":
            return Variable(data["name"])
        if kind == "constant":
            return Constant(data["name"])
        if kind == "function":
            return FunctionTerm(data["name"], tuple(self.term_from_dict(item) for item in data.get("arguments", [])))
        raise ValueError(f"Неизвестный тип терма: {kind}")

    def formula_from_dict(self, data):
        kind = data.get("kind", "atom")
        if kind == "atom":
            return self.atom_from_dict(data)
        if kind == "not":
            return Negation(self.formula_from_dict(data["formula"]))
        if kind == "and":
            return Conjunction(tuple(self.formula_from_dict(item) for item in data["formulas"]))
        if kind == "or":
            return Disjunction(tuple(self.formula_from_dict(item) for item in data["formulas"]))
        if kind == "implies":
            return Implication(self.formula_from_dict(data["antecedent"]), self.formula_from_dict(data["consequent"]))
        if kind == "iff":
            return Biconditional(self.formula_from_dict(data["left"]), self.formula_from_dict(data["right"]))
        if kind in ("forall", "exists"):
            variable = self.term_from_dict(data["variable"])
            if not isinstance(variable, Variable):
                raise ValueError("Переменная квантора должна иметь kind=variable.")
            return QuantifiedFormula(Quantifier(kind), variable, self.formula_from_dict(data["formula"]))
        raise ValueError(f"Неизвестный тип формулы: {kind}")

    def term_to_dict(self, term):
        if isinstance(term, Variable):
            return {"kind": "variable", "name": term.name}
        if isinstance(term, Constant):
            return {"kind": "constant", "name": term.name}
        if isinstance(term, FunctionTerm):
            return {"kind": "function", "name": term.name, "arguments": [self.term_to_dict(item) for item in term.arguments]}
        raise TypeError(f"Неизвестный тип терма: {type(term).__name__}")

    def atom_to_dict(self, atom):
        return {"predicate": atom.predicate, "arguments": [self.term_to_dict(item) for item in atom.arguments]}

    def formula_to_dict(self, formula):
        if isinstance(formula, Atom):
            return {"kind": "atom", **self.atom_to_dict(formula)}
        if isinstance(formula, Negation):
            return {"kind": "not", "formula": self.formula_to_dict(formula.formula)}
        if isinstance(formula, Conjunction):
            return {"kind": "and", "formulas": [self.formula_to_dict(item) for item in formula.formulas]}
        if isinstance(formula, Disjunction):
            return {"kind": "or", "formulas": [self.formula_to_dict(item) for item in formula.formulas]}
        if isinstance(formula, Implication):
            return {"kind": "implies", "antecedent": self.formula_to_dict(formula.antecedent), "consequent": self.formula_to_dict(formula.consequent)}
        if isinstance(formula, Biconditional):
            return {"kind": "iff", "left": self.formula_to_dict(formula.left), "right": self.formula_to_dict(formula.right)}
        if isinstance(formula, QuantifiedFormula):
            return {"kind": formula.quantifier.value, "variable": self.term_to_dict(formula.variable), "formula": self.formula_to_dict(formula.formula)}
        raise TypeError(f"Неизвестная формула: {type(formula).__name__}")
