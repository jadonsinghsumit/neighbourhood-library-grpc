import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import create_access_token, get_current_user, verify_password
from app.models.database import StaffUserModel, get_db

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
logger = logging.getLogger("library_audit")


@router.post("/login", response_model=schemas.TokenResponse)
async def login(payload: schemas.LoginRequest, db: AsyncSession = Depends(get_db)):
    logger.debug(f"[Auth] Login attempt: username='{payload.username}' role='{payload.role}'")
    result = await db.execute(select(StaffUserModel).where(StaffUserModel.username == payload.username))
    user = result.scalar_one_or_none()

    if not user:
        logger.warning(f"[Auth] LOGIN FAILED — username not found: '{payload.username}'")
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not verify_password(payload.password, user.password_hash):
        logger.warning(f"[Auth] LOGIN FAILED — wrong password for user '{payload.username}'")
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if not user.is_active:
        logger.warning(f"[Auth] LOGIN BLOCKED — account inactive: '{payload.username}'")
        raise HTTPException(status_code=403, detail="Account is inactive")
    if payload.role != user.role:
        logger.warning(
            f"[Auth] LOGIN BLOCKED — role mismatch: user='{payload.username}' "
            f"actual_role='{user.role}' requested_role='{payload.role}'"
        )
        raise HTTPException(status_code=403, detail=f"This account is not registered as '{payload.role}'")

    token = create_access_token({"sub": user.username, "role": user.role})
    logger.info(f"[Auth] LOGIN SUCCESS: username='{user.username}' role='{user.role}' | JWT issued (8h expiry)")
    return schemas.TokenResponse(access_token=token, role=user.role, username=user.username)


@router.get("/me", response_model=schemas.StaffUserOut)
async def get_me(user: StaffUserModel = Depends(get_current_user)):
    logger.debug(f"[Auth] /me requested by '{user.username}'")
    return user
