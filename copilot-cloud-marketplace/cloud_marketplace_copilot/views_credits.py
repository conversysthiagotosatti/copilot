"""API para adicionar e confirmar créditos (agente marketplace)."""

from __future__ import annotations

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.serializers import (
    CreditAddSerializer,
    CreditCancelSerializer,
    CreditConfirmSerializer,
    CreditInteractSerializer,
)
from cloud_marketplace_copilot.services.credit_interact import (
    run_credit_cancel,
    run_credit_confirm,
    run_credit_interact,
)
from cloud_marketplace_copilot.services.marketplace_credits import CreditOperationError, add_credit


def _bearer_from_request(request) -> str | None:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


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


class MarketplaceCreditAddView(APIView):
    """POST /api/v1/marketplace/credits/add/ — uso direto (sem chat)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = CreditAddSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        actor = getattr(request.user, "username", None) or str(request.user.pk)
        try:
            result = add_credit(
                cliente_id=data["cliente_id"],
                amount=float(data["amount"]),
                descricao=data.get("descricao") or f"API crédito — {actor}",
                actor=actor,
                bearer_token=_bearer_from_request(request),
            )
        except CreditOperationError as e:
            return Response(
                {"error": e.code, "detail": e.detail},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "ok": True,
                "cliente_id": result.cliente_id,
                "amount": result.amount,
                "saldo_anterior": result.saldo_anterior,
                "saldo_novo": result.saldo_novo,
                "movimentacao_id": result.movimentacao_id,
                "source": result.source,
            },
            status=status.HTTP_200_OK,
        )


class MarketplaceCreditConfirmView(APIView):
    """POST /api/v1/marketplace/credits/confirm/ — confirma crédito pendente (botão UI)."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = CreditConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_credit_confirm(
            cliente_id=data["cliente_id"],
            amount=float(data["amount"]),
            user=request.user,
            bearer_token=_bearer_from_request(request),
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            confirm_token=data.get("confirm_token"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class FastApiCreditInteractView(APIView):
    """POST /api/v1/copilot/fastapi/credits/interact/ — tenta agente de crédito antes do LLM."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = CreditInteractSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_credit_interact(
            message=data["message"],
            cliente_id=data["cliente_id"],
            bearer_token=None,
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            module=data.get("module"),
            persist_messages=True,
        )
        status_code = status.HTTP_200_OK if result.get("handled") else status.HTTP_204_NO_CONTENT
        if not result.get("handled"):
            return Response({"handled": False}, status=status.HTTP_204_NO_CONTENT)
        return Response(result, status=status_code)


class MarketplaceCreditCancelView(APIView):
    """POST /api/v1/marketplace/credits/cancel/"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = CreditCancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_credit_cancel(
            cliente_id=data["cliente_id"],
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class FastApiCreditConfirmView(APIView):
    """POST /api/v1/copilot/fastapi/credits/confirm/ — confirma crédito (playground FastAPI)."""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = CreditConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_credit_confirm(
            cliente_id=data["cliente_id"],
            amount=float(data["amount"]),
            bearer_token=None,
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            confirm_token=data.get("confirm_token"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class FastApiCreditCancelView(APIView):
    """POST /api/v1/copilot/fastapi/credits/cancel/"""

    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = CreditCancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_credit_cancel(
            cliente_id=data["cliente_id"],
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)
