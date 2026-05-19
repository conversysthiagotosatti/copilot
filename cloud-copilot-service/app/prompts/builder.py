"""Layered prompt assembly: SYSTEM / TENANT / RAG / RUNTIME / USER."""

from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Iterable


def _read_system_prompt() -> str:
    try:
        text = resources.files("app.prompts.system").joinpath("cloud_architect.txt").read_text(
            encoding="utf-8"
        )
    except (FileNotFoundError, OSError):
        path = Path(__file__).resolve().parent / "system" / "cloud_architect.txt"
        text = path.read_text(encoding="utf-8")
    return text.strip()


@dataclass(slots=True)
class PromptLayers:
    system: str | None = None
    tenant: str | None = None
    rag: str | None = None
    runtime: str | None = None
    user: str | None = None


class PromptBuilder:
    def __init__(self, system_prompt: str | None = None) -> None:
        self._system = system_prompt or _read_system_prompt()

    def system_prompt_text(self) -> str:
        return self._system

    def build(self, layers: PromptLayers) -> str:
        system = layers.system or self._system
        parts: list[str] = [f"SYSTEM:\n{system}"]
        if layers.tenant:
            parts.append(f"TENANT_POLICY:\n{layers.tenant.strip()}")
        if layers.rag:
            parts.append(f"RAG_CONTEXT:\n{layers.rag.strip()}")
        if layers.runtime:
            parts.append(f"RUNTIME:\n{layers.runtime.strip()}")
        if layers.user:
            parts.append(f"USER:\n{layers.user.strip()}")
        return "\n\n".join(parts)

    @staticmethod
    def join_chunks(chunks: Iterable[tuple[str, float]], *, max_chars: int = 12000) -> str:
        """Format retrieved chunks into a single RAG_CONTEXT section body."""
        lines: list[str] = []
        used = 0
        for i, (text, score) in enumerate(chunks):
            block = f"[{i + 1}] (score={score:.3f})\n{text.strip()}"
            if used + len(block) > max_chars:
                break
            lines.append(block)
            used += len(block) + 1
        return "\n".join(lines)
