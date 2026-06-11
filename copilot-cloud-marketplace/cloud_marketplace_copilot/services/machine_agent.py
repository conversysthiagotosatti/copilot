"""Agente de controle de máquinas — ligar, desligar, reiniciar e SSH via copilot."""

from __future__ import annotations

import logging
import re
from typing import Any

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

from cloud_marketplace_copilot.models import CopilotAuditLog, CopilotSession, CopilotTrace
from cloud_marketplace_copilot.services.machine_control import (
    MachineOperationError,
    detect_machine_request,
    execute_machine_action,
    format_vm_label,
    list_cliente_vms,
    new_confirmation_token,
    resolve_vm,
)

logger = logging.getLogger(__name__)

_IMPLICIT_CONFIRM = re.compile(
    r"^(?:agora|sim|confirmo|confirmar|ok|pode|prossiga|confirmado|yes)(?:\s*[!.])?$",
    re.IGNORECASE,
)


def _machine_ui(
    *,
    session: CopilotSession,
    cliente_id: int,
    vm: dict[str, Any],
    action: str,
    token: str,
) -> dict[str, Any]:
    return {
        "show_confirm_button": True,
        "show_cancel_button": True,
        "action": action,
        "vm_id": vm.get("id"),
        "vm_name": vm.get("name") or vm.get("nome"),
        "vm_source": vm.get("source"),
        "cliente_id": cliente_id,
        "session_id": session.pk,
        "external_session_id": (session.external_session_id or "").strip(),
        "confirm_token": token,
        "confirm_url": "/api/v1/marketplace/machines/confirm/",
        "cancel_url": "/api/v1/marketplace/machines/cancel/",
        "playground_confirm_url": "/playground/machines/confirm/",
        "playground_cancel_url": "/playground/machines/cancel/",
        "fastapi_confirm_url": "/api/v1/copilot/fastapi/machines/confirm/",
        "fastapi_cancel_url": "/api/v1/copilot/fastapi/machines/cancel/",
    }


class MachineAgent:
    """Fluxo: detectar pedido → confirmar (power) → executar."""

    def enabled(self) -> bool:
        return getattr(settings, "MACHINE_AGENT_ENABLED", True)

    def _load_pending(self, session: CopilotSession) -> dict[str, Any] | None:
        trace = (
            CopilotTrace.objects.filter(session=session, endpoint="machine.pending")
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
        vm: dict[str, Any],
        action: str,
        token: str,
        actor: str,
    ) -> None:
        CopilotTrace.objects.create(
            cliente_id=cliente_id,
            session=session,
            endpoint="machine.pending",
            intent=f"machine_{action}",
            status_code=202,
            latency_ms=0,
            response_meta={
                "action": action,
                "vm": vm,
                "token": token,
                "actor": actor,
                "cliente_id": cliente_id,
            },
        )

    def _clear_pending(self, session: CopilotSession) -> None:
        CopilotTrace.objects.filter(session=session, endpoint="machine.pending").delete()

    def handle(
        self,
        *,
        message: str,
        cliente_id: int,
        session: CopilotSession,
        user: AbstractBaseUser | None = None,
        bearer_token: str | None = None,
    ) -> dict[str, Any] | None:
        if not self.enabled():
            return None

        detected = detect_machine_request(message)
        if not detected:
            pending = self._load_pending(session)
            if pending and _IMPLICIT_CONFIRM.match((message or "").strip()):
                return self.confirm(
                    session=session,
                    cliente_id=cliente_id,
                    user=user,
                    bearer_token=bearer_token,
                    confirm_token=str(pending.get("token") or ""),
                    original_message=message,
                )
            return None

        action, hint = detected
        actor = getattr(user, "username", None) or str(user.pk if user else "copilot")
        vm = resolve_vm(cliente_id, hint, message)

        if not vm:
            vms = list_cliente_vms(cliente_id)
            if not vms:
                return {
                    "handled_by": "machine_agent",
                    "machine_action": "no_vms",
                    "reply": (
                        "Não encontrei máquinas virtuais cadastradas para este cliente. "
                        "Verifique o inventário cloud ou informe o nome/IP da VM."
                    ),
                }
            names = ", ".join(format_vm_label(v) for v in vms[:8])
            extra = f" … (+{len(vms) - 8})" if len(vms) > 8 else ""
            return {
                "handled_by": "machine_agent",
                "machine_action": "need_vm",
                "reply": (
                    f"Qual máquina deseja **{action}**? Informe o nome ou IP. "
                    f"VMs disponíveis: {names}{extra}."
                ),
            }

        if action == "ssh":
            return self._execute_ssh(
                cliente_id=cliente_id,
                vm=vm,
                session=session,
                actor=actor,
                bearer_token=bearer_token,
                original_message=message,
            )

        require_confirm = getattr(settings, "MACHINE_AGENT_REQUIRE_CONFIRMATION", True)
        if require_confirm:
            token = new_confirmation_token()
            self._save_pending(
                session=session,
                cliente_id=cliente_id,
                vm=vm,
                action=action,
                token=token,
                actor=actor,
            )
            label = format_vm_label(vm)
            action_pt = {"start": "ligar", "stop": "desligar", "restart": "reiniciar"}.get(action, action)
            return {
                "handled_by": "machine_agent",
                "machine_action": "awaiting_confirmation",
                "machine_pending": {
                    "action": action,
                    "vm": vm,
                    "token": token,
                    "session_id": session.pk,
                    "cliente_id": cliente_id,
                },
                "machine_ui": _machine_ui(
                    session=session,
                    cliente_id=cliente_id,
                    vm=vm,
                    action=action,
                    token=token,
                ),
                "reply": (
                    f"Confirme a operação: **{action_pt}** a máquina **{label}**. "
                    "Use os botões abaixo para confirmar ou cancelar."
                ),
            }

        return self._execute_power(
            cliente_id=cliente_id,
            vm=vm,
            action=action,
            session=session,
            actor=actor,
            bearer_token=bearer_token,
            original_message=message,
        )

    def cancel(self, *, session: CopilotSession, cliente_id: int) -> dict[str, Any]:
        pending = self._load_pending(session)
        if not pending:
            return {
                "handled_by": "machine_agent",
                "machine_action": "no_pending",
                "reply": "Não há operação de máquina pendente para cancelar.",
            }
        self._clear_pending(session)
        return {
            "handled_by": "machine_agent",
            "machine_action": "cancelled",
            "reply": "Operação na máquina cancelada. Pode solicitar novamente quando quiser.",
        }

    def confirm(
        self,
        *,
        session: CopilotSession,
        cliente_id: int,
        user: AbstractBaseUser | None = None,
        bearer_token: str | None = None,
        confirm_token: str | None = None,
        original_message: str = "Confirmação via botão",
    ) -> dict[str, Any]:
        actor = getattr(user, "username", None) or str(user.pk if user else "copilot")
        pending = self._load_pending(session)
        if not pending:
            return {
                "handled_by": "machine_agent",
                "machine_action": "no_pending",
                "reply": (
                    "Não há operação de máquina pendente nesta sessão. "
                    "Peça primeiro, por exemplo: «Ligar a VM web-prod»."
                ),
            }

        pending_token = str(pending.get("token") or "")
        if confirm_token and pending_token and confirm_token != pending_token:
            return {
                "handled_by": "machine_agent",
                "machine_action": "invalid_token",
                "reply": "Confirmação inválida ou expirada. Solicite a operação novamente.",
            }

        vm = pending.get("vm") or {}
        action = str(pending.get("action") or "")
        return self._execute_power(
            cliente_id=cliente_id,
            vm=vm,
            action=action,
            session=session,
            actor=actor,
            bearer_token=bearer_token,
            original_message=original_message,
            clear_pending=True,
        )

    def _execute_ssh(
        self,
        *,
        cliente_id: int,
        vm: dict[str, Any],
        session: CopilotSession,
        actor: str,
        bearer_token: str | None,
        original_message: str,
    ) -> dict[str, Any]:
        try:
            result = execute_machine_action(
                cliente_id=cliente_id,
                vm=vm,
                action="ssh",
                bearer_token=bearer_token,
            )
        except MachineOperationError as exc:
            return self._fail(session, cliente_id, actor, original_message, exc)

        self._audit(session, cliente_id, actor, result.action, vm, success=True)
        payload: dict[str, Any] = {
            "handled_by": "machine_agent",
            "machine_action": "ssh_info",
            "machine_result": {
                "action": result.action,
                "vm": vm,
                "source": result.source,
                "ssh_command": result.ssh_command,
                "ssh_host": result.ssh_host,
                "ssh_user": result.ssh_user,
            },
            "reply": result.message,
        }
        if result.ssh_command:
            payload["ssh_command"] = result.ssh_command
        return payload

    def _execute_power(
        self,
        *,
        cliente_id: int,
        vm: dict[str, Any],
        action: str,
        session: CopilotSession,
        actor: str,
        bearer_token: str | None,
        original_message: str,
        clear_pending: bool = False,
    ) -> dict[str, Any]:
        try:
            result = execute_machine_action(
                cliente_id=cliente_id,
                vm=vm,
                action=action,
                bearer_token=bearer_token,
            )
        except MachineOperationError as exc:
            return self._fail(session, cliente_id, actor, original_message, exc)

        if clear_pending:
            self._clear_pending(session)

        self._audit(session, cliente_id, actor, action, vm, success=True)
        return {
            "handled_by": "machine_agent",
            "machine_action": "executed",
            "machine_result": {
                "action": result.action,
                "vm": vm,
                "source": result.source,
                "ok": result.ok,
            },
            "reply": result.message,
        }

    def _fail(
        self,
        session: CopilotSession,
        cliente_id: int,
        actor: str,
        original_message: str,
        exc: MachineOperationError,
    ) -> dict[str, Any]:
        logger.warning("machine_agent_failed code=%s detail=%s", exc.code, exc.detail[:200])
        self._audit(session, cliente_id, actor, "failed", {}, success=False, detail=exc.detail)
        return {
            "handled_by": "machine_agent",
            "machine_action": "failed",
            "error": exc.code,
            "reply": f"Não foi possível concluir a operação: {exc.detail}",
        }

    def _audit(
        self,
        session: CopilotSession,
        cliente_id: int,
        actor: str,
        action: str,
        vm: dict[str, Any],
        *,
        success: bool,
        detail: str = "",
    ) -> None:
        CopilotAuditLog.objects.create(
            cliente_id=cliente_id,
            source="machine_agent",
            level=CopilotAuditLog.Level.INFO if success else CopilotAuditLog.Level.WARNING,
            message=f"machine {action} cliente={cliente_id} vm={vm.get('name') or vm.get('id')}",
            extra={
                "session_id": session.pk,
                "actor": actor,
                "action": action,
                "vm": vm,
                "success": success,
                "detail": detail[:500],
            },
        )
