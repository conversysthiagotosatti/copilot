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
from app.services.finetuning_service import FineTuningService
from app.intent.engine import IntentEngine
from app.intent.schemas import RuntimeRoutePlan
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
        return filt

    async def _retrieve_rag(self, req: ChatRequest, user_text: str, api_key: str | None) -> RagRetrievalOutcome:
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
        )
        metrics_registry.rag_retrieval_latency.observe(time.perf_counter() - t0)
        if outcome.lookup.hit:
            metrics_registry.retrieval_cache_ops.labels(
                layer=outcome.lookup.cache_layer, result="hit"
            ).inc()
        return outcome

    def _build_rag_context(
        self, outcome: RagRetrievalOutcome, user_text: str
    ) -> tuple[str, list[str]]:
        rag_context, _stats = build_rag_context_for_chat(
            outcome.chunks,
            query=user_text,
            lookup=outcome.lookup,
            settings=self.settings,
        )
        citations = [c.id for c in outcome.chunks][: self.settings.rag_llm_top_k]
        return rag_context, citations

    def _evaluate_intent(self, req: ChatRequest, user_text: str) -> RuntimeRoutePlan:
        return self._intent.evaluate(req, user_text, explicit_model=req.model)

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
        composed = self._prompt.build(
            PromptLayers(
                system=system,
                tenant=tenant_policy or None,
                rag=rag_context or None,
                runtime=runtime or None,
                user=user_text,
            )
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

    async def _resolve_model(
        self, req: ChatRequest, plan: RuntimeRoutePlan | None = None
    ) -> str:
        if plan and plan.recommended_model:
            return plan.recommended_model
        svc = FineTuningService(settings=self.settings)
        return await svc.resolve_chat_model(
            cliente_id=self._cliente_id_from_request(req),
            explicit_model=req.model,
        )

    async def _call_llm(
        self,
        req: ChatRequest,
        composed: str,
        api_key: str | None,
        plan: RuntimeRoutePlan | None = None,
        *,
        vision_images: list[PreparedImage] | None = None,
    ) -> tuple[str, str, Any]:
        model = await self._resolve_model(req, plan=plan)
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
    ) -> None:
        if not (reply or gated_reason or user_images):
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
            settings=self.settings,
        )
        if self.settings.background_persistence_enabled:
            schedule_finalize(**kwargs)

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
            prepared_images = await prepare_and_validate_images(
                req, user_text, api_key, settings=self.settings
            )
            persist_images = images_for_persist(prepared_images) or None
            image_validations = [p.validation for p in prepared_images]
            user_text_llm = user_text
            img_block = build_image_context_block(prepared_images)
            if img_block:
                user_text_llm = f"{user_text}\n\n{img_block}".strip() if user_text else img_block

            plan = self._evaluate_intent(req, user_text_llm or user_text)

            if plan.blocked:
                metrics_registry.chat_requests.labels(outcome="intent_blocked").inc()
                reply = IntentEngine.security_block_message()
                gated_reason = plan.block_reason or "intent_security"
                outcome = "blocked"
                resp = ChatResponse(
                    tenant_id=req.tenant_id,
                    session_id=req.session_id,
                    reply=reply,
                    model_used=None,
                    citations=[],
                    gated_reason=gated_reason,
                    intent=plan.to_public_dict(),
                    image_validations=image_validations,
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
                )
                return resp

            use_rag = plan.requires_rag
            if use_rag and req.use_rag is False and not req.metadata.get("force_rag"):
                use_rag = False
            elif not use_rag and req.use_rag:
                metrics_registry.intent_retrieval_saved.inc()

            if use_rag:
                t_rag = time.perf_counter()
                rag_outcome = await self._retrieve_rag(req, user_text, api_key)
                rag_latency_ms = int((time.perf_counter() - t_rag) * 1000)
                suff = self._guard.evaluate(rag_outcome.chunks)
                if not suff.sufficient:
                    metrics_registry.chat_requests.labels(outcome="gated").inc()
                    gated_reason = suff.reason
                    reply = insufficient_knowledge_message()
                    outcome = "blocked"
                    AuditLogger.record(
                        "chat_gated_rag",
                        tenant_id=req.tenant_id,
                        resource="chat",
                        outcome="blocked",
                        meta={"reason": suff.reason},
                    )
                    resp = ChatResponse(
                        tenant_id=req.tenant_id,
                        session_id=req.session_id,
                        reply=reply,
                        model_used=None,
                        citations=[],
                        gated_reason=gated_reason,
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
                rag_context, citations = self._build_rag_context(rag_outcome, user_text)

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
            )
            llm_context_saved = composed
            llm_latency_ms = int((time.perf_counter() - t_llm) * 1000)
            prompt_tokens, completion_tokens, total_tokens = _extract_usage(completion)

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

            resp = ChatResponse(
                tenant_id=req.tenant_id,
                session_id=req.session_id,
                reply=reply,
                model_used=model,
                citations=citations,
                gated_reason=None,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                intent=plan.to_public_dict(),
                image_validations=image_validations,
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
                outcome=outcome,
                gated_reason=None,
                citations=citations,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                llm_context=llm_context_saved,
                user_images=persist_images,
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
            prepared_images = await prepare_and_validate_images(
                req, user_text, api_key, settings=self.settings
            )
            persist_images = images_for_persist(prepared_images) or None
            image_validations = [p.validation.model_dump() for p in prepared_images]
            user_text_llm = user_text
            img_block = build_image_context_block(prepared_images)
            if img_block:
                user_text_llm = f"{user_text}\n\n{img_block}".strip() if user_text else img_block
            if prepared_images:
                yield _sse("status", {"phase": "images_validated", "images": image_validations})

            plan = self._evaluate_intent(req, user_text_llm or user_text)
            yield _sse("status", {"phase": "intent", "intent": plan.to_public_dict()})

            if plan.blocked:
                reply = IntentEngine.security_block_message()
                yield _sse("token", {"text": reply})
                yield _sse(
                    "done",
                    {"gated_reason": plan.block_reason, "intent": plan.to_public_dict()},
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
                    outcome="blocked",
                    gated_reason=plan.block_reason,
                    citations=[],
                    prompt_tokens=None,
                    completion_tokens=None,
                    total_tokens=None,
                    user_images=persist_images,
                )
                return

            use_rag = plan.requires_rag
            if not use_rag and req.use_rag:
                metrics_registry.intent_retrieval_saved.inc()

            if use_rag:
                yield _sse("status", {"phase": "rag_retrieval"})
                t_rag = time.perf_counter()
                outcome = await self._retrieve_rag(req, user_text_llm or user_text, api_key)
                rag_latency_ms = int((time.perf_counter() - t_rag) * 1000)
                suff = self._guard.evaluate(outcome.chunks)
                if not suff.sufficient:
                    reply = insufficient_knowledge_message()
                    yield _sse("token", {"text": reply})
                    yield _sse("done", {"gated_reason": suff.reason, "citations": []})
                    self._schedule_post_response(
                        req,
                        user_text=user_text,
                        reply=reply,
                        model=None,
                        latency_ms=int((time.perf_counter() - start) * 1000),
                        rag_latency_ms=rag_latency_ms,
                        llm_latency_ms=None,
                        status_code=200,
                        outcome="blocked",
                        gated_reason=suff.reason,
                        citations=[],
                        prompt_tokens=None,
                        completion_tokens=None,
                        total_tokens=None,
                        user_images=persist_images,
                    )
                    return
                rag_context, citations = self._build_rag_context(
                    outcome, user_text_llm or user_text
                )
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
            model = await self._resolve_model(req, plan=plan)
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

            done_payload: dict[str, Any] = {
                "reply": reply,
                "model": model,
                "citations": citations,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
            }
            done_payload["intent"] = plan.to_public_dict()
            done_payload["image_validations"] = image_validations
            if rag_latency_ms is not None:
                done_payload["rag_latency_ms"] = rag_latency_ms
            done_payload["llm_latency_ms"] = llm_latency_ms
            yield _sse("done", done_payload)
            self._schedule_post_response(
                req,
                user_text=user_text,
                reply=reply,
                model=model,
                latency_ms=int((time.perf_counter() - start) * 1000),
                rag_latency_ms=rag_latency_ms,
                llm_latency_ms=llm_latency_ms,
                status_code=200,
                outcome="success",
                gated_reason=None,
                citations=citations,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                llm_context=composed,
                user_images=persist_images,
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
