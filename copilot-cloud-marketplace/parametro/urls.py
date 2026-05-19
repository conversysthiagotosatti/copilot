from rest_framework.routers import DefaultRouter

from parametro.views import ParametroClienteViewSet

router = DefaultRouter()
router.register(r"parametros-cliente", ParametroClienteViewSet, basename="parametro-cliente")

urlpatterns = router.urls
