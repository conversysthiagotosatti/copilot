"""Agent abstraction shared across LangGraph/CrewAI wiring."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class AgentContext:
    tenant_id: UUID
    session_id: str
    locale: str = "pt-BR"
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    async def run(self, task: str, ctx: AgentContext) -> dict[str, Any]:
        raise NotImplementedError
