from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

import config.admin  # noqa: F401 — branding do painel
from cloud_marketplace_copilot.views_playground import (
    PlaygroundChatView,
    PlaygroundContextView,
    PromptPlaygroundView,
)

urlpatterns = [
    path("playground/", PromptPlaygroundView.as_view(), name="prompt_playground"),
    path("playground/chat/", PlaygroundChatView.as_view(), name="playground_chat"),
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
