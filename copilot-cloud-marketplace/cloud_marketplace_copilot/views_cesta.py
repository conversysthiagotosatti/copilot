"""API para adicionar produtos à cesta do cliente (botões do copilot)."""

from __future__ import annotations

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.serializers import CestaAddSerializer
from cloud_marketplace_copilot.services.marketplace_cesta_acquire import (
    CestaOperationError,
    add_product_to_cesta,
    cesta_add_api_payload,
)


def _check_fastapi_persist_token(request) -> Response | None:
    expected = (getattr(settings, "COPILOT_FASTAPI_PERSIST_TOKEN", "") or "").strip()
    if not expected:
        return Response(
            {"detail": "COPILOT_FASTAPI_PERSIST_TOKEN nao configurado."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    token = (request.headers.get("X-Copilot-Persist-Token") or "").strip()
    if token != expected:
        return Response({"detail": "Token invalido."}, status=status.HTTP_403_FORBIDDEN)
    return None


class MarketplaceCestaAddView(APIView):
    """POST /api/v1/marketplace/cesta/add/ — adiciona produto do catálogo à cesta."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = CestaAddSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        try:
            result = add_product_to_cesta(
                cliente_id=data["cliente_id"],
                catalogo_produto_id=data["catalogo_produto_id"],
            )
        except CestaOperationError as e:
            return Response(
                {"error": e.code, "detail": e.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(cesta_add_api_payload(result), status=status.HTTP_200_OK)


class FastApiCestaAddView(APIView):
    """POST /api/v1/copilot/fastapi/cesta/add/ — proxy do cloud-copilot (playground)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = CestaAddSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        try:
            result = add_product_to_cesta(
                cliente_id=data["cliente_id"],
                catalogo_produto_id=data["catalogo_produto_id"],
            )
        except CestaOperationError as e:
            return Response(
                {"error": e.code, "detail": e.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(cesta_add_api_payload(result), status=status.HTTP_200_OK)
