"""Executable tool abstraction (HTTP/CLI adapters)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class ToolContext:
    tenant_id: UUID
    correlation_id: str | None = None
    timeout_seconds: float = 30.0
    metadata: dict[str, Any] = field(default_factory=dict)


class BaseTool(ABC):
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    @abstractmethod
    async def invoke(self, payload: dict[str, Any], ctx: ToolContext) -> dict[str, Any]:
        raise NotImplementedError
