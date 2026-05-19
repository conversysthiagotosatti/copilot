"""Guard against answering without sufficient grounded context."""

from dataclasses import dataclass

from app.config.settings import Settings, get_settings
from app.schemas.rag import RAGChunk


INSUFFICIENT_KNOWLEDGE_PT_BR = (
    "Não há informação suficiente na base de conhecimento para responder com segurança. "
    "Refine a pergunta, adicione mais contexto ou confirme com a documentação oficial."
)


def insufficient_knowledge_message() -> str:
    return INSUFFICIENT_KNOWLEDGE_PT_BR


@dataclass(slots=True)
class RagSufficiency:
    sufficient: bool
    reason: str | None = None


class HallucinationGuard:
    """Block model output when retrieval quality is below configured thresholds."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def evaluate(self, chunks: list[RAGChunk]) -> RagSufficiency:
        if not chunks:
            return RagSufficiency(False, "no_chunks")

        best = max((c.score for c in chunks), default=0.0)
        if best < self.settings.rag_min_score:
            return RagSufficiency(False, "low_score")

        strong = sum(1 for c in chunks if c.score >= self.settings.rag_min_score)
        if strong < self.settings.rag_min_chunks:
            return RagSufficiency(False, "insufficient_evidence")

        return RagSufficiency(True, None)
