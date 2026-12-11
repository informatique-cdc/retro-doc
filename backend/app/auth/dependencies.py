"""Auth FastAPI dependencies.

This module implements the core security logic for authentication and defines
reusable FastAPI dependencies for user resolution. Requests are authenticated
with the Microsoft Entra ID access token issued for this API (the one App
Service Authentication validates in front of the app). App-issued access
tokens are still accepted while clients move off the login exchange.
"""

from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.config import auth_settings
from app.auth.exceptions import InvalidCredentialsHTTPException
from app.auth.oidc import validate_oidc_token
from app.auth.schemas import User
from app.auth.tokens import (
    ACCESS_TOKEN_TYPE,
    ALGORITHM as INTERNAL_ALGORITHM,
    decode_internal_token,
)
from app.core.config import settings

# Define the HTTP Bearer scheme for FastAPI
http_bearer = HTTPBearer()


def _create_debug_payload() -> dict[str, str | int]:
    """Create a fixed JWT payload for debugging when authentication is disabled.

    Returns:
        dict[str, str | int]: A dictionary representing the JWT payload with fixed values.
    """
    return dict(
        iss="https://login.microsoftonline.com/00000000-0000-0000-0000-000000000000/v2.0",
        sub="12345678-1234-1234-1234-123456789012",
        aud="debug-client-id",
        exp=9999999999,
        nbf=0,
        iat=0,
        name="John Doe",
        preferred_username="johndoe",
        oid="12345678-1234-1234-1234-123456789012",
        tid="00000000-0000-0000-0000-00000",
    )


async def _decode_bearer(token: str) -> dict[str, Any]:
    """Verify a bearer token and return its claims.

    App-issued tokens are told apart by their HS256 header; anything else is
    validated as an Entra ID access token against the API audience.

    Args:
        token (str): The bearer token.

    Returns:
        dict[str, Any]: The verified token claims.

    Raises:
        InvalidTokenError: If the token is invalid.
        httpx.HTTPError: If the JWKS endpoint cannot be reached.
    """
    if jwt.get_unverified_header(token).get("alg") == INTERNAL_ALGORITHM:
        return decode_internal_token(token, expected_type=ACCESS_TOKEN_TYPE)
    return await validate_oidc_token(token, audience=auth_settings.OIDC_API_AUDIENCE)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(http_bearer)],
) -> User:
    """Get the current authenticated user from the bearer access token.

    Args:
        credentials(HTTPAuthorizationCredentials): The HTTP Bearer credentials
            extracted from the Authorization header.

    Returns:
        User: The authenticated user represented as a User model instance.

    Raises:
        HTTPException: 401 if the token is invalid or authentication fails;
            503 if the identity provider cannot be reached.
    """
    try:
        payload = (
            await _decode_bearer(credentials.credentials)
            if not (settings.APP_DEBUG and auth_settings.APP_AUTH_DEBUG)
            else _create_debug_payload()
        )
        return User(**payload)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Identity provider is unavailable",
        ) from exc
    except Exception as exc:
        raise InvalidCredentialsHTTPException() from exc


CurrentUser = Annotated[User, Depends(get_current_user)]
