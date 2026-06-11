"""Detecção, resolução de VM e execução de ações (ligar/desligar/reiniciar/SSH)."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from typing import Any

from django.conf import settings

from cloud_marketplace_copilot.services.conversys_api import ConversysApiClient, ConversysApiError
from cloud_marketplace_copilot.services.conversys_monolith_context import fetch_conversys_monolith_snapshot
from cloud_marketplace_copilot.services.morpheus_api import MorpheusApiClient, MorpheusApiError

logger = logging.getLogger(__name__)

MachineAction = str  # start | stop | restart | ssh

_ACTION_START = re.compile(
    r"(?i)\b(ligar|ligue|iniciar|inicie|start|power\s*on|poweron|turn\s*on)\b"
)
_ACTION_STOP = re.compile(
    r"(?i)\b(desligar|desligue|parar|pare|stop|power\s*off|poweroff|shutdown|turn\s*off)\b"
)
_ACTION_RESTART = re.compile(r"(?i)\b(reiniciar|reinicie|restart|reboot)\b")
_ACTION_SSH = re.compile(
    r"(?i)(?:\b(ssh|acessar|conectar|acesso)\b.*\b(vm|vms|m[aá]quina|inst[aâ]ncia|servidor)\b"
    r"|\b(vm|vms|m[aá]quina|inst[aâ]ncia|servidor)\b.*\b(ssh|acessar|conectar|acesso)\b)"
)
_VM_CONTEXT = re.compile(
    r"(?i)\b(vm|vms|m[aá]quina|m[aá]quinas|inst[aâ]ncia|inst[aâ]ncias|servidor|servidores|virtual)\b"
)
_NAME_HINT = re.compile(
    r"(?i)(?:vm|m[aá]quina|inst[aâ]ncia|servidor|nome|called|named)\s+[\"']?([a-z0-9][a-z0-9._\-]{1,62})",
)
_IP_HINT = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")


class MachineOperationError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True, slots=True)
class MachineOperationResult:
    ok: bool
    action: str
    vm: dict[str, Any]
    message: str
    source: str
    ssh_command: str | None = None
    ssh_host: str | None = None
    ssh_user: str | None = None
    raw: dict[str, Any] | None = None


def new_confirmation_token() -> str:
    return uuid.uuid4().hex[:24]


def detect_machine_request(message: str) -> tuple[MachineAction, str | None] | None:
    """Retorna (acao, hint_nome) ou None."""
    text = (message or "").strip()
    if not text:
        return None

    action: MachineAction | None = None
    if _ACTION_SSH.search(text):
        action = "ssh"
    elif _ACTION_RESTART.search(text):
        action = "restart"
    elif _ACTION_STOP.search(text):
        action = "stop"
    elif _ACTION_START.search(text):
        action = "start"

    if not action and not _VM_CONTEXT.search(text):
        return None
    if not action:
        return None

    hint = _extract_vm_hint(text)
    return action, hint


def _extract_vm_hint(message: str) -> str | None:
    m = _NAME_HINT.search(message)
    if m:
        return m.group(1)
    ip = _IP_HINT.search(message)
    if ip:
        return ip.group(1)
    tokens = re.findall(r"[a-z0-9][a-z0-9._\-]{2,}", message.lower())
    skip = {
        "ligar", "desligar", "reiniciar", "restart", "start", "stop", "ssh",
        "acessar", "conectar", "maquina", "máquina", "instancia", "instância",
        "servidor", "virtual", "via", "copilot", "por", "favor", "quero",
    }
    for tok in tokens:
        if tok not in skip and not tok.isdigit():
            return tok
    return None


def list_cliente_vms(cliente_id: int) -> list[dict[str, Any]]:
    snap = fetch_conversys_monolith_snapshot(cliente_id, "cloud")
    vms: list[dict[str, Any]] = []
    vms.extend(snap.get("conversys_cloud_provider_vms") or [])
    vms.extend(snap.get("conversys_cloud_project_vms") or [])

    morpheus = (snap.get("morpheus_tables") or {}).get("tables") or {}
    for row in morpheus.get("cloud_morpheus_instance") or []:
        if not isinstance(row, dict):
            continue
        name = (
            row.get("name")
            or row.get("display_name")
            or row.get("instance_name")
            or row.get("hostname")
            or f"instance-{row.get('id')}"
        )
        vms.append(
            {
                "id": row.get("id"),
                "morpheus_id": row.get("morpheus_id") or row.get("external_id") or row.get("instance_id") or row.get("id"),
                "name": name,
                "nome": name,
                "status": str(row.get("status") or row.get("power_state") or "").lower(),
                "ip": row.get("ip") or row.get("external_ip") or row.get("internal_ip") or row.get("host_ip"),
                "source": "cloud_morpheus_instance",
            }
        )
    return vms


def resolve_vm(cliente_id: int, hint: str | None, message: str = "") -> dict[str, Any] | None:
    vms = list_cliente_vms(cliente_id)
    if not vms:
        return None

    haystack = " ".join(filter(None, [hint, message])).lower().strip()
    if not haystack:
        if len(vms) == 1:
            return vms[0]
        return None

    ip = _IP_HINT.search(haystack)
    if ip:
        target_ip = ip.group(1)
        for vm in vms:
            if str(vm.get("ip") or "") == target_ip:
                return vm

    if hint:
        h = hint.lower()
        exact = [v for v in vms if str(v.get("name") or v.get("nome") or "").lower() == h]
        if len(exact) == 1:
            return exact[0]
        partial = [
            v
            for v in vms
            if h in str(v.get("name") or v.get("nome") or "").lower()
            or str(v.get("id") or "") == h
        ]
        if len(partial) == 1:
            return partial[0]

    scored: list[tuple[int, dict[str, Any]]] = []
    for vm in vms:
        name = str(vm.get("name") or vm.get("nome") or "").lower()
        score = 0
        for tok in re.findall(r"[a-z0-9._\-]{2,}", haystack):
            if tok in name:
                score += len(tok)
        if score:
            scored.append((score, vm))
    if scored:
        scored.sort(key=lambda x: x[0], reverse=True)
        if len(scored) == 1 or scored[0][0] > (scored[1][0] if len(scored) > 1 else 0):
            return scored[0][1]
    return None


def format_vm_label(vm: dict[str, Any]) -> str:
    name = vm.get("name") or vm.get("nome") or f"VM {vm.get('id')}"
    ip = vm.get("ip")
    st = vm.get("status") or "desconhecido"
    parts = [str(name), f"status={st}"]
    if ip:
        parts.append(f"ip={ip}")
    return ", ".join(parts)


def _action_label(action: str) -> str:
    return {
        "start": "ligar",
        "stop": "desligar",
        "restart": "reiniciar",
        "ssh": "acessar via SSH",
    }.get(action, action)


def _resolve_target_id(vm: dict[str, Any]) -> tuple[str | int, str]:
    if vm.get("source") == "cloud_morpheus_instance":
        mid = vm.get("morpheus_id") or vm.get("id")
        return mid, "morpheus"
    return vm.get("id"), str(vm.get("source") or "cloud_vm")


def _build_ssh_info(vm: dict[str, Any], morpheus_detail: dict[str, Any] | None = None) -> tuple[str, str | None, str | None]:
    detail = morpheus_detail or {}
    host = (
        vm.get("ip")
        or detail.get("externalIp")
        or detail.get("internalIp")
        or detail.get("sshHost")
        or detail.get("hostIp")
    )
    user = (
        detail.get("sshUsername")
        or detail.get("sshUser")
        or getattr(settings, "MACHINE_SSH_DEFAULT_USER", "root")
    )
    if not host:
        return "IP da VM nao encontrado no inventario.", None, None
    cmd = f"ssh {user}@{host}"
    return f"Acesse com: `{cmd}`", cmd, str(host)


def execute_machine_action(
    *,
    cliente_id: int,
    vm: dict[str, Any],
    action: str,
    bearer_token: str | None = None,
) -> MachineOperationResult:
    action = action.lower().strip()
    target_id, backend = _resolve_target_id(vm)
    label = format_vm_label(vm)

    if action == "ssh":
        api = ConversysApiClient(bearer_token=bearer_token)
        try:
            data = api.vm_ssh(
                vm_id=target_id,
                source=str(vm.get("source") or backend),
                cliente_id=cliente_id,
            )
            if isinstance(data, dict) and data.get("ok"):
                cmd = data.get("ssh_command") or ""
                msg = data.get("message") or f"**{label}** — Acesse com: `{cmd}`"
                return MachineOperationResult(
                    ok=True,
                    action=action,
                    vm=vm,
                    message=msg,
                    source="conversys_api",
                    ssh_command=cmd or None,
                    ssh_host=data.get("host"),
                    ssh_user=data.get("username"),
                    raw=data,
                )
        except ConversysApiError as exc:
            logger.info("conversys_ssh_failed", error=str(exc)[:200])

        morpheus_detail = None
        if backend == "morpheus":
            try:
                morpheus_detail = MorpheusApiClient().get_instance(target_id)
            except MorpheusApiError as exc:
                logger.info("morpheus_ssh_detail_failed", error=str(exc))
        msg, cmd, host = _build_ssh_info(vm, morpheus_detail)
        user = getattr(settings, "MACHINE_SSH_DEFAULT_USER", "root")
        if morpheus_detail:
            user = morpheus_detail.get("sshUsername") or morpheus_detail.get("sshUser") or user
        return MachineOperationResult(
            ok=True,
            action=action,
            vm=vm,
            message=f"**{label}** — {msg}",
            source="inventory",
            ssh_command=cmd,
            ssh_host=host,
            ssh_user=str(user) if user else None,
        )

    api = ConversysApiClient(bearer_token=bearer_token)
    try:
        data = api.vm_action(
            vm_id=target_id,
            action=action,
            source=str(vm.get("source") or backend),
            cliente_id=cliente_id,
        )
        api_ok = isinstance(data, dict) and data.get("ok", True)
        if not api_ok:
            detail = ""
            if isinstance(data, dict):
                detail = str(data.get("message") or data.get("detail") or data.get("errors") or "")[:300]
            raise MachineOperationError(
                "api_failed",
                detail or f"Falha ao executar {_action_label(action)}.",
            )
        return MachineOperationResult(
            ok=True,
            action=action,
            vm=vm,
            message=str(data.get("message") if isinstance(data, dict) else "")
            or f"Comando **{_action_label(action)}** enviado para **{label}**.",
            source="conversys_api",
            raw=data if isinstance(data, dict) else {"result": data},
        )
    except ConversysApiError as exc:
        if backend != "morpheus" or exc.status_code not in (404, 405, 501):
            if MorpheusApiClient().configured():
                pass
            else:
                raise MachineOperationError(
                    "api_failed",
                    f"Falha ao executar {_action_label(action)} ({exc.status_code}): {exc.detail[:300]}",
                ) from exc

    if not MorpheusApiClient().configured():
        raise MachineOperationError(
            "not_configured",
            "API Conversys indisponivel e Morpheus nao configurado (MORPHEUS_API_BASE_URL).",
        )

    try:
        raw = MorpheusApiClient().instance_action(target_id, action)
        return MachineOperationResult(
            ok=True,
            action=action,
            vm=vm,
            message=f"**{_action_label(action).capitalize()}** solicitado para **{label}** via Morpheus.",
            source="morpheus_api",
            raw=raw if isinstance(raw, dict) else {"result": raw},
        )
    except MorpheusApiError as exc:
        raise MachineOperationError("morpheus_failed", exc.detail[:400]) from exc
