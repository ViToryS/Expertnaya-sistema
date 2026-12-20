from __future__ import annotations

from pathlib import Path

from expert_system.application.ports import KnowledgeBaseRepository
from expert_system.domain.knowledge_base import KnowledgeBase
from expert_system.inference.forward_chaining import InferenceResult, InferenceStrategy


class LoadKnowledgeBase:
    def __init__(self, repository: KnowledgeBaseRepository) -> None:
        self.repository = repository

    def execute(self, path: Path) -> KnowledgeBase:
        return self.repository.load(path)


class SaveKnowledgeBase:
    def __init__(self, repository: KnowledgeBaseRepository) -> None:
        self.repository = repository

    def execute(self, knowledge_base: KnowledgeBase, path: Path) -> None:
        self.repository.save(knowledge_base, path)


class RunInference:
    def __init__(self, strategy: InferenceStrategy) -> None:
        self.strategy = strategy

    def execute(self, knowledge_base: KnowledgeBase) -> InferenceResult:
        return self.strategy.infer(knowledge_base)
