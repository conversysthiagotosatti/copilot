"""Chat orchestration: RAG grounding, guardrails, prompt layering, LLM call."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import litellm

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.events.kafka_producer import KafkaEventProducer
from app.events.schemas import CopilotEventType
from app.prompts.builder import PromptBuilder, PromptLayers
from app.prompts.optimizer import compress_whitespace
from app.rag.runtime_context import build_rag_context_for_chat
from app.rag.retriever import RagRetriever
from app.schemas.rag_retrieval import RagRetrievalOutcome
from app.repositories.chat_persistence import record_chat_error
from app.schemas.chat import ChatMessage, ChatRequest, ChatResponse, ChatRole
from app.security.audit import AuditLogger
from app.security.hallucination import HallucinationGuard, insufficient_knowledge_message
from app.services.chat_background import finalize_chat_turn, schedule_finalize
from app.services.cliente_llm_config import ClienteLlmOverrides
from app.services.marketplace_credit import try_credit_interact
from app.services.marketplace_machine import try_machine_interact
from app.judge.builder import build_chat_judge_context
from app.judge.messages import judge_blocked_message
from app.services.finetuning_service import FineTuningService
from app.intent.engine import IntentEngine
from app.intent.schemas import RuntimeRoutePlan
from app.services.document_context import (
    build_document_context_block,
    documents_for_persist,
    merge_user_text_with_attachments,
    prepare_documents_for_chat,
)
from app.services.image_context import (
    PreparedImage,
    build_image_context_block,
    images_for_persist,
    pertinent_for_llm,
    prepare_and_validate_images,
)
from app.telemetry.metrics import metrics_registry

logger = get_logger(__name__)


def _extract_usage(completion: Any) -> tuple[int | None, int | None, int | None]:
    usage = getattr(completion, "usage", None)
    if usage is None and isinstance(completion, dict):
        usage = completion.get("usage")
    if usage is None:
        return None, None, None

    if isinstance(usage, dict):
        pt = usage.get("prompt_tokens")
        ct = usage.get("completion_tokens")
        tt = usage.get("total_tokens")
    else:
        pt = getattr(usage, "prompt_tokens", None)
        ct = getattr(usage, "completion_tokens", None)
        tt = getattr(usage, "total_tokens", None)
        if pt is None and hasattr(usage, "model_dump"):
            dumped = usage.model_dump()
            pt = dumped.get("prompt_tokens")
            ct = dumped.get("completion_tokens")
            tt = dumped.get("total_tokens")

    try:
        pt_i = int(pt) if pt is not None else None
        ct_i = int(ct) if ct is not None else None
        tt_i = int(tt) if tt is not None else None
    except (TypeError, ValueError):
        return None, None, None
    if tt_i is None and pt_i is not None and ct_i is not None:
        tt_i = pt_i + ct_i
    return pt_i, ct_i, tt_i


class ChatOrchestrator:
    def __init__(
        self,
        settings: Settings | None = None,
        retriever: RagRetriever | None = None,
        kafka: KafkaEventProducer | None = None,
    ) -> None:
        self._settings = settings
        self._retriever = retriever or RagRetriever(settings=settings)
        self._prompt = PromptBuilder()
        self._guard = HallucinationGuard(settings=settings)
        self._kafka = kafka
        self._intent = IntentEngine(settings=self.settings)

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    def _latest_user_text(self, messages: list[ChatMessage]) -> str:
        for m in reversed(messages):
            if m.role == ChatRole.user:
                return m.content
        return messages[-1].content

    def _resolve_api_key(self, req: ChatRequest) -> str | None:
        api_key = (req.openai_api_key or "").strip() or None
        if not api_key and req.metadata.get("openai_api_key"):
            api_key = str(req.metadata.get("openai_api_key") or "").strip() or None
        if not api_key and self.settings.openai_api_key:
            api_key = self.settings.openai_api_key.get_secret_value()
        return api_key

    def _rag_metadata_filters(self, req: ChatRequest) -> dict:
        keys = ("module", "provider", "environment", "document_type", "tags")
        filt = {k: req.metadata[k] for k in keys if req.metadata.get(k) is not None}
        filt["tenant_id"] = str(req.tenant_id)
        for k in ("pipeline_mode", "response_type", "retrieve_k", "llm_k", "governance_intent"):
            if req.metadata.get(k) is not None:
                filt[k] = req.metadata[k]
        return filt

    def _apply_performance_routing(self, req: ChatRequest, user_text: str) -> None:
        if not getattr(self.settings, "runtime_performance_enabled", True):
            return
        from app.runtime_performance.pipeline import resolve_pipeline_plan

        req.metadata = dict(req.metadata or {})
        plan = resolve_pipeline_plan(user_text, req.metadata, settings=self.settings)
        req.metadata["pipeline_mode"] = plan.mode
        req.metadata["retrieve_k"] = plan.retrieve_k
        req.metadata["llm_k"] = plan.llm_k

    async def _fetch_structured_marketplace(self, req: ChatRequest) -> dict | None:
        cliente_id = self._cliente_id_from_request(req)
        if cliente_id is None:
            return None
        from app.services.cliente_marketplace_context import fetch_marketplace_structured_context

        mod = str(req.metadata.get("module") or req.metadata.get("runtime") or "both")
        return await fetch_marketplace_structured_context(
            cliente_id,
            module=mod,
            settings=self.settings,
        )

    def _apply_structured_runtime_metadata(self, req: ChatRequest, structured: dict | None, user_text: str) -> None:
        if not structured:
            return
        from app.services.marketplace_cesta import format_marketplace_products_block

        blocks: list[str] = []
        products_block = format_marketplace_products_block(
            structured, cliente_id=structured.get("cliente_id")
        )
        if products_block:
            blocks.append(products_block)
        saldo = structured.get("marketplace_saldo")
        if isinstance(saldo, dict) and saldo.get("credito_disponivel") is not None:
            blocks.append(
                f"Dados estruturados — saldo marketplace: credito_disponivel={saldo.get('credito_disponivel')}"
            )
        if not blocks:
            return
        existing = str(req.metadata.get("runtime") or "").strip()
        merged = "\n\n".join(blocks)
        if existing:
            merged = f"{merged}\n\n{existing}"
        req.metadata["runtime"] = merged

    async def _retrieve_rag(
        self,
        req: ChatRequest,
        user_text: str,
        api_key: str | None,
        *,
        context_hints: str | None = None,
    ) -> RagRetrievalOutcome:
        from app.rag.collections import normalize_rag_collection_hint

        rag_coll = normalize_rag_collection_hint(
            req.tenant_id,
            req.metadata.get("rag_collection"),
            self.settings,
        )
        t0 = time.perf_counter()
        outcome = await self._retriever.retrieve(
            req.tenant_id,
            user_text,
            top_k=self.settings.rag_retrieve_top_k,
            collection=rag_coll,
            openai_api_key=api_key,
            multi_query=self.settings.rag_chat_multi_query,
            metadata_filters=self._rag_metadata_filters(req),
            context_hints=context_hints,
        )
        metrics_registry.rag_retrieval_latency.observe(time.perf_counter() - t0)
        if outcome.lookup.hit:
            metrics_registry.retrieval_cache_ops.labels(
                layer=outcome.lookup.cache_layer, result="hit"
            ).inc()
        return outcome

    def _build_rag_context(
        self, outcome: RagRetrievalOutcome, user_text: str
    ) -> tuple[str, list[str], dict]:
        rag_context, stats = build_rag_context_for_chat(
            outcome.chunks,
            query=user_text,
            lookup=outcome.lookup,
            settings=self.settings,
        )
        top = outcome.chunks[: self.settings.rag_llm_top_k]
        citations = [f"chunk:{i + 1}:{c.id}" for i, c in enumerate(top)]
        return rag_context, citations, stats

    async def _fetch_cliente_llm(self, req: ChatRequest) -> ClienteLlmOverrides | None:
        from app.services.cliente_llm_config import fetch_cliente_llm_config_from_marketplace

        cliente_id = self._cliente_id_from_request(req)
        if cliente_id is None:
            return None
        return await fetch_cliente_llm_config_from_marketplace(
            cliente_id, settings=self.settings
        )

    def _evaluate_intent(
        self,
        req: ChatRequest,
        user_text: str,
        cliente_llm: ClienteLlmOverrides | None = None,
    ) -> RuntimeRoutePlan:
        return self._intent.evaluate(
            req, user_text, explicit_model=req.model, cliente_llm=cliente_llm
        )

    async def _resolve_system_prompt(self, req: ChatRequest) -> str:
        meta = req.metadata or {}
        explicit = (meta.get("system_prompt") or meta.get("system") or "").strip()
        if explicit:
            return explicit

        cliente_id = self._cliente_id_from_request(req)
        if cliente_id is not None:
            from app.services.cliente_system_prompt import fetch_system_prompt_from_marketplace

            remote = await fetch_system_prompt_from_marketplace(
                cliente_id, settings=self.settings
            )
            if remote:
                return remote

        tenant_cfg = (meta.get("tenant_policy") or "").strip()
        if tenant_cfg and meta.get("use_tenant_policy_as_system"):
            return tenant_cfg

        return self._prompt.system_prompt_text()

    def _build_composed_prompt(
        self,
        req: ChatRequest,
        user_text: str,
        rag_context: str,
        plan: RuntimeRoutePlan | None = None,
        *,
        system_text: str | None = None,
    ) -> str:
        system = (system_text or "").strip() or self._prompt.system_prompt_text()
        if getattr(self.settings, "controlled_reasoning_enabled", True):
            from app.controlled_reasoning.prompts import reasoning_system_suffix

            rt = str(req.metadata.get("response_type") or "factual")
            system = f"{system.rstrip()}\n{reasoning_system_suffix(rt)}"
        tenant_policy = compress_whitespace(str(req.metadata.get("tenant_policy") or ""))
        runtime = compress_whitespace(str(req.metadata.get("runtime") or ""))
        if self.settings.rag_prompt_minimization_enabled:
            from app.prompts.prompt_minimizer import build_minimal_composed_prompt

            max_tokens = (
                plan.prompt_max_tokens_hint
                if plan and plan.prompt_max_tokens_hint
                else self.settings.prompt_max_total_tokens
            )
            composed, stats = build_minimal_composed_prompt(
                system=system,
                tenant=tenant_policy or None,
                rag=rag_context or None,
                runtime=runtime or None,
                user=user_text,
                max_total_tokens=max_tokens,
            )
            if stats.get("tokens_before", 0) > 0:
                ratio = 1.0 - (stats["tokens_after"] / max(stats["tokens_before"], 1))
                metrics_registry.prompt_token_reduction.observe(max(0.0, min(1.0, ratio)))
            return composed
        rag_first = bool(
            self.settings.rag_grounded_mode_enabled
            and (rag_context or "").strip()
        )
        composed = self._prompt.build(
            PromptLayers(
                system=system,
                tenant=tenant_policy or None,
                rag=rag_context or None,
                runtime=runtime or None,
                user=user_text,
            ),
            rag_first=rag_first,
        )
        from app.prompts.optimizer import truncate_to_token_budget

        max_tokens = (
            plan.prompt_max_tokens_hint
            if plan and plan.prompt_max_tokens_hint
            else self.settings.prompt_max_total_tokens
        )
        return truncate_to_token_budget(composed, max_tokens)

    def _cliente_id_from_request(self, req: ChatRequest) -> int | None:
        raw = req.metadata.get("cliente_id")
        if raw is not None:
            try:
                return int(raw)
            except (TypeError, ValueError):
                pass
        default = self.settings.default_cliente_id
        return int(default) if default is not None else None

    @staticmethod
    def _sanitize_reply(reply: str) -> str:
        from app.services.marketplace_cesta import sanitize_user_reply

        return sanitize_user_reply(reply)

    async def _align_reply_language(
        self,
        user_text: str,
        reply: str,
        *,
        req: ChatRequest,
        api_key: str | None,
        model: str | None = None,
    ) -> str:
        from app.services.response_language import align_reply_to_user_language

        return await align_reply_to_user_language(
            user_text,
            reply,
            model=model,
            api_key=api_key,
            settings=self.settings,
            metadata=req.metadata,
        )

    @staticmethod
    def _prepare_user_facing_reply(reply: str) -> str:
        from app.services.reply_display import strip_governance_from_reply

        return strip_governance_from_reply(reply)

    def _expose_judge_to_client(self, req: ChatRequest) -> bool:
        if (req.metadata or {}).get("expose_judge") is True:
            return True
        return bool(getattr(self.settings, "chat_expose_judge_to_client", False))

    def _client_judge_payload(
        self, req: ChatRequest, judge_result: Any
    ) -> dict[str, Any] | None:
        if not self._expose_judge_to_client(req):
            return None
        return judge_result.to_public_dict()

    def _client_gated_reason(
        self, req: ChatRequest, gated_reason: str | None
    ) -> str | None:
        if not self._expose_judge_to_client(req):
            return None
        return gated_reason

    async def _finalize_reply_for_user(
        self,
        user_text: str,
        reply: str,
        *,
        req: ChatRequest,
        api_key: str | None,
        model: str | None = None,
    ) -> str:
        aligned = await self._align_reply_language(
            user_text,
            reply,
            req=req,
            api_key=api_key,
            model=model,
        )
        return self._prepare_user_facing_reply(aligned)

    def _resolve_product_ui(
        self,
        reply: str,
        structured_ctx: dict | None,
        req: ChatRequest,
    ) -> dict | None:
        if not structured_ctx:
            return None
        cliente_id = self._cliente_id_from_request(req)
        if cliente_id is None:
            return None
        from app.services.marketplace_cesta import build_product_acquire_ui

        return build_product_acquire_ui(
            reply, structured_ctx, cliente_id=cliente_id
        )

    async def _run_judge_layer(
        self,
        req: ChatRequest,
        *,
        user_text: str,
        reply: str,
        model: str | None,
        plan: RuntimeRoutePlan | None,
        rag_chunks: list,
        citations: list[str],
        prompt_tokens: int | None,
        completion_tokens: int | None,
        total_tokens: int | None,
        trace_id: str,
        rag_context: str = "",
        api_key: str | None = None,
        regeneration_attempt: int = 0,
        rag_stats: dict | None = None,
    ):
        from app.judge.schemas import JudgeAggregateResult

        ctx = build_chat_judge_context(
            req,
            user_text=user_text,
            reply=reply,
            model=model,
            plan=plan,
            rag_chunks=rag_chunks,
            citations=citations,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            trace_id=trace_id,
        )
        ctx.metadata["regeneration_attempt"] = regeneration_attempt
        ctx.metadata["response_type"] = str(
            (req.metadata or {}).get("response_type") or "factual"
        )
        ctx.metadata["pipeline_mode"] = str((req.metadata or {}).get("pipeline_mode") or "deep")
        ctx.metadata["user_prompt"] = user_text
        ctx.metadata["llm_response"] = reply
        ctx.metadata["rag_chunk_count"] = len(rag_chunks)
        if rag_stats:
            ctx.metadata.update(
                {
                    k: v
                    for k, v in rag_stats.items()
                    if k
                    in (
                        "retrieval_quality",
                        "governance_retrieval_quality",
                        "semantic_overlap",
                        "grounding_capable_ratio",
                        "chunks_after",
                    )
                }
            )
            if "retrieval_quality" in rag_stats:
                ctx.metadata["retrieval_quality"] = rag_stats["retrieval_quality"]
        from app.judge import JudgeOrchestrator

        orchestrator = JudgeOrchestrator(self.settings)
        if getattr(self.settings, "runtime_async_deep_judge_enabled", True) and getattr(
            self.settings, "runtime_enterprise_optimization_enabled", True
        ):
            from app.enterprise_optimization.judge_async import run_judge_with_async_deep

            return await run_judge_with_async_deep(
                orchestrator, ctx, reply, settings=self.settings
            )

        result: JudgeAggregateResult = await orchestrator.evaluate(ctx)
        max_regen = int(getattr(self.settings, "runtime_perf_max_regenerations", 1))
        if result.decision.regenerate and rag_context and regeneration_attempt < max_regen:
            return reply, result, True
        if result.decision.blocked:
            return judge_blocked_message(result), result, False
        return reply, result, False

    async def _regenerate_rag_strict(
        self,
        req: ChatRequest,
        *,
        user_text: str,
        rag_context: str,
        api_key: str | None,
        plan: RuntimeRoutePlan | None,
        cliente_llm,
        vision_images,
    ) -> tuple[str, str, Any]:
        rt = str((req.metadata or {}).get("response_type") or "factual")
        if getattr(self.settings, "controlled_reasoning_enabled", True) and rt in (
            "architecture",
            "sizing",
            "recommendation",
            "best_practice",
            "troubleshooting",
        ):
            from app.controlled_reasoning.prompts import build_controlled_regeneration_user_message

            strict_user = build_controlled_regeneration_user_message(
                user_text, rag_context, response_type=rt
            )
        else:
            from app.judge.regeneration import build_strict_rag_user_message

            strict_user = build_strict_rag_user_message(user_text, rag_context)
        system_text = await self._resolve_system_prompt(req)
        composed = self._prompt.build(
            PromptLayers(
                system=system_text,
                rag=rag_context,
                user=strict_user,
            ),
            rag_first=True,
        )
        return await self._call_llm(
            req,
            composed,
            api_key,
            plan=plan,
            vision_images=vision_images,
            cliente_llm=cliente_llm,
        )

    async def _resolve_model(
        self,
        req: ChatRequest,
        plan: RuntimeRoutePlan | None = None,
        cliente_llm=None,
    ) -> str:
        if plan and plan.recommended_model:
            return plan.recommended_model
        svc = FineTuningService(settings=self.settings)
        return await svc.resolve_chat_model(
            cliente_id=self._cliente_id_from_request(req),
            explicit_model=req.model,
            cliente_llm=cliente_llm,
        )

    async def _call_llm(
        self,
        req: ChatRequest,
        composed: str,
        api_key: str | None,
        plan: RuntimeRoutePlan | None = None,
        *,
        vision_images: list[PreparedImage] | None = None,
        cliente_llm: ClienteLlmOverrides | None = None,
    ) -> tuple[str, str, Any]:
        model = await self._resolve_model(req, plan=plan, cliente_llm=cliente_llm)
        if self.settings.litellm_base_url:
            litellm.api_base = self.settings.litellm_base_url

        llm_messages: list[dict[str, Any]]
        pertinent = pertinent_for_llm(vision_images or [])
        if pertinent:
            content: list[dict[str, Any]] = [{"type": "text", "text": composed}]
            for img in pertinent[: self.settings.chat_image_max_count]:
                content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": img.data_url, "detail": "auto"},
                    }
                )
            llm_messages = [{"role": "user", "content": content}]
        else:
            llm_messages = [{"role": "user", "content": composed}]

        t0 = time.perf_counter()
        completion = await litellm.acompletion(
            model=model,
            messages=llm_messages,
            temperature=req.temperature or 0.2,
            api_key=api_key,
            max_tokens=self.settings.llm_max_output_tokens,
            timeout=self.settings.llm_request_timeout_seconds,
        )
        metrics_registry.llm_latency.observe(time.perf_counter() - t0)
        try:
            reply = completion.choices[0].message.content or ""
        except Exception:
            reply = str(completion)
        return reply, model, completion

    def _schedule_post_response(
        self,
        req: ChatRequest,
        *,
        user_text: str,
        reply: str,
        model: str | None,
        latency_ms: int,
        rag_latency_ms: int | None,
        llm_latency_ms: int | None,
        status_code: int,
        outcome: str,
        gated_reason: str | None,
        citations: list[str],
        prompt_tokens: int | None,
        completion_tokens: int | None,
        total_tokens: int | None,
        llm_context: str | None = None,
        user_images: list[dict] | None = None,
        user_documents: list[dict] | None = None,
        rag_composition: dict | None = None,
    ) -> None:
        if not (reply or gated_reason or user_images or user_documents):
            return
        kwargs = dict(
            req=req,
            user_text=user_text,
            reply=reply,
            model=model,
            latency_ms=latency_ms,
            rag_latency_ms=rag_latency_ms,
            llm_latency_ms=llm_latency_ms,
            status_code=status_code,
            outcome=outcome,
            gated_reason=gated_reason,
            citations=citations,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            llm_context=llm_context,
            user_images=user_images,
            user_documents=user_documents,
            rag_composition=rag_composition,
            settings=self.settings,
        )
        if self.settings.background_persistence_enabled:
            schedule_finalize(**kwargs)

    async def _prepare_attachments_async(
        self,
        req: ChatRequest,
        user_text: str,
        api_key: str | None,
        *,
        stream: bool = False,
    ) -> tuple[str, list, list | None, list, list | None, list]:
        prepared_images = await prepare_and_validate_images(
            req, user_text, api_key, settings=self.settings
        )
        prepared_documents = prepare_documents_for_chat(req, user_text, settings=self.settings)
        persist_images = images_for_persist(prepared_images) or None
        persist_documents = documents_for_persist(prepared_documents) or None
        img_block = build_image_context_block(prepared_images)
        doc_block = build_document_context_block(prepared_documents)
        user_text_llm = merge_user_text_with_attachments(
            user_text, image_block=img_block, document_block=doc_block
        )
        if stream:
            image_validations = [p.validation.model_dump() for p in prepared_images]
            document_validations = [p.validation.model_dump() for p in prepared_documents]
        else:
            image_validations = [p.validation for p in prepared_images]
            document_validations = [p.validation for p in prepared_documents]
        return (
            user_text_llm,
            image_validations,
            persist_images,
            document_validations,
            persist_documents,
            prepared_images,
        )

    async def handle(self, req: ChatRequest) -> ChatResponse:
        start = time.perf_counter()
        citations: list[str] = []
        user_text = self._latest_user_text(req.messages)
        reply = ""
        model: str | None = None
        gated_reason: str | None = None
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        total_tokens: int | None = None
        status_code = 200
        outcome = "success"
        persisted = False
        rag_latency_ms: int | None = None
        llm_latency_ms: int | None = None

        try:
            rag_context = ""
            llm_context_saved = ""
            api_key = self._resolve_api_key(req)
            (
                user_text_llm,
                image_validations,
                persist_images,
                document_validations,
                persist_documents,
                prepared_images,
            ) = await self._prepare_attachments_async(req, user_text, api_key)

            cliente_llm = await self._fetch_cliente_llm(req)
            plan = self._evaluate_intent(
                req, user_text_llm or user_text, cliente_llm=cliente_llm
            )

            cliente_raw = req.metadata.get("cliente_id")
            if cliente_raw is None and self.settings.default_cliente_id is not None:
                cliente_raw = self.settings.default_cliente_id
            cliente_id = None
            if cliente_raw is not None:
                try:
                    cliente_id = int(cliente_raw)
                except (TypeError, ValueError):
                    cliente_id = None
                if cliente_id:
                    credit_hit = await try_credit_interact(
                        message=user_text,
                        cliente_id=cliente_id,
                        external_session_id=req.session_id,
                        module=str(req.metadata.get("module") or "") or None,
                        settings=self.settings,
                    )
                    if credit_hit:
                        reply = str(credit_hit.get("reply") or "")
                        reply = await self._finalize_reply_for_user(
                            user_text_llm or user_text,
                            reply,
                            req=req,
                            api_key=api_key,
                        )
                        credit_meta = credit_hit.get("credit") if isinstance(credit_hit.get("credit"), dict) else None
                        credit_ui = (
                            (credit_meta or {}).get("credit_ui")
                            if isinstance(credit_meta, dict)
                            else None
                        )
                        if credit_ui and isinstance(credit_ui, dict):
                            credit_ui = {
                                **credit_ui,
                                "external_session_id": credit_ui.get("external_session_id")
                                or req.session_id,
                                "cliente_id": credit_ui.get("cliente_id") or cliente_id,
                            }
                        resp = ChatResponse(
                            tenant_id=req.tenant_id,
                            session_id=req.session_id,
                            reply=reply,
                            model_used="credit_agent",
                            citations=[],
                            intent={"intent": "credit_add", "engine": "credit_agent"},
                            image_validations=image_validations,
                            document_validations=document_validations,
                            credit=credit_meta,
                            credit_ui=credit_ui,
                        )
                        self._schedule_post_response(
                            req,
                            user_text=user_text,
                            reply=reply,
                            model="credit_agent",
                            latency_ms=int((time.perf_counter() - start) * 1000),
                            rag_latency_ms=None,
                            llm_latency_ms=None,
                            status_code=200,
                            outcome="success",
                            gated_reason=None,
                            citations=[],
                            prompt_tokens=None,
                            completion_tokens=None,
                            total_tokens=None,
                            user_images=persist_images,
                            user_documents=persist_documents,
                        )
                        return resp

                    machine_hit = await try_machine_interact(
                        message=user_text,
                        cliente_id=cliente_id,
                        external_session_id=req.session_id,
                        module=str(req.metadata.get("module") or "") or None,
                        settings=self.settings,
                    )
                    if machine_hit:
                        reply = str(machine_hit.get("reply") or "")
                        reply = await self._finalize_reply_for_user(
                            user_text_llm or user_text,
                            reply,
                            req=req,
                            api_key=api_key,
                        )
                        machine_meta = (
                            machine_hit.get("machine")
                            if isinstance(machine_hit.get("machine"), dict)
                            else None
                        )
                        machine_ui = (
                            (machine_meta or {}).get("machine_ui")
                            if isinstance(machine_meta, dict)
                            else None
                        )
                        if machine_ui and isinstance(machine_ui, dict):
                            machine_ui = {
                                **machine_ui,
                                "external_session_id": machine_ui.get("external_session_id")
                                or req.session_id,
                                "cliente_id": machine_ui.get("cliente_id") or cliente_id,
                            }
                        resp = ChatResponse(
                            tenant_id=req.tenant_id,
                            session_id=req.session_id,
                            reply=reply,
                            model_used="machine_agent",
                            citations=[],
                            intent={"intent": "machine_control", "engine": "machine_agent"},
                            image_validations=image_validations,
                            document_validations=document_validations,
                            machine=machine_meta,
                            machine_ui=machine_ui,
                        )
                        self._schedule_post_response(
                            req,
                            user_text=user_text,
                            reply=reply,
                            model="machine_agent",
                            latency_ms=int((time.perf_counter() - start) * 1000),
                            rag_latency_ms=None,
                            llm_latency_ms=None,
                            status_code=200,
                            outcome="success",
                            gated_reason=None,
                            citations=[],
                            prompt_tokens=None,
                            completion_tokens=None,
                            total_tokens=None,
                            user_images=persist_images,
                            user_documents=persist_documents,
                        )
                        return resp

            if plan.blocked:
                metrics_registry.chat_requests.labels(outcome="intent_blocked").inc()
                reply = await self._finalize_reply_for_user(
                    user_text_llm or user_text,
                    IntentEngine.security_block_message(),
                    req=req,
                    api_key=api_key,
                )
                gated_reason = plan.block_reason or "intent_security"
                outcome = "blocked"
                resp = ChatResponse(
                    tenant_id=req.tenant_id,
                    session_id=req.session_id,
                    reply=reply,
                    model_used=None,
                    citations=[],
                    gated_reason=self._client_gated_reason(req, gated_reason),
                    intent=plan.to_public_dict(),
                    image_validations=image_validations,
                    document_validations=document_validations,
                )
                self._schedule_post_response(
                    req,
                    user_text=user_text,
                    reply=reply,
                    model=None,
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    rag_latency_ms=None,
                    llm_latency_ms=None,
                    status_code=200,
                    outcome=outcome,
                    gated_reason=gated_reason,
                    citations=[],
                    prompt_tokens=None,
                    completion_tokens=None,
                    total_tokens=None,
                    user_images=persist_images,
                    user_documents=persist_documents,
                )
                return resp

            if getattr(self.settings, "controlled_reasoning_enabled", True):
                from app.controlled_reasoning.classifier import classify_response_type

                req.metadata = dict(req.metadata or {})
                req.metadata["response_type"] = classify_response_type(
                    user_text_llm or user_text, metadata=req.metadata
                )

            self._apply_performance_routing(req, user_text_llm or user_text)

            if self.settings.rag_force_retrieval_first and req.use_rag:
                plan.requires_rag = True
            use_rag = plan.requires_rag
            rag_chunks_for_judge: list = []
            rag_stats: dict = {}
            if use_rag and req.use_rag is False and not req.metadata.get("force_rag"):
                use_rag = False
            elif not use_rag and req.use_rag:
                metrics_registry.intent_retrieval_saved.inc()

            structured_ctx: dict | None = None
            cliente_id = self._cliente_id_from_request(req)
            if cliente_id is not None:
                structured_ctx = await self._fetch_structured_marketplace(req)
                self._apply_structured_runtime_metadata(req, structured_ctx, user_text)

            if use_rag:
                from app.services.marketplace_cesta import (
                    build_retrieval_hints_from_structured,
                    format_marketplace_products_block,
                    get_cesta_items,
                    has_marketplace_product_data,
                    is_cesta_query,
                    merge_products_into_rag_context,
                    reply_from_cesta,
                )

                hints = build_retrieval_hints_from_structured(structured_ctx) if structured_ctx else None
                t_rag = time.perf_counter()
                rag_outcome = await self._retrieve_rag(req, user_text, api_key, context_hints=hints)
                rag_latency_ms = int((time.perf_counter() - t_rag) * 1000)
                suff = self._guard.evaluate(rag_outcome.chunks)
                low_confidence = False
                if getattr(self.settings, "runtime_low_confidence_mode_enabled", True):
                    from app.enterprise_optimization.low_confidence import (
                        should_use_low_confidence_response,
                    )

                    low_confidence = should_use_low_confidence_response(
                        rag_outcome.chunks,
                        requires_rag=bool(plan.requires_rag),
                        settings=self.settings,
                        query=user_text,
                        response_type=str(req.metadata.get("response_type") or ""),
                    )
                cesta_items = get_cesta_items(structured_ctx) if structured_ctx else []
                cesta_query = is_cesta_query(user_text)
                has_products = has_marketplace_product_data(structured_ctx)

                if (
                    not suff.sufficient
                    and structured_ctx is not None
                    and (cesta_query or has_products)
                ):
                    rag_context = format_marketplace_products_block(
                        structured_ctx, cliente_id=cliente_id
                    )
                    if rag_outcome.chunks:
                        partial_ctx, citations, rag_stats = self._build_rag_context(
                            rag_outcome, user_text
                        )
                        rag_context = merge_products_into_rag_context(
                            partial_ctx, structured_ctx, cliente_id=cliente_id
                        )
                        rag_chunks_for_judge = list(rag_outcome.chunks)
                        rag_stats["gate_bypass"] = suff.reason
                        rag_stats["from_structured_products"] = True
                    else:
                        citations = ["structured:marketplace_produtos"]
                        rag_chunks_for_judge = []
                        rag_stats = {
                            "from_structured_products": True,
                            "gate_bypass": suff.reason,
                        }
                    metrics_registry.chat_requests.labels(outcome="structured_cesta").inc()
                elif not suff.sufficient or low_confidence:
                    metrics_registry.chat_requests.labels(outcome="gated").inc()
                    gated_reason = suff.reason or (
                        "low_confidence" if low_confidence else None
                    )
                    if cesta_query and structured_ctx is not None:
                        reply = reply_from_cesta(cesta_items, cliente_id=cliente_id)
                        outcome = "success"
                    else:
                        from app.enterprise_optimization.low_confidence import (
                            low_confidence_message,
                        )

                        reply = (
                            low_confidence_message()
                            if low_confidence
                            else insufficient_knowledge_message()
                        )
                        outcome = "blocked"
                    reply = await self._finalize_reply_for_user(
                        user_text_llm or user_text,
                        reply,
                        req=req,
                        api_key=api_key,
                    )
                    AuditLogger.record(
                        "chat_gated_rag",
                        tenant_id=req.tenant_id,
                        resource="chat",
                        outcome=outcome,
                        meta={"reason": suff.reason, "cesta_query": cesta_query},
                    )
                    if outcome == "blocked":
                        resp = ChatResponse(
                            tenant_id=req.tenant_id,
                            session_id=req.session_id,
                            reply=reply,
                            model_used=None,
                            citations=[],
                            gated_reason=self._client_gated_reason(req, gated_reason),
                        )
                        self._schedule_post_response(
                            req,
                            user_text=user_text,
                            reply=reply,
                            model=None,
                            latency_ms=int((time.perf_counter() - start) * 1000),
                            rag_latency_ms=rag_latency_ms,
                            llm_latency_ms=None,
                            status_code=200,
                            outcome=outcome,
                            gated_reason=gated_reason,
                            citations=[],
                            prompt_tokens=None,
                            completion_tokens=None,
                            total_tokens=None,
                        )
                        return resp
                    resp = ChatResponse(
                        tenant_id=req.tenant_id,
                        session_id=req.session_id,
                        reply=reply,
                        model_used=None,
                        citations=["structured:marketplace_cesta"],
                    )
                    self._schedule_post_response(
                        req,
                        user_text=user_text,
                        reply=reply,
                        model=None,
                        latency_ms=int((time.perf_counter() - start) * 1000),
                        rag_latency_ms=rag_latency_ms,
                        llm_latency_ms=None,
                        status_code=200,
                        outcome="success",
                        gated_reason=None,
                        citations=["structured:marketplace_cesta"],
                        prompt_tokens=None,
                        completion_tokens=None,
                        total_tokens=None,
                    )
                    return resp
                else:
                    rag_context, citations, rag_stats = self._build_rag_context(rag_outcome, user_text)
                    rag_chunks_for_judge = list(rag_outcome.chunks)
                    if structured_ctx and has_products:
                        rag_context = merge_products_into_rag_context(
                            rag_context, structured_ctx, cliente_id=cliente_id
                        )
                        if "structured:marketplace_produtos" not in citations:
                            citations = ["structured:marketplace_produtos", *citations]

            if plan.requires_workflow and plan.workflow_id:
                self._schedule_workflow(req, plan)

            system_text = await self._resolve_system_prompt(req)
            composed = self._build_composed_prompt(
                req,
                user_text_llm,
                rag_context,
                plan=plan,
                system_text=system_text,
            )
            if plan.requires_tools and plan.requires_approval and plan.suggested_tools:
                composed = (
                    f"[Intent: ação com ferramentas — aprovação pode ser necessária]\n{composed}"
                )
            t_llm = time.perf_counter()
            reply, model, completion = await self._call_llm(
                req,
                composed,
                api_key,
                plan=plan,
                vision_images=prepared_images,
                cliente_llm=cliente_llm,
            )
            llm_context_saved = composed
            llm_latency_ms = int((time.perf_counter() - t_llm) * 1000)
            prompt_tokens, completion_tokens, total_tokens = _extract_usage(completion)

            trace_id = f"copilot-{req.session_id}-{int(time.time())}"
            regen_attempt = 0
            while True:
                reply, judge_result, should_regen = await self._run_judge_layer(
                    req,
                    user_text=user_text_llm or user_text,
                    reply=reply,
                    model=model,
                    plan=plan,
                    rag_chunks=rag_chunks_for_judge,
                    citations=citations,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    trace_id=trace_id,
                    rag_context=rag_context,
                    api_key=api_key,
                    regeneration_attempt=regen_attempt,
                    rag_stats=rag_stats,
                )
                max_regen = int(getattr(self.settings, "runtime_perf_max_regenerations", 1))
                if (
                    should_regen
                    and self.settings.judge_regenerate_on_low_groundedness
                    and rag_context
                    and regen_attempt < max_regen
                ):
                    regen_attempt += 1
                    from app.runtime_performance.metrics import record_regeneration_count

                    record_regeneration_count()
                    metrics_registry.chat_requests.labels(outcome="regenerate").inc()
                    if getattr(self.settings, "rag_governance_enabled", True):
                        if getattr(
                            self.settings, "runtime_enterprise_optimization_enabled", True
                        ):
                            from app.enterprise_optimization.regeneration import (
                                enterprise_regeneration_retrieve,
                            )

                            regen_fn = enterprise_regeneration_retrieve
                        else:
                            from app.rag.governance.regeneration import regeneration_retrieve

                            regen_fn = regeneration_retrieve

                        meta = self._rag_metadata_filters(req)
                        meta["rag_grounding_only"] = True
                        meta["rag_regeneration_boost"] = True
                        regen_chunks = await asyncio.to_thread(
                            regen_fn,
                            req.tenant_id,
                            user_text_llm or user_text,
                            metadata_filters=meta,
                            context_hints=hints,
                            openai_api_key=api_key,
                            settings=self.settings,
                        )
                        if regen_chunks:
                            from app.schemas.rag_retrieval import RagRetrievalOutcome

                            rag_outcome = RagRetrievalOutcome(chunks=regen_chunks)
                            rag_context, citations, rag_stats = self._build_rag_context(
                                rag_outcome, user_text
                            )
                            rag_chunks_for_judge = list(regen_chunks)
                            rag_stats["governance_regeneration"] = True
                    reply, model, completion = await self._regenerate_rag_strict(
                        req,
                        user_text=user_text_llm or user_text,
                        rag_context=rag_context,
                        api_key=api_key,
                        plan=plan,
                        cliente_llm=cliente_llm,
                        vision_images=prepared_images,
                    )
                    prompt_tokens, completion_tokens, total_tokens = _extract_usage(completion)
                    continue
                break
            reply = self._sanitize_reply(reply)
            if getattr(self.settings, "controlled_reasoning_enabled", True) and getattr(
                self.settings, "controlled_reasoning_append_footer", True
            ):
                from app.controlled_reasoning.assumptions import append_controlled_footer

                rt = str((req.metadata or {}).get("response_type") or "factual")
                g_score = float(getattr(judge_result.groundedness, "groundedness_score", 0) or 0)
                reply = append_controlled_footer(
                    reply,
                    response_type=rt,
                    groundedness=g_score,
                    has_rag=bool(rag_chunks_for_judge),
                )
            reply = await self._finalize_reply_for_user(
                user_text_llm or user_text,
                reply,
                req=req,
                api_key=api_key,
                model=model,
            )
            if judge_result.decision.blocked:
                metrics_registry.chat_requests.labels(outcome="judge_blocked").inc()
                outcome = "judge_blocked"
                gated_reason = ",".join(judge_result.decision.block_reasons[:3])
            else:
                metrics_registry.chat_requests.labels(outcome="success").inc()

            if self._kafka and not self.settings.kafka_fire_and_forget:
                await self._kafka.publish(
                    CopilotEventType.chat_message,
                    req.tenant_id,
                    {"session_id": req.session_id, "model": model, "citations": citations},
                )
            elif self._kafka:
                asyncio.create_task(
                    self._kafka.publish(
                        CopilotEventType.chat_message,
                        req.tenant_id,
                        {"session_id": req.session_id, "model": model, "citations": citations},
                    )
                )

            AuditLogger.record(
                "chat_completed",
                tenant_id=req.tenant_id,
                resource="chat",
                meta={"session_id": req.session_id, "model": model},
            )

            judge_gated = judge_result.decision.blocked
            rag_composition_payload = None
            if use_rag or rag_chunks_for_judge:
                from app.rag.composition import build_rag_composition_snapshot

                rag_composition_payload = build_rag_composition_snapshot(
                    use_rag=bool(use_rag),
                    rag_context=rag_context,
                    citations=citations,
                    chunks=rag_chunks_for_judge,
                    rag_stats=rag_stats,
                    rag_latency_ms=rag_latency_ms,
                    llm_latency_ms=llm_latency_ms,
                    judge=judge_result.to_public_dict(),
                    gated_reason=gated_reason if judge_gated else None,
                    regeneration_attempts=regen_attempt,
                    intent=plan.to_public_dict(),
                )
            product_ui = (
                None
                if judge_gated
                else self._resolve_product_ui(reply, structured_ctx, req)
            )
            resp = ChatResponse(
                tenant_id=req.tenant_id,
                session_id=req.session_id,
                reply=reply,
                model_used=model,
                citations=citations,
                gated_reason=self._client_gated_reason(req, gated_reason if judge_gated else None),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                intent=plan.to_public_dict(),
                image_validations=image_validations,
                document_validations=document_validations,
                judge=self._client_judge_payload(req, judge_result),
                product_ui=product_ui,
            )
            self._schedule_post_response(
                req,
                user_text=user_text,
                reply=reply,
                model=model,
                latency_ms=int((time.perf_counter() - start) * 1000),
                rag_latency_ms=rag_latency_ms,
                llm_latency_ms=llm_latency_ms,
                status_code=status_code,
                outcome=outcome if outcome != "judge_blocked" else "blocked",
                gated_reason=gated_reason if judge_gated else None,
                citations=citations,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                llm_context=llm_context_saved,
                user_images=persist_images,
                user_documents=persist_documents,
                rag_composition=rag_composition_payload,
            )
            return resp
        except Exception as exc:
            logger.exception("chat_failed", tenant_id=str(req.tenant_id))
            metrics_registry.chat_requests.labels(outcome="error").inc()
            status_code = 503
            outcome = "error"
            await record_chat_error(
                req,
                user_text=user_text,
                latency_ms=int((time.perf_counter() - start) * 1000),
                error=str(exc),
                status_code=status_code,
            )
            persisted = True
            raise exc
        finally:
            if not persisted and not self.settings.background_persistence_enabled:
                latency_ms = int((time.perf_counter() - start) * 1000)
                if reply or gated_reason:
                    await finalize_chat_turn(
                        req=req,
                        user_text=user_text,
                        reply=reply,
                        model=model,
                        latency_ms=latency_ms,
                        rag_latency_ms=rag_latency_ms,
                        llm_latency_ms=llm_latency_ms,
                        status_code=status_code,
                        outcome=outcome,
                        gated_reason=gated_reason,
                        citations=citations,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        total_tokens=total_tokens,
                        settings=self.settings,
                    )

    async def handle_stream(self, req: ChatRequest) -> AsyncIterator[str]:
        """Server-Sent Events: status + token deltas + final metadata."""
        start = time.perf_counter()
        user_text = self._latest_user_text(req.messages)
        api_key = self._resolve_api_key(req)
        citations: list[str] = []
        reply_parts: list[str] = []
        model: str | None = None
        prompt_tokens: int | None = None
        completion_tokens: int | None = None
        total_tokens: int | None = None

        yield _sse("status", {"phase": "started"})

        rag_latency_ms: int | None = None
        llm_latency_ms: int | None = None
        try:
            rag_context = ""
            (
                user_text_llm,
                image_validations,
                persist_images,
                document_validations,
                persist_documents,
                prepared_images,
            ) = await self._prepare_attachments_async(req, user_text, api_key, stream=True)
            if prepared_images:
                yield _sse("status", {"phase": "images_validated", "images": image_validations})
            if document_validations:
                yield _sse(
                    "status",
                    {"phase": "documents_validated", "documents": document_validations},
                )

            cliente_llm = await self._fetch_cliente_llm(req)
            plan = self._evaluate_intent(
                req, user_text_llm or user_text, cliente_llm=cliente_llm
            )
            yield _sse("status", {"phase": "intent", "intent": plan.to_public_dict()})

            if plan.blocked:
                reply = await self._finalize_reply_for_user(
                    user_text_llm or user_text,
                    IntentEngine.security_block_message(),
                    req=req,
                    api_key=api_key,
                )
                yield _sse("token", {"text": reply})
                done_early: dict[str, Any] = {"intent": plan.to_public_dict()}
                client_gated = self._client_gated_reason(req, plan.block_reason)
                if client_gated:
                    done_early["gated_reason"] = client_gated
                yield _sse("done", done_early)
                self._schedule_post_response(
                    req,
                    user_text=user_text,
                    reply=reply,
                    model=None,
                    latency_ms=int((time.perf_counter() - start) * 1000),
                    rag_latency_ms=None,
                    llm_latency_ms=None,
                    status_code=200,
                    outcome="blocked",
                    gated_reason=plan.block_reason,
                    citations=[],
                    prompt_tokens=None,
                    completion_tokens=None,
                    total_tokens=None,
                    user_images=persist_images,
                    user_documents=persist_documents,
                )
                return

            if getattr(self.settings, "controlled_reasoning_enabled", True):
                from app.controlled_reasoning.classifier import classify_response_type

                req.metadata = dict(req.metadata or {})
                req.metadata["response_type"] = classify_response_type(
                    user_text_llm or user_text, metadata=req.metadata
                )

            self._apply_performance_routing(req, user_text_llm or user_text)

            if self.settings.rag_force_retrieval_first and req.use_rag:
                plan.requires_rag = True
            use_rag = plan.requires_rag
            rag_chunks_for_judge: list = []
            rag_stats: dict = {}
            rag_context = ""
            citations: list[str] = []
            stream_cliente_id = self._cliente_id_from_request(req)
            structured_ctx: dict | None = None
            if stream_cliente_id is not None:
                structured_ctx = await self._fetch_structured_marketplace(req)
                self._apply_structured_runtime_metadata(req, structured_ctx, user_text_llm or user_text)

            if not use_rag and req.use_rag:
                metrics_registry.intent_retrieval_saved.inc()

            if use_rag:
                from app.services.marketplace_cesta import (
                    build_retrieval_hints_from_structured,
                    format_marketplace_products_block,
                    get_cesta_items,
                    has_marketplace_product_data,
                    is_cesta_query,
                    merge_products_into_rag_context,
                    reply_from_cesta,
                )

                hints = build_retrieval_hints_from_structured(structured_ctx) if structured_ctx else None
                yield _sse("status", {"phase": "rag_retrieval"})
                t_rag = time.perf_counter()
                outcome = await self._retrieve_rag(
                    req, user_text_llm or user_text, api_key, context_hints=hints
                )
                rag_latency_ms = int((time.perf_counter() - t_rag) * 1000)
                suff = self._guard.evaluate(outcome.chunks)
                low_confidence = False
                if getattr(self.settings, "runtime_low_confidence_mode_enabled", True):
                    from app.enterprise_optimization.low_confidence import (
                        should_use_low_confidence_response,
                    )

                    rq = None
                    if outcome.chunks:
                        avg = sum(c.score for c in outcome.chunks) / len(outcome.chunks)
                        rq = float(avg)
                    low_confidence = should_use_low_confidence_response(
                        outcome.chunks,
                        requires_rag=True,
                        retrieval_quality=rq,
                        settings=self.settings,
                        query=user_text_llm or user_text,
                        response_type=str(req.metadata.get("response_type") or ""),
                    )
                cesta_items = get_cesta_items(structured_ctx) if structured_ctx else []
                cesta_query = is_cesta_query(user_text_llm or user_text)
                has_products = has_marketplace_product_data(structured_ctx)

                if (
                    not suff.sufficient
                    and structured_ctx is not None
                    and (cesta_query or has_products)
                ):
                    rag_context = format_marketplace_products_block(
                        structured_ctx, cliente_id=stream_cliente_id
                    )
                    if outcome.chunks:
                        partial_ctx, citations, rag_stats = self._build_rag_context(
                            outcome, user_text_llm or user_text
                        )
                        rag_context = merge_products_into_rag_context(
                            partial_ctx, structured_ctx, cliente_id=stream_cliente_id
                        )
                        rag_chunks_for_judge = list(outcome.chunks)
                        rag_stats["gate_bypass"] = suff.reason
                        rag_stats["from_structured_products"] = True
                    else:
                        citations = ["structured:marketplace_produtos"]
                        rag_stats = {
                            "from_structured_products": True,
                            "gate_bypass": suff.reason,
                        }
                elif not suff.sufficient or low_confidence:
                    if cesta_query and structured_ctx is not None:
                        reply = reply_from_cesta(cesta_items, cliente_id=stream_cliente_id)
                    else:
                        from app.enterprise_optimization.low_confidence import (
                            low_confidence_message,
                        )

                        reply = (
                            low_confidence_message()
                            if low_confidence
                            else insufficient_knowledge_message()
                        )
                    reply = await self._finalize_reply_for_user(
                        user_text_llm or user_text,
                        reply,
                        req=req,
                        api_key=api_key,
                    )
                    yield _sse("token", {"text": reply})
                    rag_done: dict[str, Any] = {
                        "citations": ["structured:marketplace_cesta"] if cesta_query else [],
                    }
                    if not cesta_query:
                        client_gated = self._client_gated_reason(
                            req,
                            "low_confidence" if low_confidence else suff.reason,
                        )
                        if client_gated:
                            rag_done["gated_reason"] = client_gated
                    yield _sse("done", rag_done)
                    self._schedule_post_response(
                        req,
                        user_text=user_text,
                        reply=reply,
                        model=None,
                        latency_ms=int((time.perf_counter() - start) * 1000),
                        rag_latency_ms=rag_latency_ms,
                        llm_latency_ms=None,
                        status_code=200,
                        outcome="success" if cesta_query else "blocked",
                        gated_reason=None if cesta_query else suff.reason,
                        citations=["structured:marketplace_cesta"] if cesta_query else [],
                        prompt_tokens=None,
                        completion_tokens=None,
                        total_tokens=None,
                        user_images=persist_images,
                        user_documents=persist_documents,
                    )
                    return
                else:
                    rag_context, citations, rag_stats = self._build_rag_context(
                        outcome, user_text_llm or user_text
                    )
                    rag_chunks_for_judge = list(outcome.chunks)
                    if structured_ctx and has_products:
                        rag_context = merge_products_into_rag_context(
                            rag_context, structured_ctx, cliente_id=stream_cliente_id
                        )
                        if "structured:marketplace_produtos" not in citations:
                            citations = ["structured:marketplace_produtos", *citations]
                if plan.requires_workflow and plan.workflow_id:
                    self._schedule_workflow(req, plan)
                yield _sse(
                    "status",
                    {
                        "phase": "rag_ready",
                        "chunks": len(outcome.chunks),
                        "cache_hit": outcome.cache_hit,
                        "cache_layer": outcome.lookup.cache_layer,
                        "similarity": outcome.lookup.similarity_score,
                    },
                )

            system_text = await self._resolve_system_prompt(req)
            composed = self._build_composed_prompt(
                req, user_text_llm, rag_context, plan=plan, system_text=system_text
            )
            model = await self._resolve_model(req, plan=plan, cliente_llm=cliente_llm)
            if self.settings.litellm_base_url:
                litellm.api_base = self.settings.litellm_base_url

            yield _sse("status", {"phase": "llm_streaming", "model": model})
            t_llm = time.perf_counter()
            pertinent = pertinent_for_llm(prepared_images)
            if pertinent:
                content: list[dict[str, Any]] = [{"type": "text", "text": composed}]
                for img in pertinent[: self.settings.chat_image_max_count]:
                    content.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": img.data_url, "detail": "auto"},
                        }
                    )
                stream_messages: list[dict[str, Any]] = [{"role": "user", "content": content}]
            else:
                stream_messages = [{"role": "user", "content": composed}]
            stream = await litellm.acompletion(
                model=model,
                messages=stream_messages,
                temperature=req.temperature or 0.2,
                api_key=api_key,
                max_tokens=self.settings.llm_max_output_tokens,
                timeout=self.settings.llm_request_timeout_seconds,
                stream=True,
            )
            async for chunk in stream:
                try:
                    delta = chunk.choices[0].delta.content or ""
                except Exception:
                    delta = ""
                if delta:
                    reply_parts.append(delta)
                    yield _sse("token", {"text": delta})
            reply = "".join(reply_parts)
            llm_latency_ms = int((time.perf_counter() - t_llm) * 1000)
            metrics_registry.llm_latency.observe(llm_latency_ms / 1000.0)
            prompt_tokens, completion_tokens, total_tokens = None, None, None

            trace_id = f"copilot-{req.session_id}-{int(time.time())}"
            stream_outcome = "success"
            stream_gated: str | None = None
            regen_attempt = 0
            while True:
                reply, judge_result, should_regen = await self._run_judge_layer(
                    req,
                    user_text=user_text_llm or user_text,
                    reply=reply,
                    model=model,
                    plan=plan,
                    rag_chunks=rag_chunks_for_judge,
                    citations=citations,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=total_tokens,
                    trace_id=trace_id,
                    rag_context=rag_context,
                    api_key=api_key,
                    regeneration_attempt=regen_attempt,
                    rag_stats=rag_stats,
                )
                max_regen = int(getattr(self.settings, "runtime_perf_max_regenerations", 1))
                if (
                    should_regen
                    and self.settings.judge_regenerate_on_low_groundedness
                    and rag_context
                    and regen_attempt < max_regen
                ):
                    regen_attempt += 1
                    from app.runtime_performance.metrics import record_regeneration_count

                    record_regeneration_count()
                    reply, model, _completion = await self._regenerate_rag_strict(
                        req,
                        user_text=user_text_llm or user_text,
                        rag_context=rag_context,
                        api_key=api_key,
                        plan=plan,
                        cliente_llm=cliente_llm,
                        vision_images=prepared_images,
                    )
                    yield _sse("status", {"phase": "judge_regenerate"})
                    continue
                break
            reply = self._sanitize_reply(reply)
            if getattr(self.settings, "controlled_reasoning_enabled", True) and getattr(
                self.settings, "controlled_reasoning_append_footer", True
            ):
                from app.controlled_reasoning.assumptions import append_controlled_footer

                rt = str((req.metadata or {}).get("response_type") or "factual")
                g_score = float(getattr(judge_result.groundedness, "groundedness_score", 0) or 0)
                reply = append_controlled_footer(
                    reply,
                    response_type=rt,
                    groundedness=g_score,
                    has_rag=bool(rag_chunks_for_judge),
                )
            reply = await self._finalize_reply_for_user(
                user_text_llm or user_text,
                reply,
                req=req,
                api_key=api_key,
                model=model,
            )
            if judge_result.decision.blocked:
                stream_outcome = "blocked"
                stream_gated = ",".join(judge_result.decision.block_reasons[:3])
                blocked_status: dict[str, Any] = {"phase": "judge_blocked"}
                client_judge = self._client_judge_payload(req, judge_result)
                if client_judge is not None:
                    blocked_status["judge"] = client_judge
                yield _sse("status", blocked_status)

            product_ui = (
                None
                if stream_outcome == "blocked"
                else self._resolve_product_ui(reply, structured_ctx, req)
            )
            done_payload: dict[str, Any] = {
                "reply": reply,
                "model": model,
                "citations": citations,
                "product_ui": product_ui,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            }
            done_payload["intent"] = plan.to_public_dict()
            done_payload["image_validations"] = image_validations
            done_payload["document_validations"] = document_validations
            client_judge = self._client_judge_payload(req, judge_result)
            if client_judge is not None:
                done_payload["judge"] = client_judge
            client_gated = self._client_gated_reason(req, stream_gated)
            if client_gated:
                done_payload["gated_reason"] = client_gated
            if rag_latency_ms is not None:
                done_payload["rag_latency_ms"] = rag_latency_ms
            done_payload["llm_latency_ms"] = llm_latency_ms
            yield _sse("done", done_payload)
            stream_rag_composition = None
            if use_rag or rag_chunks_for_judge:
                from app.rag.composition import build_rag_composition_snapshot

                stream_rag_composition = build_rag_composition_snapshot(
                    use_rag=bool(use_rag),
                    rag_context=rag_context,
                    citations=citations,
                    chunks=rag_chunks_for_judge,
                    rag_stats=rag_stats,
                    rag_latency_ms=rag_latency_ms,
                    llm_latency_ms=llm_latency_ms,
                    judge=judge_result.to_public_dict(),
                    gated_reason=stream_gated,
                    regeneration_attempts=regen_attempt,
                    intent=plan.to_public_dict(),
                )
            self._schedule_post_response(
                req,
                user_text=user_text,
                reply=reply,
                model=model,
                latency_ms=int((time.perf_counter() - start) * 1000),
                rag_latency_ms=rag_latency_ms,
                llm_latency_ms=llm_latency_ms,
                status_code=200,
                outcome=stream_outcome,
                gated_reason=stream_gated,
                citations=citations,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                llm_context=composed,
                user_images=persist_images,
                user_documents=persist_documents,
                rag_composition=stream_rag_composition,
            )
        except Exception as exc:
            yield _sse("error", {"message": str(exc)})
            raise

    def _schedule_workflow(self, req: ChatRequest, plan: RuntimeRoutePlan) -> None:
        if not self.settings.intent_workflow_async_enabled or not plan.workflow_id:
            return
        AuditLogger.record(
            "intent_workflow_scheduled",
            tenant_id=req.tenant_id,
            resource="workflow",
            meta={"workflow_id": plan.workflow_id, "session_id": req.session_id},
        )
        if self._kafka:
            asyncio.create_task(
                self._kafka.publish(
                    CopilotEventType.chat_message,
                    req.tenant_id,
                    {
                        "type": "workflow_intent",
                        "workflow_id": plan.workflow_id,
                        "session_id": req.session_id,
                    },
                )
            )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
