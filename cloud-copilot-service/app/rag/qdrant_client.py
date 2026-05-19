"""Fabrica de QdrantClient: servidor HTTP ou armazenamento local (sem Docker)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Literal

from qdrant_client import QdrantClient

from app.config.logging import get_logger
from app.config.settings import Settings, get_settings

logger = get_logger(__name__)

# Raiz do servico (cloud-copilot-service/), nao depende do cwd do terminal.
_SERVICE_ROOT = Path(__file__).resolve().parents[2]

# Qdrant local (path=) permite apenas UM processo por pasta.
_clients: dict[str, QdrantClient] = {}
_init_lock = threading.Lock()


def resolve_qdrant_path(settings: Settings | None = None) -> Path | None:
    s = settings or get_settings()
    local_path = (s.qdrant_path or "").strip()
    if not local_path:
        return None
    path = Path(local_path)
    if not path.is_absolute():
        path = _SERVICE_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def effective_qdrant_mode(settings: Settings | None = None) -> Literal["local", "server"]:
    """Define se usa pasta local ou servidor HTTP."""
    s = settings or get_settings()
    mode = (s.qdrant_mode or "auto").strip().lower()
    has_path = resolve_qdrant_path(s) is not None
    has_url = bool((s.qdrant_url or "").strip())

    if mode == "server":
        return "server"
    if mode == "local":
        return "local"
    # auto: se PATH e URL definidos, preferir servidor (evita lock de arquivo)
    if has_path and has_url:
        return "server"
    if has_path:
        return "local"
    return "server"


def build_qdrant_client(settings: Settings | None = None) -> QdrantClient:
    s = settings or get_settings()
    mode = effective_qdrant_mode(s)

    if mode == "local":
        path = resolve_qdrant_path(s)
        if path is None:
            raise ValueError("QDRANT_MODE=local requer QDRANT_PATH")
        key = f"path:{path}"
        with _init_lock:
            if key not in _clients:
                _clients[key] = QdrantClient(path=str(path))
            return _clients[key]

    url = (s.qdrant_url or "").strip() or "http://localhost:6333"
    key = f"url:{url}"
    with _init_lock:
        if key not in _clients:
            kwargs: dict[str, Any] = {"url": url}
            if s.qdrant_api_key:
                kwargs["api_key"] = s.qdrant_api_key.get_secret_value()
            _clients[key] = QdrantClient(**kwargs)
        return _clients[key]


def close_qdrant_clients() -> None:
    """Libera lock do Qdrant local no shutdown (evita pasta presa apos reload)."""
    with _init_lock:
        for key, client in list(_clients.items()):
            try:
                client.close()
            except Exception as exc:
                logger.debug("qdrant_client_close_failed", key=key, error=str(exc))
        _clients.clear()
