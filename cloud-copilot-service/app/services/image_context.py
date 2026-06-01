"""Validate and describe chat images for cloud / marketplace context."""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass

import litellm

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings
from app.schemas.chat import ChatRequest
from app.schemas.chat_images import ChatImageInput, ChatImageValidation

logger = get_logger(__name__)

_ALLOWED_MIME = frozenset(
    {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}
)
_DATA_URL_RE = re.compile(
    r"^data:(image/[\w+.-]+);base64,(.+)$",
    re.I | re.DOTALL,
)

_VALIDATION_PROMPT = """Voce e um validador de imagens para um copilot enterprise de Cloud e Marketplace.

Contexto permitido (PERTINENTE):
- Infraestrutura cloud (VMs, clusters, Kubernetes, VMware, redes, storage)
- Marketplace Conversys (catalogo, cesta, creditos, produtos, billing)
- Dashboards, metricas, alertas, observabilidade, FinOps
- Diagramas de arquitetura, topologia, runbooks visuais, telas de consoles (AWS, Azure, vCenter, etc.)
- Terraform, pipelines CI/CD, tickets operacionais relacionados a cloud

NAO PERTINENTE:
- Fotos pessoais, memes, conteudo aleatorio sem relacao com cloud/marketplace/operacoes
- Documentos escaneados genericos (receitas, RG) sem contexto tecnico
- Conteudo ofensivo ou irrelevante

Pergunta do usuario neste turno:
{user_text}

Analise a imagem e responda APENAS com JSON valido (sem markdown):
{{"pertinent": true|false, "confidence": 0.0-1.0, "reason": "frase curta", "summary": "descricao objetiva do que aparece na imagem para o assistente usar na resposta"}}
"""


@dataclass(slots=True)
class PreparedImage:
    index: int
    mime_type: str
    data_url: str
    raw_bytes: bytes
    filename: str | None
    validation: ChatImageValidation


def collect_images_from_request(req: ChatRequest) -> list[ChatImageInput]:
    out: list[ChatImageInput] = list(req.images or [])
    meta_imgs = req.metadata.get("images") if isinstance(req.metadata, dict) else None
    if isinstance(meta_imgs, list):
        for item in meta_imgs:
            if isinstance(item, dict):
                try:
                    out.append(ChatImageInput.model_validate(item))
                except Exception:
                    continue
    return out[: get_settings().chat_image_max_count]


def _decode_image(inp: ChatImageInput, settings: Settings) -> tuple[str, bytes, str] | None:
    mime = (inp.mime_type or "image/png").strip().lower()
    if mime == "image/jpg":
        mime = "image/jpeg"
    if mime not in _ALLOWED_MIME:
        return None

    b64: str | None = None
    if inp.data_url:
        m = _DATA_URL_RE.match(inp.data_url.strip())
        if m:
            mime = m.group(1).lower()
            if mime == "image/jpg":
                mime = "image/jpeg"
            b64 = m.group(2).strip()
    if not b64 and inp.base64:
        b64 = inp.base64.strip()
    if not b64:
        return None

    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return None

    if len(raw) > settings.chat_image_max_bytes:
        return None
    if len(raw) < 32:
        return None

    data_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
    return mime, raw, data_url


def _parse_validation_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{[^{}]*\}", text, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        raise


async def _validate_one(
    data_url: str,
    mime: str,
    *,
    user_text: str,
    index: int,
    filename: str | None,
    api_key: str | None,
    settings: Settings,
) -> ChatImageValidation:
    from app.llm.copilot_llm_config import get_resolved_vision_llm

    model = get_resolved_vision_llm(settings)
    prompt = _VALIDATION_PROMPT.format(user_text=(user_text or "")[:2000])
    try:
        completion = await litellm.acompletion(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
            temperature=0.0,
            max_tokens=400,
            api_key=api_key,
            timeout=min(60, settings.llm_request_timeout_seconds),
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = _parse_validation_json(raw)
        return ChatImageValidation(
            index=index,
            pertinent=bool(parsed.get("pertinent")),
            confidence=float(parsed.get("confidence") or 0.0),
            reason=str(parsed.get("reason") or "")[:500],
            summary=str(parsed.get("summary") or "")[:4000],
            mime_type=mime,
            filename=filename,
        )
    except Exception as exc:
        logger.warning("image_validation_failed", index=index, error=str(exc))
        return ChatImageValidation(
            index=index,
            pertinent=False,
            confidence=0.0,
            reason="falha_na_validacao",
            summary="",
            mime_type=mime,
            filename=filename,
            rejected=True,
            reject_reason=str(exc)[:300],
        )


async def prepare_and_validate_images(
    req: ChatRequest,
    user_text: str,
    api_key: str | None,
    *,
    settings: Settings | None = None,
) -> list[PreparedImage]:
    s = settings or get_settings()
    if not s.chat_images_enabled:
        return []

    inputs = collect_images_from_request(req)
    if not inputs:
        return []

    prepared: list[PreparedImage] = []
    for idx, inp in enumerate(inputs):
        decoded = _decode_image(inp, s)
        if not decoded:
            prepared.append(
                PreparedImage(
                    index=idx,
                    mime_type=inp.mime_type,
                    data_url="",
                    raw_bytes=b"",
                    filename=inp.filename,
                    validation=ChatImageValidation(
                        index=idx,
                        pertinent=False,
                        confidence=0.0,
                        reason="imagem_invalida_ou_grande_demais",
                        summary="",
                        mime_type=inp.mime_type,
                        filename=inp.filename,
                        rejected=True,
                        reject_reason="decode_or_size",
                    ),
                )
            )
            continue

        mime, raw, data_url = decoded
        validation = await _validate_one(
            data_url,
            mime,
            user_text=user_text,
            index=idx,
            filename=inp.filename,
            api_key=api_key,
            settings=s,
        )
        prepared.append(
            PreparedImage(
                index=idx,
                mime_type=mime,
                data_url=data_url,
                raw_bytes=raw,
                filename=inp.filename,
                validation=validation,
            )
        )
    return prepared


def build_image_context_block(prepared: list[PreparedImage]) -> str:
    lines: list[str] = []
    for p in prepared:
        v = p.validation
        if not v.pertinent or v.rejected:
            continue
        label = v.filename or f"imagem_{v.index + 1}"
        lines.append(f"- [{label}] (confianca={v.confidence:.2f}) {v.summary}")
    if not lines:
        return ""
    return "CONTEXTO_VISUAL (imagens validadas cloud/marketplace):\n" + "\n".join(lines)


def pertinent_for_llm(prepared: list[PreparedImage]) -> list[PreparedImage]:
    return [
        p
        for p in prepared
        if p.validation.pertinent
        and not p.validation.rejected
        and p.data_url
        and p.raw_bytes
    ]


def images_for_persist(prepared: list[PreparedImage]) -> list[dict]:
    """Payload serializable for marketplace persist (includes base64)."""
    out: list[dict] = []
    for p in prepared:
        if not p.raw_bytes:
            continue
        v = p.validation
        out.append(
            {
                "index": p.index,
                "mime_type": p.mime_type,
                "filename": p.filename or f"image_{p.index + 1}.png",
                "pertinent": v.pertinent,
                "confidence": v.confidence,
                "reason": v.reason,
                "summary": v.summary,
                "rejected": v.rejected,
                "reject_reason": v.reject_reason,
                "base64": base64.b64encode(p.raw_bytes).decode("ascii"),
            }
        )
    return out
