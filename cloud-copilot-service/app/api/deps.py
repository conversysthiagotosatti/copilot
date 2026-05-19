from uuid import UUID

from fastapi import HTTPException, Request, status


def get_tenant_id(request: Request) -> UUID:
    tid = getattr(request.state, "tenant_id", None)
    if tid is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthenticated")
    return tid


def require_matching_tenant(request: Request, tenant_id: UUID) -> UUID:
    token_tid = get_tenant_id(request)
    if token_tid != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="tenant_id não corresponde ao token",
        )
    return token_tid
