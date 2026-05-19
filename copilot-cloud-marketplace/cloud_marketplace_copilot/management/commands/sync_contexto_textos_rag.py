"""Envia textos CopilotContextoTexto ativos para ingest RAG (OpenAI embeddings + Qdrant)."""

from __future__ import annotations

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand

from uuid import UUID

from cloud_marketplace_copilot.models import CopilotContextoTexto
from cloud_marketplace_copilot.services.cloud_copilot_client import _service_jwt
from cloud_marketplace_copilot.services.openai_key import (
    first_cliente_id_with_openai_key,
    resolve_openai_api_key,
)


class Command(BaseCommand):
    help = (
        "Ingere no RAG (POST /api/v1/rag/ingest) cada CopilotContextoTexto ativo. "
        "Requer CLOUD_COPILOT_API_BASE_URL, JWT, Qdrant (QDRANT_PATH no FastAPI) e "
        "OpenAI em ParametroCliente (--cliente-id ou texto com cliente_id)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--cliente-id", type=int, default=None, help="So textos deste cliente (+ globais)")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        base = (getattr(settings, "CLOUD_COPILOT_API_BASE_URL", "") or "").strip().rstrip("/")
        if not base:
            self.stderr.write(
                "CLOUD_COPILOT_API_BASE_URL nao configurado no .env do copilot-cloud-marketplace.\n"
                "Exemplo: CLOUD_COPILOT_API_BASE_URL=http://127.0.0.1:8020\n"
                "(FastAPI cloud-copilot-service, nao o monolito Conversys na porta 8000)."
            )
            return

        qs = CopilotContextoTexto.objects.filter(ativo=True).order_by("cliente_id", "ordem", "id")
        cid = options.get("cliente_id")
        if cid:
            from django.db.models import Q

            qs = qs.filter(Q(cliente_id=cid) | Q(cliente_id__isnull=True))

        rows = list(qs)
        if not rows:
            self.stdout.write("Nenhum texto de contexto ativo.")
            return

        token = _service_jwt()
        if not token:
            self.stderr.write("JWT do cloud-copilot-service indisponivel (CLOUD_COPILOT_JWT_HS256_SECRET / TENANT_ID).")
            return

        try:
            tenant_id = str(UUID(str(getattr(settings, "CLOUD_COPILOT_TENANT_ID", "").strip())))
        except ValueError:
            self.stderr.write("CLOUD_COPILOT_TENANT_ID invalido.")
            return

        if options["dry_run"]:
            for r in rows:
                self.stdout.write(f"  [{r.pk}] {r.titulo} modulo={r.modulo} cliente={r.cliente_id}")
            self.stdout.write(f"Total: {len(rows)} (dry-run)")
            return

        default_cid = options.get("cliente_id")
        if default_cid is None:
            raw_default = (getattr(settings, "CLOUD_COPILOT_DEFAULT_CLIENTE_ID", "") or "").strip()
            if raw_default.isdigit():
                default_cid = int(raw_default)

        url = f"{base}/api/v1/rag/ingest"
        ok = 0
        with httpx.Client(timeout=120.0) as client:
            for row in rows:
                cid = row.cliente_id or default_cid or first_cliente_id_with_openai_key()
                api_key = resolve_openai_api_key(cid) if cid else ""
                if not api_key:
                    self.stderr.write(
                        f"Falha id={row.pk}: sem OpenAI em ParametroCliente "
                        f"(cliente_id={cid or 'n/d'}; use --cliente-id)."
                    )
                    continue

                doc_id = f"contexto-texto-{row.pk}"
                body = {
                    "tenant_id": tenant_id,
                    "document_id": doc_id,
                    "text": f"# {row.titulo}\n\n{row.conteudo}",
                    "metadata": {
                        "source": "copilot_contexto_texto",
                        "contexto_texto_id": row.pk,
                        "chave": row.chave or "",
                        "modulo": row.modulo,
                    },
                    "collection": row.chave or f"ctx-{row.modulo}",
                    "chunk_strategy": "context",
                    "openai_api_key": api_key,
                }
                try:
                    r = client.post(
                        url,
                        json=body,
                        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                    )
                except httpx.HTTPError as exc:
                    self.stderr.write(f"Falha id={row.pk}: conexao com FastAPI — {exc}")
                    continue
                if r.status_code >= 400:
                    detail = r.text[:400]
                    try:
                        detail = r.json().get("detail", detail)
                    except Exception:
                        pass
                    self.stderr.write(f"Falha id={row.pk}: {r.status_code} {detail}")
                    continue
                data = r.json()
                self.stdout.write(
                    f"OK id={row.pk} chunks={data.get('chunks')} backend={data.get('vector_backend')}"
                )
                ok += 1
        self.stdout.write(self.style.SUCCESS(f"Ingeridos: {ok}/{len(rows)}"))
