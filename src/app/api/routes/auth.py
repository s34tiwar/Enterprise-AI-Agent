"""Local demo token issuance endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.security import get_token_service
from app.models.security import TokenRequest, TokenResponse
from app.services.auth import AuthenticationError, LocalTokenService

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/token", response_model=TokenResponse)
def issue_token(
    request: TokenRequest,
    service: Annotated[LocalTokenService, Depends(get_token_service)],
) -> TokenResponse:
    try:
        return service.issue(request)
    except AuthenticationError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or requested scope",
        ) from error
