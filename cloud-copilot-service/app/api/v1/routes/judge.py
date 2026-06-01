"""Judge Layer — governance APIs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.judge import JudgeEvaluationContext, JudgeOrchestrator, RetrievedChunk
from app.judge.schemas import JudgeAggregateResult
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/judge", tags=["judge"])
_orchestrator = JudgeOrchestrator()


class JudgeEvaluateRequest(BaseModel):
    tenant_id: str
    trace_id: str
    user_prompt: str
    llm_response: str
    user_id: str | None = None
    workflow_id: str | None = None
    session_id: str | None = None
    requires_rag: bool = False
    requires_tools: bool = False
    retrieved_chunks: list[dict] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class GroundingValidateRequest(BaseModel):
    tenant_id: str
    trace_id: str
    user_prompt: str
    llm_response: str
    chunks: list[dict] = Field(default_factory=list)


@router.post("/evaluate", response_model=JudgeAggregateResult)
async def judge_evaluate(
    body: JudgeEvaluateRequest,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_write)),
) -> JudgeAggregateResult:
    chunks = [
        RetrievedChunk(
            id=str(c.get("id", i)),
            text=str(c.get("text", "")),
            score=float(c.get("score", 0)),
            metadata=c.get("metadata") or {},
        )
        for i, c in enumerate(body.retrieved_chunks)
    ]
    ctx = JudgeEvaluationContext(
        tenant_id=body.tenant_id,
        trace_id=body.trace_id,
        user_prompt=body.user_prompt,
        llm_response=body.llm_response,
        user_id=body.user_id,
        workflow_id=body.workflow_id,
        session_id=body.session_id,
        retrieved_chunks=chunks,
        requires_rag=body.requires_rag,
        requires_tools=body.requires_tools,
        prompt_tokens=body.prompt_tokens,
        completion_tokens=body.completion_tokens,
        total_tokens=body.total_tokens,
    )
    return await _orchestrator.evaluate(ctx)


@router.post("/grounding")
async def judge_grounding(
    body: GroundingValidateRequest,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> dict:
    from app.judge.judges.groundedness import GroundednessJudge

    chunks = [
        RetrievedChunk(id=str(c.get("id", i)), text=str(c.get("text", "")), score=float(c.get("score", 0)))
        for i, c in enumerate(body.chunks)
    ]
    ctx = JudgeEvaluationContext(
        tenant_id=body.tenant_id,
        trace_id=body.trace_id,
        user_prompt=body.user_prompt,
        llm_response=body.llm_response,
        retrieved_chunks=chunks,
        requires_rag=True,
    )
    v = GroundednessJudge().evaluate(ctx)
    return v.model_dump()


@router.post("/security")
async def judge_security(
    body: GroundingValidateRequest,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> dict:
    from app.judge.judges.security import SecurityJudge

    ctx = JudgeEvaluationContext(
        tenant_id=body.tenant_id,
        trace_id=body.trace_id,
        user_prompt=body.user_prompt,
        llm_response=body.llm_response,
    )
    return SecurityJudge().evaluate(ctx).model_dump()


@router.get("/thresholds")
async def judge_thresholds(
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> dict:
    from app.judge.thresholds import load_judge_thresholds

    return load_judge_thresholds().model_dump()
