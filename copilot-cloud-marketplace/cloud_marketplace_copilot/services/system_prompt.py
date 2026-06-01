"""System prompt do copilot: ParametroCliente (prioridade) + CopilotTenantConfig."""

from __future__ import annotations

from django.conf import settings
from django.db.models import Q

from cloud_marketplace_copilot.models import CopilotTenantConfig

DEFAULT_SYSTEM_FALLBACK = (
    "Voce e o copilot Cloud e Marketplace da Conversys. Responda em portugues. "
    "Pedidos de adicionar/inserir creditos no marketplace sao tratados pelo agente de credito "
    "(confirmacao e gravacao em SaldoCliente) — NAO oriente portal, suporte ou passos manuais "
    "para creditar saldo. Use apenas o contexto fornecido, de forma objetiva."
)

# Nome canonico para criar no admin ParametroCliente
CANONICAL_PARAM_NAME = "COPILOT_SYSTEM_PROMPT"


def system_prompt_parametro_nomes() -> tuple[str, ...]:
    raw = getattr(
        settings,
        "COPILOT_SYSTEM_PROMPT_PARAM_NAMES",
        f"{CANONICAL_PARAM_NAME},SYSTEM_PROMPT,System Prompt,prompt_sistema",
    )
    if isinstance(raw, (list, tuple)):
        names = tuple(str(x).strip() for x in raw if str(x).strip())
    else:
        names = tuple(
            part.strip()
            for part in str(raw).replace(";", ",").split(",")
            if part.strip()
        )
    if CANONICAL_PARAM_NAME not in names:
        return (CANONICAL_PARAM_NAME, *names)
    return names


def _nome_eh_system_prompt(nome: str) -> bool:
    n = (nome or "").strip()
    if not n:
        return False
    lower = n.lower()
    for candidate in system_prompt_parametro_nomes():
        if lower == candidate.lower():
            return True
    if "system" in lower and "prompt" in lower:
        return True
    if lower in ("prompt_sistema", "copilot_system"):
        return True
    return False


def is_system_prompt_param_name(nome: str) -> bool:
    return _nome_eh_system_prompt(nome)


def resolve_system_prompt(cliente_id: int, *, fallback: str | None = None) -> str:
    """
    Ordem: ParametroCliente (nomes configurados) → heuristica system+prompt →
    CopilotTenantConfig.system_prompt → fallback global.
    """
    from parametro.models import ParametroCliente

    for candidate in system_prompt_parametro_nomes():
        row = (
            ParametroCliente.objects.filter(cliente_id=cliente_id, nome__iexact=candidate)
            .order_by("-atualizado_em", "id")
            .first()
        )
        if row is not None:
            v = (row.valor or "").strip()
            if v:
                return v

    row = (
        ParametroCliente.objects.filter(cliente_id=cliente_id)
        .filter(Q(nome__icontains="system") & Q(nome__icontains="prompt"))
        .order_by("-atualizado_em", "id")
        .first()
    )
    if row is not None:
        v = (row.valor or "").strip()
        if v:
            return v

    cfg = CopilotTenantConfig.objects.filter(cliente_id=cliente_id).first()
    if cfg is not None:
        v = (cfg.system_prompt or "").strip()
        if v:
            return v

    fb = (fallback or "").strip()
    return fb or DEFAULT_SYSTEM_FALLBACK


def _fix_parametro_id_sequence() -> None:
    """Corrige sequence PostgreSQL apos sync de IDs do monolito."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('parametro_parametrocliente', 'id'),
                COALESCE((SELECT MAX(id) FROM parametro_parametrocliente), 1)
            )
            """
        )


def ensure_system_prompt_parametro(
    cliente_id: int,
    *,
    valor: str | None = None,
    descricao: str | None = None,
    overwrite: bool = False,
) -> tuple[bool, str]:
    """
    Cria ou atualiza o ParametroCliente canonico COPILOT_SYSTEM_PROMPT.
    Retorna (created_or_updated, message).
    """
    from parametro.models import ParametroCliente

    defaults_desc = (
        descricao
        or "Prompt de sistema (<SYSTEM>) enviado ao LLM pelo cloud-copilot-service."
    )
    existing = ParametroCliente.objects.filter(
        cliente_id=cliente_id,
        nome__iexact=CANONICAL_PARAM_NAME,
    ).first()

    if existing and not overwrite and (existing.valor or "").strip():
        return False, f"Parametro {CANONICAL_PARAM_NAME} ja existe para cliente {cliente_id}."

    defaults: dict = {"descricao": defaults_desc}
    if valor is not None:
        defaults["valor"] = (valor or "").strip()

    try:
        row, created = ParametroCliente.objects.update_or_create(
            cliente_id=cliente_id,
            nome=CANONICAL_PARAM_NAME,
            defaults=defaults,
        )
    except Exception:
        _fix_parametro_id_sequence()
        row, created = ParametroCliente.objects.update_or_create(
            cliente_id=cliente_id,
            nome=CANONICAL_PARAM_NAME,
            defaults=defaults,
        )
    if not created and overwrite and valor is not None:
        row.valor = (valor or "").strip()
        row.save(update_fields=["valor", "descricao", "atualizado_em"])

    action = "criado" if created else "atualizado"
    return True, f"Parametro {CANONICAL_PARAM_NAME} {action} (id={row.pk})."
