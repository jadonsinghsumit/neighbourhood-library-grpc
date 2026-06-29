import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.database import StaffUserModel, get_db

bearer_scheme = HTTPBearer()
logger = logging.getLogger("library_audit")


def hash_password(password: str) -> str:
    logger.debug("[Security] Hashing password with bcrypt")
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    payload = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=8))
    payload["exp"] = expire
    token = jwt.encode(payload, settings.secret_key, algorithm="HS256")
    logger.debug(f"[Security] JWT created for sub='{data.get('sub')}' role='{data.get('role')}' expires={expire.isoformat()}")
    return token


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> StaffUserModel:
    exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=["HS256"])
        username: Optional[str] = payload.get("sub")
        if not username:
            logger.warning("[Security] JWT decode OK but 'sub' claim missing — rejecting")
            raise exc
        logger.debug(f"[Security] JWT decoded — sub='{username}'")
    except JWTError as e:
        logger.warning(f"[Security] JWT decode FAILED — {type(e).__name__}")
        raise exc

    result = await db.execute(select(StaffUserModel).where(StaffUserModel.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        logger.warning(f"[Security] JWT valid but user '{username}' not found in DB — rejecting")
        raise exc
    if not user.is_active:
        logger.warning(f"[Security] JWT valid but account '{username}' is inactive — rejecting")
        raise exc
    logger.debug(f"[Security] Auth OK — username='{username}' role='{user.role}'")
    return user


async def require_admin(user: StaffUserModel = Depends(get_current_user)) -> StaffUserModel:
    if user.role != "admin":
        logger.warning(f"[Security] ADMIN REQUIRED — '{user.username}' (role='{user.role}') denied")
        raise HTTPException(status_code=403, detail="Admin access required")
    logger.debug(f"[Security] Admin check passed for '{user.username}'")
    return user
