from rest_framework.routers import DefaultRouter

from clientes.views import ClienteViewSet

router = DefaultRouter()
router.register(r"clientes", ClienteViewSet, basename="cliente")

urlpatterns = router.urls
