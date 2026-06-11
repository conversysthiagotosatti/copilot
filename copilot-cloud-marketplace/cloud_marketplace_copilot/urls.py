from django.urls import include, path
from rest_framework.routers import DefaultRouter

from cloud_marketplace_copilot.views import (
    CloudMarketplaceChatView,
    CloudMarketplaceContextView,
    CopilotAuditLogViewSet,
    CopilotContextoTextoViewSet,
    CopilotSessionViewSet,
    CopilotTenantConfigViewSet,
    CopilotTraceViewSet,
    FastApiChatPersistView,
    FastApiRagJsonIngestView,
    CopilotRagJsonIngestView,
    FastApiClienteContextView,
    FastApiClienteLlmConfigView,
    FastApiClientePromptView,
    FastApiFineTuneExamplesView,
    FastApiFineTuneFeedbackView,
    FastApiFineTuneJobSyncView,
    FastApiFineTuneModelView,
    HealthView,
)
from cloud_marketplace_copilot.views_cesta import FastApiCestaAddView
from cloud_marketplace_copilot.views_credits import (
    FastApiCreditCancelView,
    FastApiCreditConfirmView,
    FastApiCreditInteractView,
)
from cloud_marketplace_copilot.views_machines import (
    FastApiMachineCancelView,
    FastApiMachineConfirmView,
    FastApiMachineInteractView,
)

router = DefaultRouter()
router.register(r"copilot/config", CopilotTenantConfigViewSet, basename="copilot-config")
router.register(r"copilot/contexto-textos", CopilotContextoTextoViewSet, basename="copilot-contexto-texto")
router.register(r"copilot/sessions", CopilotSessionViewSet, basename="copilot-session")
router.register(r"copilot/traces", CopilotTraceViewSet, basename="copilot-trace")
router.register(r"copilot/logs", CopilotAuditLogViewSet, basename="copilot-log")

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("copilot/cloud-marketplace/chat/", CloudMarketplaceChatView.as_view(), name="cm-chat"),
    path("copilot/cloud-marketplace/context/", CloudMarketplaceContextView.as_view(), name="cm-context"),
    path(
        "copilot/fastapi/persist-chat/",
        FastApiChatPersistView.as_view(),
        name="copilot-fastapi-persist",
    ),
    path(
        "copilot/fastapi/rag/ingest-json/",
        FastApiRagJsonIngestView.as_view(),
        name="copilot-fastapi-rag-ingest-json",
    ),
    path(
        "copilot/rag/ingest-json/",
        CopilotRagJsonIngestView.as_view(),
        name="copilot-rag-ingest-json",
    ),
    path(
        "copilot/fastapi/credits/interact/",
        FastApiCreditInteractView.as_view(),
        name="copilot-fastapi-credit-interact",
    ),
    path(
        "copilot/fastapi/credits/confirm/",
        FastApiCreditConfirmView.as_view(),
        name="copilot-fastapi-credit-confirm",
    ),
    path(
        "copilot/fastapi/credits/cancel/",
        FastApiCreditCancelView.as_view(),
        name="copilot-fastapi-credit-cancel",
    ),
    path(
        "copilot/fastapi/machines/interact/",
        FastApiMachineInteractView.as_view(),
        name="copilot-fastapi-machine-interact",
    ),
    path(
        "copilot/fastapi/machines/confirm/",
        FastApiMachineConfirmView.as_view(),
        name="copilot-fastapi-machine-confirm",
    ),
    path(
        "copilot/fastapi/machines/cancel/",
        FastApiMachineCancelView.as_view(),
        name="copilot-fastapi-machine-cancel",
    ),
    path(
        "copilot/fastapi/cesta/add/",
        FastApiCestaAddView.as_view(),
        name="copilot-fastapi-cesta-add",
    ),
    path(
        "copilot/fastapi/cliente-prompt/",
        FastApiClientePromptView.as_view(),
        name="copilot-fastapi-cliente-prompt",
    ),
    path(
        "copilot/fastapi/cliente-context/",
        FastApiClienteContextView.as_view(),
        name="copilot-fastapi-cliente-context",
    ),
    path(
        "copilot/fastapi/cliente-llm-config/",
        FastApiClienteLlmConfigView.as_view(),
        name="copilot-fastapi-cliente-llm-config",
    ),
    path(
        "copilot/fastapi/finetune/examples/",
        FastApiFineTuneExamplesView.as_view(),
        name="copilot-finetune-examples",
    ),
    path(
        "copilot/fastapi/finetune/feedback/",
        FastApiFineTuneFeedbackView.as_view(),
        name="copilot-finetune-feedback",
    ),
    path(
        "copilot/fastapi/finetune/model/",
        FastApiFineTuneModelView.as_view(),
        name="copilot-finetune-model",
    ),
    path(
        "copilot/fastapi/finetune/jobs/",
        FastApiFineTuneJobSyncView.as_view(),
        name="copilot-finetune-jobs",
    ),
    path("", include(router.urls)),
]
