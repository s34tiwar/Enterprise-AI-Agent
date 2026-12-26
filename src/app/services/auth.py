"""Local password authentication and signed short-lived access tokens."""

import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt

from app.core.performance import measure
from app.core.config import Settings, get_settings
from app.models.crm import UserRole
from app.models.security import LocalUserRecord, TokenRequest, TokenResponse, UserContext
from app.services.authorization import AuthorizationPolicy


DEFAULT_USERS_PATH = Path(__file__).resolve().parents[3] / "data" / "security" / "users.json"


class AuthenticationError(Exception):
    pass


class LocalIdentityRepository:
    def __init__(self, path: Path = DEFAULT_USERS_PATH) -> None:
        self.users = {
            user.username: user
            for user in (
                LocalUserRecord.model_validate(item)
                for item in json.loads(path.read_text(encoding="utf-8"))
            )
        }

    def get(self, username: str) -> LocalUserRecord | None:
        return self.users.get(username)


class LocalTokenService:
    def __init__(
        self,
        settings: Settings | None = None,
        identities: LocalIdentityRepository | None = None,
        policy: AuthorizationPolicy | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.identities = identities or LocalIdentityRepository()
        self.policy = policy or AuthorizationPolicy()

    def issue(self, request: TokenRequest) -> TokenResponse:
        user = self.identities.get(request.username)
        supplied = request.password.get_secret_value()
        if user is None:
            self._derive_password(supplied, "0000000000000000")
            raise AuthenticationError("invalid_credentials")
        expected = bytes.fromhex(user.password_hash)
        actual = self._derive_password(supplied, user.password_salt)
        if not user.enabled or not hmac.compare_digest(actual, expected):
            raise AuthenticationError("invalid_credentials")
        if request.role not in user.tenant_memberships.get(request.tenant_id, []):
            raise AuthenticationError("invalid_scope")
        now = datetime.now(UTC)
        expires_at = now + timedelta(minutes=self.settings.auth_access_token_minutes)
        payload = {
            "sub": user.user_id,
            "username": user.username,
            "tenant_memberships": {
                tenant: [role.value for role in roles]
                for tenant, roles in user.tenant_memberships.items()
            },
            "active_tenant_id": request.tenant_id,
            "active_role": request.role.value,
            "jti": str(uuid.uuid4()),
            "iat": now,
            "exp": expires_at,
            "iss": self.settings.auth_issuer,
            "aud": self.settings.auth_audience,
        }
        token = jwt.encode(
            payload,
            self.settings.auth_secret_key.get_secret_value(),
            algorithm="HS256",
        )
        return TokenResponse(access_token=token, expires_at=expires_at)

    @measure("token_verify")
    def verify(self, token: str) -> UserContext:
        try:
            claims = jwt.decode(
                token,
                self.settings.auth_secret_key.get_secret_value(),
                algorithms=["HS256"],
                audience=self.settings.auth_audience,
                issuer=self.settings.auth_issuer,
                options={"require": ["exp", "iat", "iss", "aud", "sub", "jti"]},
            )
            record = self.identities.get(claims["username"])
            if record is None or not record.enabled or record.user_id != claims["sub"]:
                raise AuthenticationError("identity_disabled_or_missing")
            memberships = record.tenant_memberships
            role = UserRole(claims["active_role"])
            return UserContext(
                user_id=claims["sub"],
                username=claims["username"],
                tenant_memberships=memberships,
                active_tenant_id=claims["active_tenant_id"],
                active_role=role,
                permissions=self.policy.permissions_for_role(role),
                token_id=claims["jti"],
                expires_at=datetime.fromtimestamp(claims["exp"], tz=UTC),
            )
        except (jwt.PyJWTError, KeyError, TypeError, ValueError) as error:
            raise AuthenticationError("invalid_or_expired_token") from error

    def _derive_password(self, password: str, salt: str) -> bytes:
        return hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            bytes.fromhex(salt),
            self.settings.auth_password_iterations,
        )
