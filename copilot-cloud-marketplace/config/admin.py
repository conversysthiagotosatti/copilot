"""Painel de administracao Django — branding e registro centralizado."""

from django.contrib import admin

admin.site.site_header = "Copilot Cloud + Marketplace"
admin.site.site_title = "Admin Copilot"
admin.site.index_title = "Painel de administracao — Copilot, RAG, Judge e FinOps"

# Garante registro de modelos (incl. fine-tuning) no admin.
import cloud_marketplace_copilot.admin  # noqa: E402, F401
