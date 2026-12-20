import json
from pathlib import Path

from expert_system.infrastructure.json_repository import JsonKnowledgeBaseRepository
from expert_system.inference.forward_chaining import ForwardChainingStrategy


def test_questionnaire_answers_produce_conclusion():
    path = Path(__file__).parent / "data" / "sample_knowledge_base.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    facts = []
    for question in data["questionnaire"]["questions"]:
        facts.extend(question["answers"][0]["facts"])
    data["facts"] = [{"atom": atom, "source": "questionnaire"} for atom in facts]
    knowledge_base = JsonKnowledgeBaseRepository().load_data(data)
    result = ForwardChainingStrategy().infer(knowledge_base)
    assert any(atom.predicate == "ПодходитDataScience" for atom in result.derived_facts)


if __name__ == "__main__":
    test_questionnaire_answers_produce_conclusion()
    print("Тест пройден.")
