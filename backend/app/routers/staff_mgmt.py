import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import hash_password, require_admin
from app.models.database import StaffUserModel, get_db

router = APIRouter(prefix="/api/v1/staff", tags=["staff"])
logger = logging.getLogger("library_audit")


@router.get("/", response_model=List[schemas.StaffUserOut])
async def list_staff(db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    logger.debug(f"[Staff] List staff users requested by '{admin.username}'")
    result = await db.execute(select(StaffUserModel).order_by(StaffUserModel.username))
    users = list(result.scalars().all())
    logger.debug(f"[Staff] Returned {len(users)} staff user(s)")
    return users


@router.post("/", response_model=schemas.StaffUserOut, status_code=201)
async def create_staff(
    payload: schemas.StaffUserCreate, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)
):
    logger.info(f"[Staff] CREATE STAFF — username='{payload.username}' role='{payload.role}' | by '{admin.username}'")
    result = await db.execute(select(StaffUserModel).where(StaffUserModel.username == payload.username))
    if result.scalar_one_or_none():
        logger.warning(f"[Staff] CREATE REJECTED — username '{payload.username}' already exists")
        raise HTTPException(400, "Username already exists")
    user = StaffUserModel(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    logger.info(f"[Staff] STAFF CREATED — id={user.id} username='{user.username}' role='{user.role}'")
    return user


@router.put("/{user_id}", response_model=schemas.StaffUserOut)
async def update_staff(
    user_id: int,
    payload: schemas.StaffUserUpdate,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    logger.info(
        f"[Staff] UPDATE STAFF — user_id={user_id} "
        f"changes={{ password_reset={bool(payload.password)}, role={payload.role}, active={payload.is_active} }} "
        f"| by '{admin.username}'"
    )
    result = await db.execute(select(StaffUserModel).where(StaffUserModel.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        logger.warning(f"[Staff] UPDATE STAFF — user_id={user_id} not found")
        raise HTTPException(404, "Staff user not found")
    if payload.password:
        user.password_hash = hash_password(payload.password)
        logger.info(f"[Staff] Password reset for user_id={user_id} ('{user.username}')")
    if payload.role:
        logger.info(f"[Staff] Role changed for '{user.username}': '{user.role}' → '{payload.role}'")
        user.role = payload.role
    if payload.is_active is not None:
        status_word = "ACTIVATED" if payload.is_active else "DEACTIVATED"
        logger.warning(f"[Staff] Account {status_word} — user_id={user_id} '{user.username}' | by '{admin.username}'")
        user.is_active = payload.is_active
    await db.commit()
    await db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
async def delete_staff(user_id: int, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    logger.warning(f"[Staff] DELETE STAFF — user_id={user_id} | by '{admin.username}'")
    result = await db.execute(select(StaffUserModel).where(StaffUserModel.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        logger.warning(f"[Staff] DELETE STAFF — user_id={user_id} not found")
        raise HTTPException(404, "Staff user not found")
    logger.warning(f"[Staff] STAFF DELETED — id={user_id} username='{user.username}' role='{user.role}'")
    await db.delete(user)
    await db.commit()
