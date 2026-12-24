import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

SECRET = os.environ.get("JWT_SECRET", "")
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be set to at least 32 characters")

bearer = OAuth2PasswordBearer(tokenUrl="/auth/token")


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)


def create_token(username: str, role: str) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=30)
    claims = {"sub": username, "role": role, "exp": expires}
    return jwt.encode(claims, SECRET, algorithm="HS256")


def require(*roles: str):
    def check(token: str = Depends(bearer)):
        try:
            claims = jwt.decode(
                token,
                SECRET,
                algorithms=["HS256"],
                options={"require": ["sub", "role", "exp"]},
            )
        except jwt.InvalidTokenError:
            raise HTTPException(
                401, "Invalid or expired token", {"WWW-Authenticate": "Bearer"}
            )
        if claims["role"] not in roles:
            raise HTTPException(403, "Your role does not allow this")
        return claims

    return check
