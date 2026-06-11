"""Orquestracao do copilot: contexto Conversys + LLM opcional + persistencia."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser

from cloud_marketplace_copilot.models import (
    CopilotAuditLog,
    CopilotMessage,
    CopilotModule,
    CopilotSession,
    CopilotTenantConfig,
    CopilotTrace,
)
from cloud_marketplace_copilot.services.cloud_copilot_client import merge_fastapi_rag_into_context
from cloud_marketplace_copilot.services.copilot_context_texts import merge_copilot_contexto_textos_into_context
from cloud_marketplace_copilot.services.conversys_monolith_context import merge_conversys_monolith_into_context
from cloud_marketplace_copilot.services.conversys_api import ConversysApiClient, ConversysApiError
from cloud_marketplace_copilot.services.local_context import build_local_context_snapshot
from cloud_marketplace_copilot.services.openai_key import resolve_openai_api_key
from cloud_marketplace_copilot.services.system_prompt import resolve_system_prompt
from django.utils import timezone

from cloud_marketplace_copilot.services.credit_agent import CreditAgent
from cloud_marketplace_copilot.services.machine_agent import MachineAgent
from cloud_marketplace_copilot.services.copilot_llm_parametro import resolve_cliente_openai_model_id
from cloud_marketplace_copilot.services.token_pricing import estimate_llm_cost_usd
from cloud_marketplace_copilot.services.token_usage import normalize_llm_usage, rough_token_estimate


@dataclass(frozen=True, slots=True)
class LlmCallResult:
    """Resposta da OpenAI Chat Completions com uso de tokens e prompt opcional."""

    text: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    prompt_messages: list[dict[str, str]] | None = None


def _detect_intent(message: str) -> str:
    m = message.lower()
    if any(w in m for w in ("marketplace", "catalogo", "cesta", "saldo", "credito", "produto")):
        return "marketplace"
    if any(w in m for w in ("vm", "vms", "cloud", "servidor", "provisionar", "infra")):
        return "cloud"
    return "general"


def _llm_grounding_block() -> str:
    return (
        "Regras obrigatorias: "
        "(1) Use APENAS os dados do JSON abaixo (marketplace_cesta, marketplace_saldo, vms, "
        "conversys_monolith inclusive cloud_tables e marketplace_tables, copilot_contexto_textos, "
        "cliente, parametros_cliente, fastapi_rag). "
        "(2) Se marketplace_cesta for [], diga explicitamente que nao ha itens na cesta nos dados lidos. "
        "(3) Nao sugira 'consultar conversys_apps' nem 'API com JWT' como passo para o usuario — "
        "o backend ja agregou o que conseguiu; descreva so o que consta no JSON. "
        "(4) Se houver conversys_monolith.note ou marketplace_saldo.note, incorpore na resposta. "
        "(5) Se fastapi_rag.chunks tiver texto, use-o para procedimentos, glossario e documentacao; "
        "combine com os dados estruturados (cesta, saldo, VMs) sem contradize-los. "
        "(6) Perguntas sobre produtos da cesta: liste TODOS os itens de marketplace_cesta "
        "(campo produto, grupo_nome, ativo). Nunca diga que a base de conhecimento nao tem "
        "informacao se marketplace_cesta tiver itens. "
        "(7) Em perguntas tecnicas (ex.: Kubernetes, GPU, backup), sugira produtos do catalogo "
        "ou da cesta que atendam o cenario. Nunca cite [Chunk N] na resposta."
    )


def _llm_context_brief(context: dict[str, Any]) -> str:
    """Resumo curto para o modelo nao ignorar saldo/cesta/VMs."""
    lines: list[str] = []
    mono = context.get("conversys_monolith")
    if isinstance(mono, dict):
        lines.append(f"monólito_configurado={mono.get('conversys_apps_configured')}")
        if mono.get("note"):
            lines.append(f"monólito: {mono['note']}")
        if mono.get("conversys_db_errors"):
            lines.append(f"erros_sql: {mono['conversys_db_errors'][:2]}")

    saldo = context.get("marketplace_saldo")
    if isinstance(saldo, dict):
        lines.append(f"saldo_credito={saldo.get('credito_disponivel')!s} note={saldo.get('note', '')}")

    cesta = context.get("marketplace_cesta")
    if isinstance(cesta, list):
        lines.append(f"cesta_itens={len(cesta)}")
        for it in cesta[:12]:
            if isinstance(it, dict) and it.get("produto"):
                lines.append(f"  - {it.get('produto')} (ativo={it.get('ativo')})")

    vms = context.get("vms")
    if isinstance(vms, list):
        lines.append(f"vms_total={len(vms)}")

    rag = context.get("fastapi_rag") or {}
    chunks = rag.get("chunks") if isinstance(rag, dict) else None
    if isinstance(chunks, list) and chunks:
        lines.append(
            f"rag_base_conhecimento: {len(chunks)} trecho(s), "
            f"suficiente={rag.get('sufficient')!s}"
        )
        for i, c in enumerate(chunks[:5], 1):
            if isinstance(c, dict):
                tx = (c.get("text") or "").replace("\n", " ").strip()
                if len(tx) > 240:
                    tx = tx[:237] + "..."
                sc = c.get("score")
                lines.append(f"  rag{i} score={sc}: {tx}")

    return "\n".join(lines) if lines else "(sem resumo estruturado)"


def _rule_based_reply(message: str, context: dict[str, Any], module: str) -> str:
    intent = _detect_intent(message)
    parts: list[str] = []

    if intent in ("marketplace", "general") and module in ("marketplace", "both"):
        saldo = context.get("marketplace_saldo")
        if saldo is not None:
            if isinstance(saldo, dict):
                cred = saldo.get("credito_disponivel")
                note = saldo.get("note") or ""
                if cred is not None:
                    parts.append(f"Saldo marketplace do cliente: {cred}.")
                elif note:
                    parts.append(f"Saldo marketplace: {note}")
                else:
                    parts.append("Saldo marketplace: sem valor numerico nos dados.")
            else:
                parts.append(f"Saldo marketplace do cliente: {saldo}.")
        catalogo = context.get("marketplace_catalogo")
        if isinstance(catalogo, list):
            parts.append(f"Catalogo com {len(catalogo)} produto(s) ativo(s).")
        cesta = context.get("marketplace_cesta")
        if isinstance(cesta, list):
            if len(cesta) == 0:
                parts.append("Cesta do cliente: nenhum item retornado nos dados (lista vazia).")
            else:
                parts.append(f"Cesta do cliente: {len(cesta)} item(ns).")
                for it in cesta[:8]:
                    if isinstance(it, dict) and it.get("produto"):
                        parts.append(f"  - {it['produto']}")

    if intent in ("cloud", "general") and module in ("cloud", "both"):
        vms = context.get("vms")
        if isinstance(vms, list):
            running = sum(1 for v in vms if str(v.get("status", "")).lower() in ("running", "poweredon", "on"))
            parts.append(f"Inventario cloud: {len(vms)} VM(s), {running} em execucao.")
        elif vms:
            parts.append("Dados de VMs retornados pela API Conversys.")

    if context.get("context_errors"):
        parts.append(
            "Alguns dados nao foram carregados (verifique JWT e permissao no ambiente-conversys): "
            + "; ".join(context["context_errors"][:3])
        )

    cliente = context.get("cliente")
    if isinstance(cliente, dict) and cliente.get("nome"):
        parts.insert(0, f"Cliente: {cliente['nome']} (id {cliente.get('id', '?')}).")
    params = context.get("parametros_cliente")
    if isinstance(params, list) and params:
        parts.append(f"Parametros locais: {len(params)} registro(s) no banco deste servico.")

    rag = context.get("fastapi_rag") or {}
    chunks = rag.get("chunks") if isinstance(rag, dict) else None
    if isinstance(chunks, list) and chunks:
        parts.append(
            f"RAG cloud-copilot-service: {len(chunks)} trecho(s) "
            f"({'suficiente' if rag.get('sufficient') else 'insuficiente'})."
        )

    if not parts:
        return (
            "Sou o copilot Cloud + Marketplace. Pergunte sobre VMs, catalogo, saldo ou cesta. "
            "Configure a chave OpenAI no ParametroCliente do cliente ou OPENAI_API_KEY no servidor."
        )
    return " ".join(parts)


def _llm_prompt_consolidated_text(messages: list[dict[str, str]]) -> str:
    """Texto único para exibição (mesmas mensagens enviadas ao Chat Completions)."""
    blocks: list[str] = []
    for m in messages:
        role = (m.get("role") or "").strip().lower()
        content = (m.get("content") or "").strip()
        label = role.upper() if role else "MESSAGE"
        blocks.append(f"[{label}]\n{content}")
    return "\n\n".join(blocks)


def _llm_reply(
    message: str,
    context: dict[str, Any],
    system_prompt: str,
    *,
    cliente_id: int,
    expose_prompt: bool = False,
) -> LlmCallResult | None:
    api_key = resolve_openai_api_key(cliente_id)
    if not api_key:
        return None
    try:
        import httpx
    except ImportError:
        return None

    import json

    brief = _llm_context_brief(context)
    raw = json.dumps(context, ensure_ascii=False)
    max_json = 12000
    trimmed = raw if len(raw) <= max_json else raw[:max_json] + "\n... (truncado)"
    base_system = system_prompt or "Assistente Cloud e Marketplace Conversys."
    full_system = f"{_llm_grounding_block()}\n\n{base_system}"
    user_content = (
        f"RESUMO_DADOS:\n{brief}\n\n"
        f"Pergunta: {message}\n\n"
        f"Contexto JSON:\n{trimmed}"
    )
    messages: list[dict[str, str]] = [
        {"role": "system", "content": full_system},
        {"role": "user", "content": user_content},
    ]
    llm_model_id = resolve_cliente_openai_model_id(cliente_id)
    payload = {
        "model": llm_model_id,
        "messages": messages,
        "max_tokens": settings.COPILOT_MAX_TOKENS,
    }
    prompt_copy: list[dict[str, str]] | None = (
        [{"role": m["role"], "content": m["content"]} for m in messages] if expose_prompt else None
    )
    with httpx.Client(timeout=60.0) as client:
        r = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
    if r.status_code >= 400:
        return None
    data = r.json()
    choices = data.get("choices") or []
    if not choices:
        return None
    text = (choices[0].get("message") or {}).get("content") or ""
    if not text:
        return None
    usage = data.get("usage") or {}
    pt, ct, tt = normalize_llm_usage(
        usage.get("prompt_tokens"),
        usage.get("completion_tokens"),
        usage.get("total_tokens"),
    )
    model_id = (data.get("model") or llm_model_id or "").strip() or (llm_model_id or "unknown")
    return LlmCallResult(
        text=text,
        model=model_id,
        prompt_tokens=pt,
        completion_tokens=ct,
        total_tokens=tt,
        prompt_messages=prompt_copy,
    )


class CloudMarketplaceChatService:
    def __init__(self, bearer_token: str | None = None) -> None:
        self.api = ConversysApiClient(bearer_token=bearer_token)

    def _get_config(self, cliente_id: int) -> CopilotTenantConfig:
        cfg, _ = CopilotTenantConfig.objects.get_or_create(
            cliente_id=cliente_id,
            defaults={"module": CopilotModule.BOTH, "enabled": True},
        )
        return cfg

    def chat(
        self,
        *,
        message: str,
        cliente_id: int,
        user: AbstractBaseUser | None = None,
        session_id: int | None = None,
        module: str | None = None,
        use_conversys_engine: bool = False,
        local_only: bool = False,
        expose_llm_prompt: bool = False,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        message = (message or "").strip()
        if not message:
            return {"error": "message_required", "detail": "Envie 'message'."}

        if not settings.COPILOT_ENABLED:
            return {"error": "copilot_disabled", "detail": "Copilot desabilitado globalmente."}

        cfg = self._get_config(cliente_id)
        if not cfg.enabled:
            return {"error": "copilot_disabled", "detail": "Copilot desabilitado para este cliente."}

        mod = module or cfg.module
        if mod not in {c.value for c in CopilotModule}:
            mod = CopilotModule.BOTH

        session: CopilotSession | None = None
        if session_id:
            session = CopilotSession.objects.filter(pk=session_id, cliente_id=cliente_id).first()
        if session is None:
            session = CopilotSession.objects.create(
                cliente_id=cliente_id,
                user_id=user.pk if user and user.pk else None,
                module=mod,
                title=message[:80],
            )

        intent = _detect_intent(message)

        include_llm_prompt = bool(
            expose_llm_prompt and getattr(settings, "COPILOT_ALLOW_LLM_PROMPT_IN_RESPONSE", False)
        )

        consulted_at = timezone.now()
        user_tok = rough_token_estimate(message)
        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.USER,
            content=message,
            tokens=user_tok,
            llm_model="",
            consulted_at=consulted_at,
            metadata={"intent": intent, "token_estimate": True},
        )

        reply: str = ""
        engine_used = "rules"
        conversys_payload: Any = None
        llm_result: LlmCallResult | None = None
        credit_payload: dict[str, Any] | None = None
        machine_payload: dict[str, Any] | None = None
        context: dict[str, Any] | None = None

        credit_payload = CreditAgent().handle(
            message=message,
            cliente_id=cliente_id,
            session=session,
            user=user,
            bearer_token=self.api.token,
        )
        if credit_payload:
            reply = credit_payload.get("reply", "")
            engine_used = "credit_agent"
            intent = "credit_add"
        else:
            machine_payload = MachineAgent().handle(
                message=message,
                cliente_id=cliente_id,
                session=session,
                user=user,
                bearer_token=self.api.token,
            )
            if machine_payload:
                reply = machine_payload.get("reply", "")
                engine_used = "machine_agent"
                intent = "machine_control"
            elif local_only:
                context = build_local_context_snapshot(cliente_id, mod)
                context = merge_conversys_monolith_into_context(context, cliente_id, mod)
                context = merge_copilot_contexto_textos_into_context(context, cliente_id, mod)
                context = merge_fastapi_rag_into_context(context, message, intent=intent, module=mod)
                system = resolve_system_prompt(cliente_id)
                llm_result = _llm_reply(
                    message, context, system, cliente_id=cliente_id, expose_prompt=include_llm_prompt
                )
                if llm_result:
                    reply = llm_result.text
                    engine_used = "openai"
                else:
                    reply = _rule_based_reply(message, context, mod)
            elif use_conversys_engine and mod in ("cloud", "both"):
                try:
                    conversys_payload = self.api.cloud_copilot_chat(message, cliente_id)
                    reply = conversys_payload.get("reply") or conversys_payload.get("message") or str(conversys_payload)[:4000]
                    engine_used = "conversys_cloud_engine"
                except ConversysApiError as e:
                    reply = f"Falha ao chamar motor Conversys ({e.status_code}). Usando contexto local."
                    engine_used = "conversys_fallback"
                    context = self.api.build_context_snapshot(cliente_id, mod)
                    context = merge_conversys_monolith_into_context(context, cliente_id, mod)
                    context = merge_copilot_contexto_textos_into_context(context, cliente_id, mod)
                    context = merge_fastapi_rag_into_context(context, message, intent=intent, module=mod)
                    reply += " " + _rule_based_reply(message, context, mod)
            else:
                context = self.api.build_context_snapshot(cliente_id, mod)
                context = merge_conversys_monolith_into_context(context, cliente_id, mod)
                context = merge_copilot_contexto_textos_into_context(context, cliente_id, mod)
                context = merge_fastapi_rag_into_context(context, message, intent=intent, module=mod)
                system = resolve_system_prompt(cliente_id)
                llm_result = _llm_reply(
                    message, context, system, cliente_id=cliente_id, expose_prompt=include_llm_prompt
                )
                if llm_result:
                    reply = llm_result.text
                    engine_used = "openai"
                else:
                    reply = _rule_based_reply(message, context, mod)

        asst_meta: dict[str, Any] = {"engine": engine_used, "intent": intent}
        asst_tokens = None
        asst_pt = None
        asst_ct = None
        asst_llm = engine_used
        if llm_result:
            asst_meta["usage"] = {
                "prompt_tokens": llm_result.prompt_tokens,
                "completion_tokens": llm_result.completion_tokens,
                "total_tokens": llm_result.total_tokens,
            }
            asst_tokens = llm_result.total_tokens
            asst_pt = llm_result.prompt_tokens
            asst_ct = llm_result.completion_tokens
            asst_llm = llm_result.model

        cost_usd, price_snap = estimate_llm_cost_usd(asst_llm, asst_pt, asst_ct, at=consulted_at)
        if price_snap:
            asst_meta["pricing"] = price_snap.to_metadata()
            if cost_usd is not None:
                asst_meta["pricing"]["estimated_cost_usd"] = str(cost_usd)
        asst_meta["consulted_at"] = consulted_at.isoformat()

        llm_ctx = ""
        if llm_result and llm_result.prompt_messages:
            llm_ctx = _llm_prompt_consolidated_text(llm_result.prompt_messages)

        CopilotMessage.objects.create(
            session=session,
            role=CopilotMessage.Role.ASSISTANT,
            content=reply,
            llm_context=llm_ctx[:500000],
            tokens=asst_tokens,
            prompt_tokens=asst_pt,
            completion_tokens=asst_ct,
            llm_model=asst_llm[:128],
            consulted_at=consulted_at,
            estimated_cost_usd=cost_usd,
            metadata=asst_meta,
        )

        latency = int((time.perf_counter() - t0) * 1000)
        trace_response: dict[str, Any] = {"reply_len": len(reply), "llm_model": asst_llm}
        if llm_result and asst_meta.get("usage"):
            trace_response["usage"] = asst_meta["usage"]
        CopilotTrace.objects.create(
            cliente_id=cliente_id,
            session=session,
            endpoint="chat",
            intent=intent,
            status_code=200,
            latency_ms=latency,
            request_meta={"message_len": len(message), "module": mod, "engine": engine_used},
            response_meta=trace_response,
        )
        CopilotAuditLog.objects.create(
            cliente_id=cliente_id,
            source="chat",
            level=CopilotAuditLog.Level.INFO,
            message=f"chat cliente={cliente_id} intent={intent} engine={engine_used}",
            extra={
                "session_id": session.pk,
                "llm_model": asst_llm,
                "prompt_tokens": asst_pt,
                "completion_tokens": asst_ct,
                "total_tokens": asst_tokens,
            },
        )

        out: dict[str, Any] = {
            "session_id": session.pk,
            "cliente_id": cliente_id,
            "module": mod,
            "intent": intent,
            "engine": engine_used,
            "reply": reply,
            "conversys": conversys_payload,
            "llm_model": asst_llm,
            "usage": asst_meta.get("usage"),
        }
        if credit_payload:
            out["credit"] = {
                k: credit_payload[k]
                for k in (
                    "handled_by",
                    "credit_action",
                    "credit_pending",
                    "credit_result",
                    "credit_ui",
                    "error",
                )
                if k in credit_payload
            }
            if credit_payload.get("credit_ui"):
                out["credit_ui"] = credit_payload["credit_ui"]
        if machine_payload:
            out["machine"] = {
                k: machine_payload[k]
                for k in (
                    "handled_by",
                    "machine_action",
                    "machine_pending",
                    "machine_result",
                    "machine_ui",
                    "ssh_command",
                    "error",
                )
                if k in machine_payload
            }
            if machine_payload.get("machine_ui"):
                out["machine_ui"] = machine_payload["machine_ui"]
        if reply and context and engine_used not in ("credit_agent", "machine_agent"):
            from cloud_marketplace_copilot.services.cesta_product_ui import build_product_acquire_ui

            product_ui = build_product_acquire_ui(reply, context, cliente_id=cliente_id)
            if product_ui:
                out["product_ui"] = product_ui
        if include_llm_prompt and llm_result and llm_result.prompt_messages:
            out["llm_prompt"] = {
                "model": resolve_cliente_openai_model_id(cliente_id),
                "max_tokens": settings.COPILOT_MAX_TOKENS,
                "messages": llm_result.prompt_messages,
                "consolidated": _llm_prompt_consolidated_text(llm_result.prompt_messages),
            }
        elif expose_llm_prompt and not getattr(settings, "COPILOT_ALLOW_LLM_PROMPT_IN_RESPONSE", False):
            out["llm_prompt_note"] = (
                "COPILOT_ALLOW_LLM_PROMPT_IN_RESPONSE esta desligado no servidor; "
                "o prompt nao foi incluido na resposta."
            )
        elif include_llm_prompt and engine_used != "openai":
            out["llm_prompt_note"] = (
                "Nesta resposta o motor nao foi o OpenAI local (engine="
                f"{engine_used}); nao ha prompt Chat Completions para exibir."
            )
        return out
