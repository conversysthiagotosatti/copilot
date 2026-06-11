"""Cliente HTTP para APIs Cloud + Marketplace do ambiente-conversys."""

from __future__ import annotations

from typing import Any

import httpx
from django.conf import settings


class ConversysApiError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


class ConversysApiClient:
    def __init__(self, bearer_token: str | None = None) -> None:
        self.base = f"{settings.CONVERSYS_API_BASE_URL}{settings.CONVERSYS_API_PREFIX}"
        self.token = bearer_token
        self.timeout = 30.0

    def _headers(self) -> dict[str, str]:
        h = {"Accept": "application/json"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        return h

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base}{path}"
        with httpx.Client(timeout=self.timeout) as client:
            r = client.get(url, headers=self._headers(), params=params or {})
        if r.status_code >= 400:
            raise ConversysApiError(r.status_code, r.text)
        return r.json()

    def _post(self, path: str, json: dict[str, Any] | None = None) -> Any:
        url = f"{self.base}{path}"
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(url, headers=self._headers(), json=json or {})
        if r.status_code >= 400:
            raise ConversysApiError(r.status_code, r.text)
        return r.json()

    def list_vms(self) -> Any:
        return self._get("/cloud/vms/")

    def marketplace_grupos(self) -> Any:
        return self._get("/marketplace/grupos-catalogo/")

    def marketplace_catalogo(self, grupo: int | None = None, subgrupo: int | None = None) -> Any:
        params: dict[str, Any] = {}
        if grupo is not None:
            params["grupo"] = grupo
        if subgrupo is not None:
            params["subgrupo"] = subgrupo
        return self._get("/marketplace/catalogo-produtos/", params=params)

    def marketplace_saldo(self, cliente_id: int) -> Any:
        return self._get("/marketplace/saldo-cliente/", params={"cliente": cliente_id})

    def marketplace_cesta(self, cliente_id: int) -> Any:
        return self._get("/marketplace/cesta-cliente-itens/", params={"cliente": cliente_id})

    def cloud_copilot_chat(self, message: str, cliente_id: int, **extra: Any) -> Any:
        body = {"message": message, "cliente_id": cliente_id, **extra}
        return self._post("/cloud/copilot/chat/", json=body)

    def vm_action(
        self,
        vm_id: int | str,
        action: str,
        *,
        source: str = "cloud_vm",
        cliente_id: int | None = None,
    ) -> Any:
        body: dict[str, Any] = {"action": action, "source": source}
        if cliente_id is not None:
            body["cliente_id"] = cliente_id
        return self._post(f"/cloud/vms/{vm_id}/action/", json=body)

    def vm_ssh(self, vm_id: int | str, *, source: str = "cloud_vm", cliente_id: int | None = None) -> Any:
        body: dict[str, Any] = {"source": source}
        if cliente_id is not None:
            body["cliente_id"] = cliente_id
        return self._post(f"/cloud/vms/{vm_id}/ssh/", json=body)

    def build_context_snapshot(self, cliente_id: int, module: str) -> dict[str, Any]:
        ctx: dict[str, Any] = {"cliente_id": cliente_id, "module": module}
        errors: list[str] = []

        if module in ("cloud", "both"):
            try:
                vms = self.list_vms()
                ctx["vms"] = vms if isinstance(vms, list) else vms.get("results", vms)
            except ConversysApiError as e:
                errors.append(f"vms: {e.detail[:200]}")

        if module in ("marketplace", "both"):
            try:
                ctx["marketplace_grupos"] = self.marketplace_grupos()
            except ConversysApiError as e:
                errors.append(f"grupos: {e.detail[:200]}")
            try:
                ctx["marketplace_catalogo"] = self.marketplace_catalogo()
            except ConversysApiError as e:
                errors.append(f"catalogo: {e.detail[:200]}")
            try:
                ctx["marketplace_saldo"] = self.marketplace_saldo(cliente_id)
            except ConversysApiError as e:
                errors.append(f"saldo: {e.detail[:200]}")
            try:
                ctx["marketplace_cesta"] = self.marketplace_cesta(cliente_id)
            except ConversysApiError as e:
                errors.append(f"cesta: {e.detail[:200]}")

        if errors:
            ctx["context_errors"] = errors
        return ctx
