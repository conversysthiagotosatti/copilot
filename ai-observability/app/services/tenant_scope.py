"""Map dashboard tenant (cliente_id) to telemetry tenant_id values."""

from __future__ import annotations

# UUID padrão do playground / README do cloud-copilot
COPILOT_PLAYGROUND_TENANT_UUID = "550e8400-e29b-41d4-a716-446655440000"


def tenant_ids_for_dashboard(tenant_id: str) -> list[str]:
    """
    Observability UI usa cliente_id numérico (ex.: 1).
    O copilot envia telemetria LLM com esse id, mas Judge legado usava o UUID do chat.
    """
    tid = str(tenant_id).strip()
    ids = [tid]
    if tid.isdigit():
        ids.append(COPILOT_PLAYGROUND_TENANT_UUID)
    return ids
