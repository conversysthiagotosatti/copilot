"""Intent layer API — classification and routing preview."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.api.deps import require_matching_tenant
from app.intent.engine import IntentEngine
from app.schemas.chat import ChatMessage, ChatRequest, ChatRole
from app.security.rbac import Permission, require_permissions
from app.utils.context import TenantContext

router = APIRouter(prefix="/intent", tags=["intent"])


class IntentClassifyRequest(BaseModel):
    tenant_id: UUID
    query: str = Field(min_length=1, max_length=16000)
    use_rag: bool = True
    metadata: dict = Field(default_factory=dict)


class IntentClassifyResponse(BaseModel):
    plan: dict
    blocked: bool
    requires_rag: bool
    security_risk: str


@router.post("/classify", response_model=IntentClassifyResponse)
async def classify_intent(
    body: IntentClassifyRequest,
    request: Request,
    _auth: TenantContext = Depends(require_permissions(Permission.chat_read)),
) -> IntentClassifyResponse:
    require_matching_tenant(request, body.tenant_id)
    engine = IntentEngine()
    req = ChatRequest(
        tenant_id=body.tenant_id,
        session_id="intent-preview",
        messages=[ChatMessage(role=ChatRole.user, content=body.query)],
        use_rag=body.use_rag,
        metadata=body.metadata,
    )
    plan = engine.evaluate(req, body.query)
    public = plan.to_public_dict()
    return IntentClassifyResponse(
        plan=public,
        blocked=plan.blocked,
        requires_rag=plan.requires_rag,
        security_risk=plan.security_risk.value,
    )
