from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.models.crm import UserRole
from app.models.security import TokenRequest
from app.services.auth import AuthenticationError, LocalTokenService


def service() -> LocalTokenService:
    return LocalTokenService(
        Settings(
            _env_file=None,
            environment="test",
            auth_secret_key="test-secret-with-at-least-thirty-two-bytes",
        )
    )


def test_local_authentication_issues_and_verifies_scoped_identity() -> None:
    tokens = service()
    response = tokens.issue(
        TokenRequest(
            username="alice",
            password="Demo-Claims-2026!",
            tenant_id="TENANT-001",
            role=UserRole.CLAIMS_MANAGER,
        )
    )
    user = tokens.verify(response.access_token)

    assert user.user_id == "USR-001"
    assert user.active_tenant_id == "TENANT-001"
    assert user.active_role is UserRole.CLAIMS_MANAGER
    assert UserRole.CLAIMS_MANAGER in user.tenant_memberships["TENANT-001"]


@pytest.mark.parametrize(
    "token_request",
    [
        TokenRequest(
            username="alice",
            password="wrong-password",
            tenant_id="TENANT-001",
            role=UserRole.CLAIMS_MANAGER,
        ),
        TokenRequest(
            username="alice",
            password="Demo-Claims-2026!",
            tenant_id="TENANT-002",
            role=UserRole.CLAIMS_MANAGER,
        ),
    ],
)
def test_authentication_rejects_invalid_credentials_and_scope(token_request: TokenRequest) -> None:
    with pytest.raises(AuthenticationError):
        service().issue(token_request)


def test_token_verification_rejects_expired_and_tampered_tokens() -> None:
    tokens = service()
    settings = tokens.settings
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": "USR-001",
            "username": "alice",
            "tenant_memberships": {"TENANT-001": ["claims_manager"]},
            "active_tenant_id": "TENANT-001",
            "active_role": "claims_manager",
            "jti": "expired",
            "iat": now - timedelta(minutes=10),
            "exp": now - timedelta(minutes=5),
            "iss": settings.auth_issuer,
            "aud": settings.auth_audience,
        },
        settings.auth_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    with pytest.raises(AuthenticationError):
        tokens.verify(expired)
    with pytest.raises(AuthenticationError):
        tokens.verify(expired + "tampered")


def test_production_rejects_default_signing_secret() -> None:
    with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
        Settings(_env_file=None, environment="production")
