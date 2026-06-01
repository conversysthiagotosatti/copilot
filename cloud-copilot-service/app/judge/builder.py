"""Build JudgeEvaluationContext from chat / runtime artifacts."""

from __future__ import annotations

from app.config.settings import get_settings
from app.judge.context import JudgeEvaluationContext, RetrievedChunk
from app.intent.schemas import RuntimeRoutePlan
from app.schemas.chat import ChatRequest
from app.schemas.rag_retrieval import RAGChunk


def chunks_from_rag(rag_chunks: list[RAGChunk]) -> list[RetrievedChunk]:
    return [
        RetrievedChunk(
            id=c.id,
            text=c.text,
            score=c.score,
            metadata=c.metadata or {},
        )
        for c in rag_chunks
    ]


def build_chat_judge_context(
    req: ChatRequest,
    *,
    user_text: str,
    reply: str,
    model: str | None,
    plan: RuntimeRoutePlan | None,
    rag_chunks: list[RAGChunk],
    citations: list[str],
    prompt_tokens: int | None,
    completion_tokens: int | None,
    total_tokens: int | None,
    trace_id: str,
) -> JudgeEvaluationContext:
    meta = dict(req.metadata or {})
    settings = get_settings()
    if meta.get("cliente_id") is None and settings.default_cliente_id is not None:
        meta["cliente_id"] = settings.default_cliente_id
    if req.openai_api_key:
        meta["openai_api_key"] = req.openai_api_key
    return JudgeEvaluationContext(
        tenant_id=str(req.tenant_id),
        trace_id=trace_id,
        user_id=str(meta.get("user_id") or "") or None,
        workflow_id=str(plan.workflow_id) if plan and plan.workflow_id else None,
        session_id=str(req.session_id),
        user_prompt=user_text,
        llm_response=reply,
        retrieved_chunks=chunks_from_rag(rag_chunks),
        citations=citations,
        model_used=model,
        requires_rag=bool(plan.requires_rag if plan else req.use_rag),
        requires_tools=bool(plan.requires_tools if plan else False),
        planned_tools=list(plan.suggested_tools if plan else []),
        prompt_tokens=int(prompt_tokens or 0),
        completion_tokens=int(completion_tokens or 0),
        total_tokens=int(total_tokens or 0),
        risk_level=str(plan.security_risk.value if plan else "low"),
        security_flags=list(plan.security_threats if plan else []),
        metadata=meta,
    )
