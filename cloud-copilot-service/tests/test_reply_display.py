from app.services.reply_display import strip_governance_from_reply


def test_strip_governance_footer_with_separator():
    text = (
        "Resposta útil ao utilizador.\n\n"
        "---\n"
        "**Governança de resposta (Controlled Enterprise Reasoning)**\n"
        "- Confiança: média\n"
    )
    assert strip_governance_from_reply(text) == "Resposta útil ao utilizador."


def test_strip_governance_inline():
    text = (
        "Resposta curta.\n"
        "**Governança de resposta (Controlled Enterprise Reasoning)**\n"
        "Detalhe interno."
    )
    assert strip_governance_from_reply(text) == "Resposta curta."


def test_strip_governance_empty_and_plain():
    assert strip_governance_from_reply("") == ""
    assert strip_governance_from_reply("   ") == "   "
    assert strip_governance_from_reply("Sem rodapé.") == "Sem rodapé."
