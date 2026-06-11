"""Alinha o idioma da resposta ao idioma da pergunta (tradução pós-geração)."""

from __future__ import annotations

import re
from typing import Any

import litellm

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```", re.MULTILINE)

_LANG_LABELS: dict[str, str] = {
    "pt": "português do Brasil",
    "en": "English",
    "es": "español",
    "fr": "français",
    "de": "Deutsch",
    "it": "italiano",
}

_LANG_MARKERS: dict[str, re.Pattern[str]] = {
    "pt": re.compile(
        r"\b(não|nao|você|voce|obrigad|preciso|quero|como|está|esta|estao|estão|"
        r"ambiente|saldo|crédito|credito|porque|também|tambem|olá|ola|quais|"
        r"liste|mostre|cliente|serviço|servico|máquina|maquina)\b",
        re.I,
    ),
    "en": re.compile(
        r"\b(the|what|how|please|need|want|your|which|should|could|would|hello|"
        r"thanks|credit|balance|environment|active|list|show|tell|explain|"
        r"customer|service|machine|virtual)\b",
        re.I,
    ),
    "es": re.compile(
        r"\b(qué|que|como|cómo|gracias|necesito|quiero|hola|saldo|crédito|credito|"
        r"ambiente|cuál|cual|por favor|cliente|servicio|máquina|maquina|liste|lista)\b",
        re.I,
    ),
    "fr": re.compile(
        r"\b(bonjour|merci|comment|quoi|pourquoi|besoin|veux|votre|client|"
        r"service|environnement|crédit|credit|saldo)\b",
        re.I,
    ),
    "de": re.compile(
        r"\b(hallo|danke|wie|was|warum|brauche|möchte|ihr|kunde|dienst|"
        r"umgebung|guthaben|kredit)\b",
        re.I,
    ),
}


def _score_language(text: str) -> dict[str, int]:
    sample = (text or "").strip()[:4000]
    if not sample:
        return {}
    scores = {lang: len(pat.findall(sample)) for lang, pat in _LANG_MARKERS.items()}
    if re.search(r"[ãõç]", sample):
        scores["pt"] = scores.get("pt", 0) + 2
    if "ñ" in sample.lower() or re.search(r"\b(qué|cómo|está)\b", sample, re.I):
        scores["es"] = scores.get("es", 0) + 2
    return scores


def detect_language(text: str, *, default: str = "pt") -> str:
    """Heurística leve — suficiente para decidir se traduz pós-geração."""
    scores = _score_language(text)
    if not scores or max(scores.values()) <= 0:
        if re.search(r"\b(what|how|list|show|tell|explain|please)\b", text or "", re.I):
            return "en"
        return default
    best = max(scores, key=scores.get)
    top = scores[best]
    second = sorted(scores.values(), reverse=True)[1] if len(scores) > 1 else 0
    if top <= 1 and second == top:
        return default
    return best


def languages_match(user_text: str, reply_text: str) -> bool:
    user_lang = detect_language(user_text)
    reply_lang = detect_language(reply_text)
    return user_lang == reply_lang


def _protect_code_fences(text: str) -> tuple[str, list[str]]:
    blocks: list[str] = []

    def _repl(match: re.Match[str]) -> str:
        blocks.append(match.group(0))
        return f"__CODE_BLOCK_{len(blocks) - 1}__"

    return _CODE_FENCE_RE.sub(_repl, text), blocks


def _restore_code_fences(text: str, blocks: list[str]) -> str:
    out = text
    for idx, block in enumerate(blocks):
        out = out.replace(f"__CODE_BLOCK_{idx}__", block)
    return out


async def translate_text(
    text: str,
    *,
    target_lang: str,
    model: str,
    api_key: str | None,
    settings: Settings | None = None,
) -> str:
    s = settings or get_settings()
    label = _LANG_LABELS.get(target_lang, target_lang)
    protected, blocks = _protect_code_fences(text)
    prompt = (
        f"Traduza a mensagem do assistente abaixo para {label}.\n"
        "Regras:\n"
        "- Preserve markdown (títulos ##, listas, negrito).\n"
        "- Não altere placeholders __CODE_BLOCK_N__.\n"
        "- Não altere IDs numéricos, nomes de produtos, URLs, códigos técnicos.\n"
        "- Não adicione comentários; devolva só o texto traduzido.\n\n"
        f"MENSAGEM:\n{protected}"
    )
    if s.litellm_base_url:
        litellm.api_base = s.litellm_base_url
    completion = await litellm.acompletion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        api_key=api_key,
        max_tokens=min(s.llm_max_output_tokens, 4096),
        timeout=s.llm_request_timeout_seconds,
    )
    try:
        translated = (completion.choices[0].message.content or "").strip()
    except Exception:
        translated = str(completion).strip()
    if not translated:
        return text
    return _restore_code_fences(translated, blocks)


async def align_reply_to_user_language(
    user_text: str,
    reply: str,
    *,
    model: str | None = None,
    api_key: str | None = None,
    settings: Settings | None = None,
    metadata: dict[str, Any] | None = None,
) -> str:
    """
    Se a resposta não estiver no idioma da pergunta, traduz após a geração.
    """
    s = settings or get_settings()
    meta = metadata or {}
    if meta.get("skip_language_align") is True:
        return reply
    if not getattr(s, "chat_response_language_align_enabled", True):
        return reply

    user_clean = (user_text or "").strip()
    reply_clean = (reply or "").strip()
    if not user_clean or not reply_clean or len(user_clean) < 2:
        return reply

    target = detect_language(user_clean)
    if languages_match(user_clean, reply_clean):
        return reply

    if not api_key:
        logger.debug("response_language_skip_no_api_key")
        return reply

    translate_model = (
        (getattr(s, "chat_response_language_model", None) or "").strip()
        or (model or "").strip()
        or s.copilot_llm_model
    )
    try:
        aligned = await translate_text(
            reply_clean,
            target_lang=target,
            model=translate_model,
            api_key=api_key,
            settings=s,
        )
        logger.info(
            "response_language_aligned",
            target_lang=target,
            user_lang=target,
            reply_lang=detect_language(reply_clean),
        )
        return aligned or reply
    except Exception as exc:
        logger.warning("response_language_translate_failed", error=str(exc))
        return reply
