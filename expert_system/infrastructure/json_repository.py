import json
from pathlib import Path
from expert_system.domain.formulas import Atom
from expert_system.domain.knowledge_base import Fact, InferenceRule, KnowledgeBase
from expert_system.domain.terms import Constant, FunctionTerm, Variable

class JsonKnowledgeBaseRepository:
    def load(self, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return self.load_data(data)

    def load_data(self, data):
        if data.get("schema_version") != 1 or not data.get("name"):
            raise ValueError("Неверная версия формата или отсутствует название базы.")
        facts = {Fact(self.atom_from_dict(x["atom"]), x.get("source", "user")) for x in data.get("facts", [])}
        rules = [InferenceRule(x["id"], tuple(self.atom_from_dict(a) for a in x["premises"]),
                               self.atom_from_dict(x["conclusion"]), x.get("description", ""))
                 for x in data.get("rules", [])]
        return KnowledgeBase(data["name"], facts, rules, data.get("description", ""))

    def atom_from_dict(self, data):
        return Atom(data["predicate"], tuple(self.term_from_dict(x) for x in data.get("arguments", [])))

    def term_from_dict(self, data):
        kind = data.get("kind")
        if kind == "variable":
            return Variable(data["name"])
        if kind == "constant":
            return Constant(data["name"])
        if kind == "function":
            return FunctionTerm(data["name"], tuple(self.term_from_dict(x) for x in data.get("arguments", [])))
        raise ValueError(f"Неизвестный тип терма: {kind}")
