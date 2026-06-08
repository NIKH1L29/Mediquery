from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional

import bcrypt
from jose import JWTError, jwt
from fastapi import Depends, Header, HTTPException, status

from .config import get_settings
from .db import query


settings = get_settings()


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=10))
    return hashed.decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    try:
        # Compatibility: bcryptjs (Node) often stores hashes starting with $2a$,
        # while python-bcrypt may reject those salts as "Invalid salt".
        # $2b$ is the commonly supported variant.
        if hashed_password.startswith("$2a$"):
            hashed_password = "$2b$" + hashed_password[len("$2a$"):]

        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def _parse_expires_in(value: str) -> timedelta:
    """
    Supports values like "24h" (matches current Node default).
    """
    value = value.strip().lower()
    if value.endswith("h"):
        hours = int(value[:-1])
        return timedelta(hours=hours)
    if value.endswith("m"):
        minutes = int(value[:-1])
        return timedelta(minutes=minutes)
    if value.endswith("s"):
        seconds = int(value[:-1])
        return timedelta(seconds=seconds)
    # fallback: treat as hours
    return timedelta(hours=int(value))


def create_access_token(user_id: str) -> str:
    expires = datetime.now(timezone.utc) + _parse_expires_in(settings.JWT_EXPIRES_IN)
    payload = {"userId": str(user_id), "exp": expires}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")


def authenticate_user(authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No token provided")

    token = authorization.split(" ", 1)[1]
    try:
        decoded = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user_id = decoded.get("userId")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    rows = query(
        "SELECT id, email, name, role, is_active FROM users WHERE id = %s",
        [user_id],
    )
    if not rows or not rows[0].get("is_active"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive")

    return rows[0]


def require_role(*roles: str) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    def _checker(user: Dict[str, Any] = Depends(authenticate_user)) -> Dict[str, Any]:
        if user.get("role") not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {' or '.join(roles)}",
            )
        return user

    return _checker

