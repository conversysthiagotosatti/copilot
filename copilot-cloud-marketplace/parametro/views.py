from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from parametro.models import ParametroCliente
from parametro.serializers import ParametroClienteSerializer


class ParametroClienteViewSet(viewsets.ModelViewSet):
    queryset = ParametroCliente.objects.select_related("cliente").order_by("cliente_id", "nome")
    serializer_class = ParametroClienteSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ("cliente", "nome")
