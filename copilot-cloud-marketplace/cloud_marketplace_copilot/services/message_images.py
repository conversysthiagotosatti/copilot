"""Persistencia de imagens de chat (base64 do FastAPI)."""

from __future__ import annotations

import base64
import io
from typing import Any

from django.core.files.base import ContentFile

from cloud_marketplace_copilot.models import CopilotMessage, CopilotMessageImage

_EXT_BY_MIME = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


def attach_images_to_message(
    message: CopilotMessage,
    images: list[dict[str, Any]] | None,
) -> list[int]:
    """Grava imagens na mensagem; retorna IDs criados."""
    if not images:
        return []
    created: list[int] = []
    for item in images:
        if not isinstance(item, dict):
            continue
        b64 = (item.get("base64") or "").strip()
        if not b64:
            continue
        try:
            raw = base64.b64decode(b64, validate=True)
        except Exception:
            continue
        mime = (item.get("mime_type") or "image/png").strip().lower()
        if mime == "image/jpg":
            mime = "image/jpeg"
        ext = _EXT_BY_MIME.get(mime, "png")
        fname = (item.get("filename") or f"image_{item.get('index', 0) + 1}.{ext}").strip()
        if not fname.lower().endswith(f".{ext}"):
            fname = f"{fname}.{ext}"

        row = CopilotMessageImage(
            message=message,
            original_filename=fname[:255],
            mime_type=mime[:64],
            pertinent=bool(item.get("pertinent")),
            relevance_score=float(item["confidence"]) if item.get("confidence") is not None else None,
            validation_reason=str(item.get("reason") or "")[:2000],
            vision_summary=str(item.get("summary") or "")[:8000],
            rejected=bool(item.get("rejected")),
            reject_reason=str(item.get("reject_reason") or "")[:512],
        )
        row.image.save(fname, ContentFile(raw), save=False)
        row.save()
        created.append(row.pk)
    return created
