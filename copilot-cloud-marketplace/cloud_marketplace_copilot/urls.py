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
    FastApiClientePromptView,
    FastApiFineTuneExamplesView,
    FastApiFineTuneFeedbackView,
    FastApiFineTuneJobSyncView,
    FastApiFineTuneModelView,
    HealthView,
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
        "copilot/fastapi/cliente-prompt/",
        FastApiClientePromptView.as_view(),
        name="copilot-fastapi-cliente-prompt",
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
