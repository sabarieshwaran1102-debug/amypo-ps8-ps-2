"""
Security helpers: password hashing (bcrypt), HS256 bearer tokens (stdlib HMAC),
RBAC dependencies, ownership enforcement, and safe file-path validation.

Authentication is opt-in via AUTH_ENABLED=true so official unauthenticated
PS8/PS2 evaluations remain backward compatible. When enabled (or whenever a valid
Bearer token is presented), user identity, roles, and record ownership are
enforced on protected endpoints.
"""

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Iterable, Optional
from pathlib import Path

import bcrypt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from apps.api.database import get_db
from apps.api.models import UserDB
from packages.common.config import settings

VALID_ROLES = {"admin", "instructor", "reviewer"}
ALLOWED_UPLOAD_EXTENSIONS = {".md", ".txt", ".pdf", ".csv", ".json"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def hash_password(password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def create_access_token(
    user_id: str,
    username: str,
    role: str,
    *,
    ttl_minutes: Optional[int] = None,
) -> str:
    now = int(time.time())
    exp = now + int((ttl_minutes or settings.token_ttl_minutes) * 60)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": user_id, "username": username, "role": role, "iat": now, "exp": exp}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(settings.secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token format.")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(settings.secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token signature.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload.") from exc
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired.")
    return payload


def extract_bearer_token(request: Request) -> Optional[str]:
    auth = request.headers.get("Authorization") or ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
        return token or None
    return None


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> Optional[UserDB]:
    """Return authenticated user if Bearer token is valid, or None when auth is disabled."""
    token = extract_bearer_token(request)
    if not token:
        if settings.auth_enabled:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None
    payload = decode_access_token(token)
    user = db.query(UserDB).filter(UserDB.id == payload.get("sub"), UserDB.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")
    return user


def ensure_role(user: Optional[UserDB], allowed_roles: Iterable[str]) -> None:
    """Enforce role check when a user is authenticated (or auth is enabled)."""
    if user is None:
        if settings.auth_enabled:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
        return
    if user.role not in set(allowed_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Requires role: {', '.join(sorted(set(allowed_roles)))}.",
        )


def ensure_owner_or_admin(user: Optional[UserDB], owner_id: Optional[str]) -> None:
    """Prevent users from reading/mutating another user's private records."""
    if user is None or user.role == "admin":
        return
    if owner_id is not None and owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource.",
        )


def validate_safe_upload_path(base_dir: str, filename: str, size_bytes: int = 0) -> Path:
    """Guard against path traversal, disallowed extensions, and oversized uploads."""
    if not filename or "\x00" in filename:
        raise ValueError("Invalid filename.")
    if ".." in filename or "/" in filename or "\\" in filename:
        raise ValueError("Path traversal detected.")
    safe_name = os.path.basename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise ValueError(f"File extension {ext!r} is not allowed.")
    if size_bytes > MAX_UPLOAD_BYTES:
        raise ValueError(f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES} bytes.")
    root = Path(base_dir).resolve()
    target = (root / safe_name).resolve()
    if root not in target.parents:
        raise ValueError("Path traversal detected.")
    return target
