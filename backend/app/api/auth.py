"""Validate user access tokens with the configured Supabase project."""
import os

import requests
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)


def unauthorized():
    return HTTPException(401, "Sign in again", headers={"WWW-Authenticate": "Bearer"})


def verify_token(token: str) -> dict:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_ANON_KEY", "")
    if not url.startswith("https://") or not key:
        raise HTTPException(503, "Authentication is not configured")
    if not token or not token.isascii() or not token.isprintable() or " " in token:
        raise unauthorized()
    try:
        response = requests.get(
            f"{url}/auth/v1/user",
            headers={"apikey": key, "Authorization": f"Bearer {token}"},
            timeout=(3, 5),
            allow_redirects=False,
        )
        if response.status_code in (400, 401, 403):
            raise unauthorized()
        if response.status_code != 200:
            raise HTTPException(503, "Authentication unavailable")
        user = response.json()
    except (requests.RequestException, ValueError):
        raise HTTPException(503, "Authentication unavailable") from None
    if not isinstance(user, dict) or not user.get("id") or user.get("is_anonymous"):
        raise unauthorized()
    return user


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not credentials:
        raise unauthorized()
    return verify_token(credentials.credentials)


def require_operator(user: dict = Depends(current_user)):
    # Only server-managed app metadata can grant operator access.
    if (user.get("app_metadata") or {}).get("role") not in ("operator", "admin"):
        raise HTTPException(403, "Operator access required")


def telemetry_access(request: Request, user: dict = Depends(current_user)):
    if request.method != "GET":
        require_operator(user)
