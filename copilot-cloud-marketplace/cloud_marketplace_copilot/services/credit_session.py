"""Resolução de sessão do copilot para fluxo de crédito (Django + FastAPI)."""

from __future__ import annotations

from cloud_marketplace_copilot.models import CopilotModule, CopilotSession


def resolve_credit_session(
    *,
    cliente_id: int,
    session_id: int | None = None,
    external_session_id: str | None = None,
    user_id: int | None = None,
    module: str | None = None,
    title: str = "",
) -> CopilotSession:
    mod = (module or CopilotModule.BOTH).strip().lower()
    if mod not in {c.value for c in CopilotModule}:
        mod = CopilotModule.BOTH

    if session_id:
        session = CopilotSession.objects.filter(pk=session_id, cliente_id=cliente_id).first()
        if session:
            return session

    ext = (external_session_id or "").strip()[:256]
    if ext:
        session = CopilotSession.objects.filter(
            cliente_id=cliente_id,
            external_session_id=ext,
        ).first()
        if session:
            return session

    return CopilotSession.objects.create(
        cliente_id=cliente_id,
        user_id=user_id,
        external_session_id=ext or "",
        module=mod,
        title=(title or "Crédito copilot")[:80],
    )
