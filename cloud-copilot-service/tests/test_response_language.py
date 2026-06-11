from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.response_language import (
    _protect_code_fences,
    _restore_code_fences,
    align_reply_to_user_language,
    detect_language,
    languages_match,
)


def test_detect_language_english():
    assert detect_language("What VMs are active in the cloud environment?") == "en"


def test_detect_language_portuguese():
    assert detect_language("Quais VMs estão ativas no ambiente cloud?") == "pt"


def test_detect_language_spanish():
    assert detect_language("¿Qué servicios del catálogo necesito para producción?") == "es"


def test_languages_match_same():
    assert languages_match("Hello team", "Here is your answer in English.")


def test_languages_mismatch():
    assert not languages_match(
        "What is the marketplace balance?",
        "O saldo disponível do cliente é de R$ 1000.",
    )


def test_protect_and_restore_code_fences():
    block = '```json\n{"a": 1}\n```'
    text = f"Intro\n{block}\nOutro"
    protected, blocks = _protect_code_fences(text)
    assert block not in protected
    assert blocks == [block]
    restored = _restore_code_fences("Intro\n__CODE_BLOCK_0__\nOutro", blocks)
    assert restored == text


@pytest.mark.asyncio
async def test_align_skips_when_same_language():
    reply = "The credit balance is 1000 BRL."
    out = await align_reply_to_user_language(
        "What is the credit balance?",
        reply,
        api_key="sk-test",
    )
    assert out == reply


@pytest.mark.asyncio
async def test_align_translates_when_mismatch():
    with patch(
        "app.services.response_language.translate_text",
        new_callable=AsyncMock,
        return_value="The available balance is 1000 BRL.",
    ) as mock_translate:
        out = await align_reply_to_user_language(
            "What is the balance?",
            "O saldo disponível é R$ 1000.",
            api_key="sk-test",
        )
    mock_translate.assert_awaited_once()
    assert out == "The available balance is 1000 BRL."
