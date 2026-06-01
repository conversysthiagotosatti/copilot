"""Parse and present RAG prompt composition for admin."""

from __future__ import annotations

import re
from typing import Any

from cloud_marketplace_copilot.models import CopilotMessage

_LAYER_PATTERNS: list[tuple[str, str]] = [
    ("RAG_CONTEXT", "rag_context"),
    ("RAG_POLICY", "rag_policy"),
    ("SYSTEM", "system"),
    ("TENANT_POLICY", "tenant_policy"),
    ("RUNTIME", "runtime"),
    ("USER", "user"),
    ("<RAG>", "rag_context"),
    ("<SYSTEM>", "system"),
    ("<TENANT>", "tenant_policy"),
    ("<RUNTIME>", "runtime"),
    ("<USER>", "user"),
]


def parse_prompt_layers(llm_context: str) -> list[dict[str, Any]]:
    """Split composed prompt into named layers (legacy and minimized formats)."""
    text = (llm_context or "").strip()
    if not text:
        return []

    markers: list[tuple[int, str, str]] = []
    for label, key in _LAYER_PATTERNS:
        for m in re.finditer(rf"(?:^|\n\n){re.escape(label)}:?\s*\n", text, re.MULTILINE):
            markers.append((m.start(), label, key))
        for m in re.finditer(rf"{re.escape(label)}\s*\n", text):
            if not any(abs(m.start() - x[0]) < 3 for x in markers):
                markers.append((m.start(), label, key))

    if not markers:
        return [{"key": "full", "label": "Prompt completo", "chars": len(text), "preview": text[:4000]}]

    markers.sort(key=lambda x: x[0])
    layers: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for i, (start, label, key) in enumerate(markers):
        if key in seen_keys:
            continue
        seen_keys.add(key)
        body_start = text.find("\n", start)
        if body_start < 0:
            body_start = start + len(label)
        else:
            body_start += 1
        end = markers[i + 1][0] if i + 1 < len(markers) else len(text)
        body = text[body_start:end].strip()
        if body.endswith("</RAG>") or body.endswith("</SYSTEM>"):
            body = re.sub(r"</[A-Z]+>\s*$", "", body).strip()
        layers.append(
            {
                "key": key,
                "label": label.rstrip(":"),
                "chars": len(body),
                "preview": body[:6000],
            }
        )
    return layers


def message_rag_composition(msg: CopilotMessage) -> dict[str, Any]:
    """Unified view: stored snapshot + parsed layers from llm_context."""
    meta = msg.metadata if isinstance(msg.metadata, dict) else {}
    snapshot = meta.get("rag_composition")
    if not isinstance(snapshot, dict):
        snapshot = {}
    layers = parse_prompt_layers(msg.llm_context or "")
    return {
        "message_id": msg.pk,
        "session_id": msg.session_id,
        "role": msg.role,
        "consulted_at": msg.consulted_at,
        "llm_model": msg.llm_model,
        "citations_meta": meta.get("citations") or [],
        "gated_reason": meta.get("gated_reason") or snapshot.get("gated_reason"),
        "snapshot": snapshot,
        "layers": layers,
        "has_rag": bool(snapshot.get("use_rag") or any(l["key"] == "rag_context" for l in layers)),
        "llm_context_chars": len(msg.llm_context or ""),
    }


def list_rag_messages(
    *,
    cliente_id: int | None = None,
    session_id: int | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    qs = CopilotMessage.objects.filter(role=CopilotMessage.Role.ASSISTANT).select_related("session")
    if cliente_id is not None:
        qs = qs.filter(session__cliente_id=cliente_id)
    if session_id is not None:
        qs = qs.filter(session_id=session_id)
    qs = qs.order_by("-consulted_at", "-id")[: max(limit, 1) * 3]
    rows: list[dict[str, Any]] = []
    for msg in qs:
        view = message_rag_composition(msg)
        if not view["has_rag"] and not (msg.llm_context or "").strip():
            continue
        preview = ""
        snap = view.get("snapshot") or {}
        if snap.get("rag_context_preview"):
            preview = str(snap["rag_context_preview"])[:120]
        elif view["layers"]:
            for layer in view["layers"]:
                if layer["key"] == "rag_context":
                    preview = (layer.get("preview") or "")[:120]
                    break
        rows.append(
            {
                "id": msg.pk,
                "session_id": msg.session_id,
                "cliente_id": msg.session.cliente_id if msg.session_id else None,
                "consulted_at": msg.consulted_at,
                "llm_model": msg.llm_model,
                "chunk_count": len(snap.get("chunks") or []),
                "rag_context_chars": snap.get("rag_context_chars") or 0,
                "preview": preview,
                "has_snapshot": bool(snap),
            }
        )
        if len(rows) >= limit:
            break
    return rows
