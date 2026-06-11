"""API para controle de máquinas (agente cloud)."""

from __future__ import annotations

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from cloud_marketplace_copilot.serializers import (
    MachineCancelSerializer,
    MachineConfirmSerializer,
    MachineInteractSerializer,
)
from cloud_marketplace_copilot.services.machine_interact import (
    run_machine_cancel,
    run_machine_confirm,
    run_machine_interact,
)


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


class MarketplaceMachineConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = MachineConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_machine_confirm(
            cliente_id=data["cliente_id"],
            user=request.user,
            bearer_token=_bearer_from_request(request),
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            confirm_token=data.get("confirm_token"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class MarketplaceMachineCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ser = MachineCancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_machine_cancel(
            cliente_id=data["cliente_id"],
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class FastApiMachineInteractView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = MachineInteractSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_machine_interact(
            message=data["message"],
            cliente_id=data["cliente_id"],
            bearer_token=None,
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            module=data.get("module"),
            persist_messages=True,
        )
        if not result.get("handled"):
            return Response({"handled": False}, status=status.HTTP_204_NO_CONTENT)
        return Response(result, status=status.HTTP_200_OK)


class FastApiMachineConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = MachineConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_machine_confirm(
            cliente_id=data["cliente_id"],
            bearer_token=None,
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            confirm_token=data.get("confirm_token"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)


class FastApiMachineCancelView(APIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def post(self, request):
        err = _check_fastapi_persist_token(request)
        if err:
            return err
        ser = MachineCancelSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        result = run_machine_cancel(
            cliente_id=data["cliente_id"],
            session_id=data.get("session_id"),
            external_session_id=data.get("external_session_id"),
            persist_messages=True,
        )
        return Response(result, status=status.HTTP_200_OK)
