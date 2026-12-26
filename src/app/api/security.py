"""FastAPI authentication dependencies shared by protected routes."""

import uuid
from app.core.performance import current_trace, measure
import time
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.models.security import UserContext
from app.models.security import AuditDecision, Permission
from app.services.auth import AuthenticationError, LocalTokenService
from app.services.authorization import AuthorizationPolicy
from app.services.security_audit import SecurityAuditLogger, get_security_audit_logger


bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_token_service() -> LocalTokenService:
    return LocalTokenService()


@lru_cache
def get_authorization_policy() -> AuthorizationPolicy:
    return AuthorizationPolicy()


@lru_cache
def get_security_audit() -> SecurityAuditLogger:
    return get_security_audit_logger()


@measure("auth")
def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    service: Annotated[LocalTokenService, Depends(get_token_service)],
) -> UserContext:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return service.verify(credentials.credentials)
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


def get_request_id(
    value: Annotated[str | None, Header(alias="X-Request-ID")] = None,
) -> str:
    if value is None and current_trace.get():
        return current_trace.get().id
    if value is None or len(value) > 128 or not value.replace("-", "").isalnum():
        return str(uuid.uuid4())
    return value


CurrentUser = Annotated[UserContext, Depends(get_current_user)]
RequestId = Annotated[str, Depends(get_request_id)]
Policy = Annotated[AuthorizationPolicy, Depends(get_authorization_policy)]
Audit = Annotated[SecurityAuditLogger, Depends(get_security_audit)]


@measure("authorization")
def require_action(
    *,
    user: UserContext,
    action: Permission,
    request_id: str,
    policy: AuthorizationPolicy,
    audit: SecurityAuditLogger,
    resource_tenant_id: str | None = None,
) -> None:
    started_at = time.perf_counter()
    decision = policy.decide(
        user,
        action,
        resource_tenant_id=resource_tenant_id,
    )
    audit.record(
        request_id=request_id,
        identity_reference=user.user_id,
        action=action.value,
        resource_scope=resource_tenant_id,
        decision=AuditDecision.ALLOW if decision.allowed else AuditDecision.DENY,
        reason=decision.reason,
        duration_ms=(time.perf_counter() - started_at) * 1000,
    )
    if not decision.allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The requested action is not authorized",
        )
