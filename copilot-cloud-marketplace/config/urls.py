from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

import config.admin  # noqa: F401 — branding do painel
from cloud_marketplace_copilot.views_playground import (
    PlaygroundCestaAddView,
    PlaygroundChatView,
    PlaygroundContextView,
    PlaygroundCreditCancelView,
    PlaygroundCreditConfirmView,
    PlaygroundMachineCancelView,
    PlaygroundMachineConfirmView,
    PromptPlaygroundView,
)
from cloud_marketplace_copilot.views_cesta import MarketplaceCestaAddView
from cloud_marketplace_copilot.views_credits import (
    MarketplaceCreditAddView,
    MarketplaceCreditCancelView,
    MarketplaceCreditConfirmView,
)
from cloud_marketplace_copilot.views_machines import (
    MarketplaceMachineCancelView,
    MarketplaceMachineConfirmView,
)
from cloud_marketplace_copilot.views_dashboard import (
    MarketplaceDashboardApiView,
    MarketplaceDashboardPrintView,
    MarketplaceDashboardView,
)
from cloud_marketplace_copilot.views_llm_config import (
    CopilotLlmConfigApiView,
    CopilotLlmConfigFormView,
    CopilotLlmConfigPageView,
)
from cloud_marketplace_copilot.views_rag_integration import (
    CopilotRagJsonIntegrationApiView,
    CopilotRagJsonIntegrationPageView,
    CopilotRagJsonIntegrateView,
    CopilotRagJsonReprocessAllView,
    CopilotRagJsonSyncTablesView,
    CopilotRagJsonTablesPreviewApiView,
)

urlpatterns = [
    path("copilot/llm-config/", CopilotLlmConfigPageView.as_view(), name="copilot_llm_config"),
    path("api/v1/copilot/llm-config/", CopilotLlmConfigApiView.as_view(), name="copilot_llm_config_api"),
    path("copilot/llm-config/save/", CopilotLlmConfigFormView.as_view(), name="copilot_llm_config_form"),
    path("copilot/rag-json/", CopilotRagJsonIntegrationPageView.as_view(), name="copilot_rag_json_integration"),
    path("copilot/rag-json/integrate/", CopilotRagJsonIntegrateView.as_view(), name="copilot_rag_json_integrate"),
    path("copilot/rag-json/sync-tables/", CopilotRagJsonSyncTablesView.as_view(), name="copilot_rag_json_sync_tables"),
    path(
        "copilot/rag-json/reprocess-all/",
        CopilotRagJsonReprocessAllView.as_view(),
        name="copilot_rag_json_reprocess_all",
    ),
    path(
        "api/v1/copilot/rag-json/records/",
        CopilotRagJsonIntegrationApiView.as_view(),
        name="copilot_rag_json_records_api",
    ),
    path(
        "api/v1/copilot/rag-json/tables-preview/",
        CopilotRagJsonTablesPreviewApiView.as_view(),
        name="copilot_rag_json_tables_preview_api",
    ),
    path("marketplace/dashboard/", MarketplaceDashboardView.as_view(), name="marketplace_dashboard"),
    path("marketplace/dashboard/print/", MarketplaceDashboardPrintView.as_view(), name="marketplace_dashboard_print"),
    path("api/v1/marketplace/dashboard/", MarketplaceDashboardApiView.as_view(), name="marketplace_dashboard_api"),
    path("api/v1/marketplace/credits/add/", MarketplaceCreditAddView.as_view(), name="marketplace_credit_add"),
    path("api/v1/marketplace/credits/confirm/", MarketplaceCreditConfirmView.as_view(), name="marketplace_credit_confirm"),
    path("api/v1/marketplace/credits/cancel/", MarketplaceCreditCancelView.as_view(), name="marketplace_credit_cancel"),
    path("api/v1/marketplace/machines/confirm/", MarketplaceMachineConfirmView.as_view(), name="marketplace_machine_confirm"),
    path("api/v1/marketplace/machines/cancel/", MarketplaceMachineCancelView.as_view(), name="marketplace_machine_cancel"),
    path("api/v1/marketplace/cesta/add/", MarketplaceCestaAddView.as_view(), name="marketplace_cesta_add"),
    path("playground/", PromptPlaygroundView.as_view(), name="prompt_playground"),
    path("playground/chat/", PlaygroundChatView.as_view(), name="playground_chat"),
    path("playground/credits/confirm/", PlaygroundCreditConfirmView.as_view(), name="playground_credit_confirm"),
    path("playground/credits/cancel/", PlaygroundCreditCancelView.as_view(), name="playground_credit_cancel"),
    path("playground/machines/confirm/", PlaygroundMachineConfirmView.as_view(), name="playground_machine_confirm"),
    path("playground/machines/cancel/", PlaygroundMachineCancelView.as_view(), name="playground_machine_cancel"),
    path("playground/cesta/add/", PlaygroundCestaAddView.as_view(), name="playground_cesta_add"),
    path("playground/context/", PlaygroundContextView.as_view(), name="playground_context"),
    path("admin/", admin.site.urls),
    path("api/v1/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/v1/", include("clientes.urls")),
    path("api/v1/", include("parametro.urls")),
    path("api/v1/", include("cloud_marketplace_copilot.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
