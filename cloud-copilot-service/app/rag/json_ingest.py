"""Conversao de registros JSON do sistema em texto para ingest RAG."""

from __future__ import annotations

import json
from typing import Any


def build_system_json_rag_text(
    payload: Any,
    *,
    titulo: str,
    cliente_id: int,
    module: str,
    record_id: str = "",
) -> str:
    lines = [f"# {titulo}", "", f"- Cliente ID: {cliente_id}", f"- Modulo: {module}"]
    if record_id:
        lines.append(f"- Registro ID: {record_id}")
    lines.extend(["", "## Dados do registro", ""])
    if isinstance(payload, (dict, list)):
        body = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        body = json.dumps({"value": payload}, ensure_ascii=False, indent=2)
    lines.append(body)
    return "\n".join(lines)
