"""Verifies tokens issued by the fleet service."""

import os

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SECRET = os.environ.get("JWT_SECRET", "")
if len(SECRET) < 32:
    raise RuntimeError("JWT_SECRET must be set to at least 32 characters")

bearer = HTTPBearer()


def require(*roles: str):
    def check(auth: HTTPAuthorizationCredentials = Depends(bearer)):
        try:
            claims = jwt.decode(
                auth.credentials,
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
