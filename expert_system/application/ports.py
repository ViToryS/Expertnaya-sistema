from __future__ import annotations

from pathlib import Path
from typing import Protocol

from expert_system.domain.knowledge_base import KnowledgeBase


class KnowledgeBaseRepository(Protocol):
    def load(self, path: Path) -> KnowledgeBase:
        ...

    def save(self, knowledge_base: KnowledgeBase, path: Path) -> None:
        ...
