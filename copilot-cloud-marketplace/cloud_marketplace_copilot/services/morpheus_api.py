"""Cliente HTTP para a API Morpheus (power / detalhes de instância)."""

from __future__ import annotations

from typing import Any

import httpx
from django.conf import settings


class MorpheusApiError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class MorpheusApiClient:
    """Chama Morpheus Cloud API para ações em instâncias."""

    def __init__(self) -> None:
        self.base = (getattr(settings, "MORPHEUS_API_BASE_URL", "") or "").rstrip("/")
        token = getattr(settings, "MORPHEUS_API_TOKEN", "") or ""
        self.token = token.strip()
        self.timeout = float(getattr(settings, "MORPHEUS_API_TIMEOUT", 45))

    def configured(self) -> bool:
        return bool(self.base and self.token)

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
        }

    def _request(self, method: str, path: str, *, json: dict[str, Any] | None = None) -> Any:
        if not self.configured():
            raise MorpheusApiError(503, "MORPHEUS_API_BASE_URL ou MORPHEUS_API_TOKEN nao configurado.")
        url = f"{self.base}{path}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.request(method, url, headers=self._headers(), json=json)
        if resp.status_code >= 400:
            raise MorpheusApiError(resp.status_code, resp.text[:2000])
        if not resp.content:
            return {}
        return resp.json()

    def instance_action(self, instance_id: int | str, action: str) -> dict[str, Any]:
        """start | stop | restart — tenta rotas comuns da API Morpheus."""
        iid = str(instance_id)
        action = action.lower().strip()
        if action not in ("start", "stop", "restart"):
            raise MorpheusApiError(400, f"Acao invalida: {action}")

        candidates = [
            ("POST", f"/api/instances/{iid}/{action}"),
            ("PUT", f"/api/instances/{iid}/{action}"),
            ("POST", f"/api/instances/{iid}/actions", {"action": action}),
        ]
        last_err = ""
        for method, path, *body in candidates:
            try:
                payload = body[0] if body else None
                return self._request(method, path, json=payload)
            except MorpheusApiError as exc:
                last_err = exc.detail
                if exc.status_code not in (404, 405):
                    raise
        raise MorpheusApiError(502, last_err or "Nenhuma rota Morpheus respondeu para a acao.")

    def get_instance(self, instance_id: int | str) -> dict[str, Any]:
        data = self._request("GET", f"/api/instances/{instance_id}")
        if isinstance(data, dict) and isinstance(data.get("instance"), dict):
            return data["instance"]
        return data if isinstance(data, dict) else {"raw": data}
