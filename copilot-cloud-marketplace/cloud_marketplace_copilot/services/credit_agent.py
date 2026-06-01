"""Agente de crédito — adiciona saldo no marketplace quando solicitado via copilot."""

from __future__ import annotations

import logging
import re
from typing import Any

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

from cloud_marketplace_copilot.models import CopilotAuditLog, CopilotMessage, CopilotSession, CopilotTrace
from cloud_marketplace_copilot.services.marketplace_credits import (
    CreditOperationError,
    add_credit,
    detect_credit_request,
    new_confirmation_token,
)

logger = logging.getLogger(__name__)

_IMPLICIT_CONFIRM = re.compile(
    r"^(?:agora|sim|confirmo|confirmar|ok|pode|prossiga|confirmado|yes)(?:\s*[!.])?$",
    re.IGNORECASE,
)

def _credit_ui(*, session: CopilotSession, cliente_id: int, amount: float, token: str) -> dict[str, Any]:
    return {
        "show_confirm_button": True,
        "show_cancel_button": True,
        "amount": amount,
        "cliente_id": cliente_id,
        "session_id": session.pk,
        "external_session_id": (session.external_session_id or "").strip(),
        "confirm_token": token,
        "confirm_url": "/api/v1/marketplace/credits/confirm/",
        "cancel_url": "/api/v1/marketplace/credits/cancel/",
        "playground_confirm_url": "/playground/credits/confirm/",
        "playground_cancel_url": "/playground/credits/cancel/",
        "fastapi_confirm_url": "/api/v1/copilot/fastapi/credits/confirm/",
        "fastapi_cancel_url": "/api/v1/copilot/fastapi/credits/cancel/",
    }


class CreditAgent:
    """Fluxo: detectar pedido → confirmar → executar (com auditoria)."""

    def enabled(self) -> bool:
        return getattr(settings, "CREDIT_AGENT_ENABLED", True)

    def _load_pending(self, session: CopilotSession) -> dict[str, Any] | None:
        trace = (
            CopilotTrace.objects.filter(
                session=session,
                endpoint="credit.pending",
            )
            .order_by("-created_at")
            .first()
        )
        if trace and isinstance(trace.response_meta, dict) and trace.response_meta:
            return trace.response_meta
        return None

    def _save_pending(
        self,
        *,
        session: CopilotSession,
        cliente_id: int,
        amount: float,
        token: str,
        actor: str,
    ) -> None:
        CopilotTrace.objects.create(
            cliente_id=cliente_id,
            session=session,
            endpoint="credit.pending",
            intent="credit_add",
            status_code=202,
            latency_ms=0,
            response_meta={
                "amount": amount,
                "token": token,
                "actor": actor,
                "cliente_id": cliente_id,
            },
        )

    def _clear_pending(self, session: CopilotSession) -> None:
        CopilotTrace.objects.filter(session=session, endpoint="credit.pending").delete()

    def handle(
        self,
        *,
        message: str,
        cliente_id: int,
        session: CopilotSession,
        user: AbstractBaseUser | None = None,
        bearer_token: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Retorna payload de resposta do chat se a mensagem for operação de crédito.
        Caso contrário retorna None (chat segue fluxo normal).
        """
        if not self.enabled():
            return None

        detected = detect_credit_request(message)
        if not detected:
            pending = self._load_pending(session)
            if pending and _IMPLICIT_CONFIRM.match((message or "").strip()):
                return self.confirm(
                    session=session,
                    cliente_id=cliente_id,
                    amount=float(pending.get("amount") or 0),
                    user=user,
                    bearer_token=bearer_token,
                    confirm_token=str(pending.get("token") or ""),
                    original_message=message,
                )
            return None

        action, amount = detected
        actor = getattr(user, "username", None) or str(user.pk if user else "copilot")
        require_confirm = getattr(settings, "CREDIT_AGENT_REQUIRE_CONFIRMATION", True)

        if action == "request":
            if amount is None:
                return {
                    "handled_by": "credit_agent",
                    "credit_action": "need_amount",
                    "reply": (
                        "Para adicionar créditos, informe o valor. Exemplo: "
                        "'Adicionar 5000 créditos' ou 'Creditar R$ 1.500,00'."
                    ),
                }

            if require_confirm:
                token = new_confirmation_token()
                self._save_pending(
                    session=session,
                    cliente_id=cliente_id,
                    amount=amount,
                    token=token,
                    actor=actor,
                )
                return {
                    "handled_by": "credit_agent",
                    "credit_action": "awaiting_confirmation",
                    "credit_pending": {
                        "amount": amount,
                        "cliente_id": cliente_id,
                        "token": token,
                        "session_id": session.pk,
                    },
                    "credit_ui": _credit_ui(
                        session=session,
                        cliente_id=cliente_id,
                        amount=amount,
                        token=token,
                    ),
                    "reply": (
                        f"Solicitação registrada: adicionar **{amount:,.2f}** créditos ao cliente **{cliente_id}**. "
                        "Use os botões de confirmação abaixo para concluir ou cancelar."
                    ),
                }

            return self._execute(
                cliente_id=cliente_id,
                amount=amount,
                session=session,
                actor=actor,
                bearer_token=bearer_token,
                original_message=message,
            )

        if action == "confirm" and amount is not None:
            return self.confirm(
                session=session,
                cliente_id=cliente_id,
                amount=amount,
                user=user,
                bearer_token=bearer_token,
                original_message=message,
            )

        return None

    def cancel(
        self,
        *,
        session: CopilotSession,
        cliente_id: int,
    ) -> dict[str, Any]:
        pending = self._load_pending(session)
        if not pending:
            return {
                "handled_by": "credit_agent",
                "credit_action": "no_pending",
                "reply": "Não há inclusão de créditos pendente para cancelar.",
            }
        self._clear_pending(session)
        return {
            "handled_by": "credit_agent",
            "credit_action": "cancelled",
            "reply": "Inclusão de créditos cancelada. Você pode solicitar um novo valor quando quiser.",
        }

    def confirm(
        self,
        *,
        session: CopilotSession,
        cliente_id: int,
        amount: float,
        user: AbstractBaseUser | None = None,
        bearer_token: str | None = None,
        confirm_token: str | None = None,
        original_message: str = "Confirmação via botão",
    ) -> dict[str, Any]:
        """Executa crédito pendente após confirmação (botão ou texto)."""
        actor = getattr(user, "username", None) or str(user.pk if user else "copilot")
        pending = self._load_pending(session)
        if not pending:
            return {
                "handled_by": "credit_agent",
                "credit_action": "no_pending",
                "reply": (
                    "Não há solicitação de crédito pendente nesta sessão. "
                    "Peça primeiro, por exemplo: «Adicionar 5000 créditos»."
                ),
            }

        expected = float(pending.get("amount") or 0)
        pending_token = str(pending.get("token") or "")
        if confirm_token and pending_token and confirm_token != pending_token:
            return {
                "handled_by": "credit_agent",
                "credit_action": "invalid_token",
                "reply": "Confirmação inválida ou expirada. Solicite os créditos novamente.",
            }
        if abs(expected - amount) > 0.01:
            return {
                "handled_by": "credit_agent",
                "credit_action": "amount_mismatch",
                "reply": (
                    f"Valor informado ({amount:,.2f}) difere do pendente ({expected:,.2f}). "
                    "Use o botão de confirmação da solicitação atual."
                ),
            }

        return self._execute(
            cliente_id=cliente_id,
            amount=expected,
            session=session,
            actor=actor,
            bearer_token=bearer_token,
            original_message=original_message,
        )

    def _execute(
        self,
        *,
        cliente_id: int,
        amount: float,
        session: CopilotSession,
        actor: str,
        bearer_token: str | None,
        original_message: str,
    ) -> dict[str, Any]:
        desc = f"Copilot: {original_message[:200]}"
        try:
            result = add_credit(
                cliente_id=cliente_id,
                amount=amount,
                descricao=desc,
                actor=actor,
                bearer_token=bearer_token,
            )
        except CreditOperationError as e:
            CopilotAuditLog.objects.create(
                cliente_id=cliente_id,
                source="credit_agent",
                level="error",
                message=f"credit_failed:{e.code}",
                extra={"detail": e.detail, "amount": amount},
            )
            return {
                "handled_by": "credit_agent",
                "credit_action": "failed",
                "error": e.code,
                "reply": f"Não foi possível adicionar créditos: {e.detail}",
            }

        self._clear_pending(session)
        CopilotAuditLog.objects.create(
            cliente_id=cliente_id,
            source="credit_agent",
            level="info",
            message="credit_added",
            extra={
                "amount": result.amount,
                "saldo_anterior": result.saldo_anterior,
                "saldo_novo": result.saldo_novo,
                "movimentacao_id": result.movimentacao_id,
                "source": result.source,
                "actor": actor,
            },
        )
        CopilotTrace.objects.create(
            cliente_id=cliente_id,
            session=session,
            endpoint="credit.completed",
            intent="credit_add",
            status_code=200,
            latency_ms=0,
            response_meta={
                "amount": result.amount,
                "saldo_novo": result.saldo_novo,
                "movimentacao_id": result.movimentacao_id,
            },
        )

        return {
            "handled_by": "credit_agent",
            "credit_action": "completed",
            "credit_result": {
                "cliente_id": result.cliente_id,
                "amount": result.amount,
                "saldo_anterior": result.saldo_anterior,
                "saldo_novo": result.saldo_novo,
                "movimentacao_id": result.movimentacao_id,
                "source": result.source,
            },
            "reply": (
                f"Créditos adicionados com sucesso.\n"
                f"- Valor: **{result.amount:,.2f}**\n"
                f"- Saldo anterior: {result.saldo_anterior:,.2f}\n"
                f"- Saldo atual: **{result.saldo_novo:,.2f}**\n"
                f"- Registro: movimentação #{result.movimentacao_id or '—'}"
            ),
        }
