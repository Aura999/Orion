from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request, status

from app.config.settings import (
    app_env,
    auth_enabled,
    default_dev_user_id,
    dev_auth_bypass_enabled,
    supabase_audience,
    supabase_jwks_url,
    supabase_jwt_secret,
    supabase_url,
)

logger = logging.getLogger(__name__)
JWKS_CACHE_TTL_SECONDS = 600
JWKS_ALLOWED_ALGORITHMS = {"ES256", "RS256"}
_jwks_client_cache: dict[str, tuple[float, Any]] = {}


@dataclass
class CurrentUser:
    user_id: str
    email: str | None = None
    role: str | None = None
    raw_claims: dict[str, Any] | None = None


def _default_user() -> CurrentUser:
    return CurrentUser(
        user_id=default_dev_user_id(),
        email=None,
        role="local",
        raw_claims={"auth_mode": "local"},
    )


def _auth_error(message: str = "Authentication required.") -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=message)


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode((value + padding).encode("utf-8"))


def _decode_json_part(value: str) -> dict[str, Any]:
    try:
        payload = json.loads(_b64url_decode(value).decode("utf-8"))
    except Exception as exc:
        raise _auth_error("Invalid auth token.") from exc
    if not isinstance(payload, dict):
        raise _auth_error("Invalid auth token.")
    return payload


def _verify_hs256(token: str, secret: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise _auth_error("Invalid auth token.")

    header = _decode_json_part(parts[0])
    claims = _decode_json_part(parts[1])
    if header.get("alg") != "HS256":
        raise _auth_error("Unsupported auth token signing method.")

    signing_input = f"{parts[0]}.{parts[1]}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    actual = _b64url_decode(parts[2])
    if not hmac.compare_digest(expected, actual):
        raise _auth_error("Invalid auth token.")

    now = int(time.time())
    exp = claims.get("exp")
    if exp is not None and int(exp) < now:
        raise _auth_error("Auth token expired.")

    nbf = claims.get("nbf")
    if nbf is not None and int(nbf) > now:
        raise _auth_error("Auth token is not active yet.")

    audience = supabase_audience()
    if audience:
        claim_aud = claims.get("aud")
        if isinstance(claim_aud, list):
            valid_audience = audience in claim_aud
        else:
            valid_audience = claim_aud == audience
        if not valid_audience:
            raise _auth_error("Invalid auth token audience.")

    if not claims.get("sub"):
        raise _auth_error("Invalid auth token subject.")
    return claims


def _get_jwks_client(jwks_url: str) -> Any:
    try:
        from jwt import PyJWKClient
    except ImportError as exc:
        logger.warning("PyJWT with crypto support is required for Supabase JWKS verification.")
        raise _auth_error("Authentication is not configured.") from exc

    now = time.time()
    cached = _jwks_client_cache.get(jwks_url)
    if cached and now - cached[0] < JWKS_CACHE_TTL_SECONDS:
        return cached[1]

    client = PyJWKClient(jwks_url)
    _jwks_client_cache[jwks_url] = (now, client)
    return client


def _expected_issuer(jwks_url: str) -> str | None:
    configured_supabase_url = supabase_url()
    if configured_supabase_url:
        return f"{configured_supabase_url}/auth/v1"
    marker = "/.well-known/"
    if marker in jwks_url:
        return jwks_url.split(marker, 1)[0].rstrip("/")
    return None


def _verify_jwks(token: str, jwks_url: str) -> dict[str, Any]:
    try:
        import jwt
        from jwt import ExpiredSignatureError, InvalidAudienceError, InvalidIssuerError, InvalidTokenError
    except ImportError as exc:
        logger.warning("PyJWT with crypto support is required for Supabase JWKS verification.")
        raise _auth_error("Authentication is not configured.") from exc

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise _auth_error("Invalid authentication token.") from exc

    kid = header.get("kid")
    alg = header.get("alg")
    if not kid or not alg:
        raise _auth_error("Invalid authentication token.")
    if alg not in JWKS_ALLOWED_ALGORITHMS:
        raise _auth_error("Unsupported authentication token signing method.")

    try:
        client = _get_jwks_client(jwks_url)
        signing_key = client.get_signing_key(kid).key
        audience = supabase_audience()
        issuer = _expected_issuer(jwks_url)
        decode_kwargs: dict[str, Any] = {
            "key": signing_key,
            "algorithms": [alg],
            "options": {"verify_aud": bool(audience)},
        }
        if audience:
            decode_kwargs["audience"] = audience
        if issuer:
            decode_kwargs["issuer"] = issuer
        claims = jwt.decode(token, **decode_kwargs)
    except ExpiredSignatureError as exc:
        raise _auth_error("Expired authentication token.") from exc
    except InvalidAudienceError as exc:
        raise _auth_error("Invalid authentication token audience.") from exc
    except InvalidIssuerError as exc:
        raise _auth_error("Invalid authentication token issuer.") from exc
    except InvalidTokenError as exc:
        raise _auth_error("Invalid authentication token.") from exc
    except Exception as exc:
        logger.warning("Supabase JWKS token verification failed.")
        raise _auth_error("Invalid authentication token.") from exc

    if not isinstance(claims, dict) or not claims.get("sub"):
        raise _auth_error("Invalid authentication token subject.")
    return claims


def _extract_bearer_token(request: Request) -> str:
    header = request.headers.get("authorization") or request.headers.get("Authorization") or ""
    if not header.lower().startswith("bearer "):
        raise _auth_error()
    token = header.split(" ", 1)[1].strip()
    if not token:
        raise _auth_error()
    return token


def get_current_user(request: Request) -> CurrentUser:
    if not auth_enabled():
        return _default_user()
    if app_env() == "development" and dev_auth_bypass_enabled():
        return _default_user()

    jwks_url = supabase_jwks_url()
    secret = supabase_jwt_secret()
    if not jwks_url and not secret:
        logger.warning("AUTH_ENABLED=true but neither SUPABASE_JWKS_URL nor SUPABASE_JWT_SECRET is configured.")
        raise _auth_error("Authentication is not configured.")

    token = _extract_bearer_token(request)
    if jwks_url:
        claims = _verify_jwks(token, jwks_url)
    else:
        claims = _verify_hs256(token, secret)
    return CurrentUser(
        user_id=str(claims["sub"]),
        email=claims.get("email"),
        role=claims.get("role"),
        raw_claims=claims,
    )
