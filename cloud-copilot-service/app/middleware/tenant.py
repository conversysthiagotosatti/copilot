"""JWT parsing and tenant context propagation."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request, status
from jose import JWTError, jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.config.settings import Settings, get_settings
from app.config.logging import get_logger
from app.utils.context import TenantContext, tenant_context_var

logger = get_logger(__name__)


def _is_public_path(path: str) -> bool:
    if path.startswith("/cloud-copilot/"):
        path = path[len("/cloud-copilot") :]
    elif path == "/cloud-copilot":
        path = "/"

    if path in {"/health", "/metrics", "/openapi.json", "/playground", "/ready", "/live"}:
        return True
    if path.startswith("/playground/"):
        return True
    if path.rstrip("/") == "/playground":
        return True
    if path.startswith("/docs") or path.startswith("/redoc"):
        return True
    if path.startswith("/static/"):
        return True
    if path.endswith("/health") or path.endswith("/metrics"):
        return True
    return False


def _auth_error(status_code: int, detail: str) -> JSONResponse:
    """Resposta JSON sem HTTPException (evita 500 com BaseHTTPMiddleware)."""
    return JSONResponse(status_code=status_code, content={"detail": detail})


def _decode_payload(token: str, settings: Settings) -> dict[str, Any]:
    algo = (settings.jwt_algorithm or "RS256").upper()
    use_hs = settings.jwt_hs256_secret and (
        algo in ("HS256", "HS384", "HS512") or not settings.jwt_public_key_pem
    )
    if use_hs:
        algo = "HS256"
        secret = settings.jwt_hs256_secret.get_secret_value()
        decode_kwargs: dict[str, Any] = {"algorithms": [algo]}
        options: dict[str, Any] = {"verify_aud": False, "verify_iss": False}
        if settings.jwt_audience:
            decode_kwargs["audience"] = settings.jwt_audience
            options["verify_aud"] = True
        if settings.jwt_issuer:
            decode_kwargs["issuer"] = settings.jwt_issuer
            options["verify_iss"] = True
        return jwt.decode(token, secret, options=options, **decode_kwargs)

    if settings.jwt_public_key_pem:
        key = settings.jwt_public_key_pem.get_secret_value()
        return jwt.decode(
            token,
            key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )

    raise JWTError("JWT verification keys are not configured")


def _extract_permissions(payload: dict[str, Any]) -> tuple[str, ...]:
    perms = payload.get("permissions")
    if isinstance(perms, str):
        return (perms,)
    if isinstance(perms, list):
        return tuple(str(p) for p in perms)
    return ()


def _extract_roles(payload: dict[str, Any]) -> tuple[str, ...]:
    roles = payload.get("roles") or payload.get("role")
    if isinstance(roles, str):
        return (roles,)
    if isinstance(roles, list):
        return tuple(str(r) for r in roles)
    realm = payload.get("realm_access") or {}
    if isinstance(realm, dict):
        r = realm.get("roles")
        if isinstance(r, list):
            return tuple(str(x) for x in r)
    return ()


def _tenant_id_from_payload(payload: dict[str, Any]) -> UUID:
    for key in ("tenant_id", "tid", "tenantId"):
        raw = payload.get(key)
        if raw:
            return UUID(str(raw))
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token is missing tenant_id claim",
    )


class TenantMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, settings: Settings | None = None) -> None:
        super().__init__(app)
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings or get_settings()

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        if _is_public_path(path):
            return await call_next(request)

        auth = request.headers.get("authorization")
        if not auth or not auth.lower().startswith("bearer "):
            return _auth_error(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")

        token = auth.split(" ", 1)[1].strip()
        try:
            payload = _decode_payload(token, self.settings)
            tenant_id = _tenant_id_from_payload(payload)
            subject = str(payload.get("sub") or payload.get("username") or "")
            user_id = str(payload.get("user_id") or payload.get("sub") or subject or "")
            roles = _extract_roles(payload)
            permissions = _extract_permissions(payload)
            ctx = TenantContext(
                tenant_id=tenant_id,
                user_id=user_id or None,
                subject=subject or None,
                roles=roles,
                permissions=permissions,
                claims=payload,
            )
            tenant_context_var.set(ctx)
            request.state.tenant_context = ctx
        except (JWTError, ValueError) as exc:
            logger.warning("jwt_invalid", error=str(exc))
            return _auth_error(status.HTTP_401_UNAUTHORIZED, "Invalid authentication token")

        request.state.tenant_id = tenant_id
        return await call_next(request)
