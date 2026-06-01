"""Dashboard Marketplace — FinOps, produtos contratados e relatórios."""

from __future__ import annotations

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from cloud_marketplace_copilot.services.marketplace_dashboard import (
    build_marketplace_dashboard,
    list_dashboard_clientes,
)


def _default_cliente_id() -> int:
    raw = getattr(settings, "COPILOT_DEFAULT_CLIENTE_ID", 1)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 1


class MarketplaceDashboardView(View):
    """UI do dashboard (estilo Conversys Marketplace)."""

    def get(self, request):
        cliente_id = int(request.GET.get("cliente_id") or _default_cliente_id())
        days = int(request.GET.get("days") or 30)
        data = build_marketplace_dashboard(cliente_id, days=days)
        clientes = list_dashboard_clientes()
        return render(
            request,
            "marketplace/dashboard.html",
            {
                "dashboard": data,
                "clientes": clientes,
                "selected_cliente_id": cliente_id,
                "days": days,
            },
        )


class MarketplaceDashboardApiView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        cliente_id = int(request.query_params.get("cliente_id") or _default_cliente_id())
        days = int(request.query_params.get("days") or 30)
        report = request.query_params.get("report")
        data = build_marketplace_dashboard(cliente_id, days=days)
        if report in ("executive", "executivo", "managerial", "gerencial", "operational", "operacional"):
            key = {
                "executive": "executive",
                "executivo": "executive",
                "managerial": "managerial",
                "gerencial": "managerial",
                "operational": "operational",
                "operacional": "operational",
            }[report]
            return JsonResponse(data["reports"][key])
        return JsonResponse(data)


@method_decorator(csrf_exempt, name="dispatch")
class MarketplaceDashboardPrintView(View):
    """HTML simplificado para impressão / PDF do navegador."""

    def get(self, request):
        cliente_id = int(request.GET.get("cliente_id") or _default_cliente_id())
        report_type = request.GET.get("report", "executive")
        days = int(request.GET.get("days") or 30)
        data = build_marketplace_dashboard(cliente_id, days=days)
        key = report_type if report_type in data["reports"] else "executive"
        report = data["reports"].get(key, data["reports"]["executive"])
        html = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"/>
        <title>{report.get('title','Relatório')}</title>
        <style>body{{font-family:Segoe UI,sans-serif;padding:2rem;}}
        h1{{color:#1e3a5f;}} table{{border-collapse:collapse;width:100%;margin-top:1rem;}}
        th,td{{border:1px solid #ddd;padding:8px;text-align:left;}}</style></head><body>
        <h1>{report.get('title')}</h1>
        <p>{data.get('cliente_nome')} — {data.get('period_label')}</p>
        <p>{report.get('summary')}</p>
        <h2>KPIs</h2><ul>"""
        for k, v in (report.get("kpis") or {}).items():
            html += f"<li><strong>{k}</strong>: {v}</li>"
        html += "</ul>"
        if report.get("recommendations"):
            html += "<h2>Recomendações</h2><ul>"
            for r in report["recommendations"]:
                html += f"<li>{r}</li>"
            html += "</ul>"
        html += "<script>window.onload=function(){{window.print();}}</script></body></html>"
        return HttpResponse(html, content_type="text/html; charset=utf-8")
