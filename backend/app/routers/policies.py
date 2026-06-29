import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.models.database import get_db
from app.repositories.library_repo import LibraryRepository

router = APIRouter(prefix="/api/v1/policies", tags=["policies"])
logger = logging.getLogger("library_audit")


# ── Tiers ─────────────────────────────────────────────────────────────────────
@router.get("/tiers", response_model=List[schemas.PolicyTier])
async def list_tiers(db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    tiers = await LibraryRepository.list_policy_tiers(db)
    logger.debug(f"[Policy] List tiers — {len(tiers)} tier(s) returned")
    return tiers


@router.post("/tiers", response_model=schemas.PolicyTier, status_code=201)
async def create_tier(payload: schemas.PolicyTierCreate, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    logger.info(
        f"[Policy] CREATE TIER — label='{payload.label}' threshold={payload.threshold_days}d "
        f"flat=₹{payload.flat_fine} daily=₹{payload.daily_increment} blacklist={payload.triggers_blacklist} "
        f"| by '{admin.username}'"
    )
    existing = await LibraryRepository.get_policy_tier_by_threshold(db, payload.threshold_days)
    if existing:
        logger.warning(f"[Policy] CREATE TIER REJECTED — duplicate threshold_days={payload.threshold_days}")
        raise HTTPException(400, f"A tier for threshold_days={payload.threshold_days} already exists.")
    tier = await LibraryRepository.create_policy_tier(db, payload.model_dump())
    logger.info(f"[Policy] TIER CREATED — id={tier.id} '{tier.label}'")
    return tier


@router.put("/tiers/{tier_id}", response_model=schemas.PolicyTier)
async def update_tier(
    tier_id: int, payload: schemas.PolicyTierUpdate, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)
):
    logger.info(f"[Policy] UPDATE TIER — tier_id={tier_id} changes={payload.model_dump(exclude_unset=True)} | by '{admin.username}'")
    tier = await LibraryRepository.update_policy_tier(db, tier_id, payload.model_dump(exclude_unset=True))
    if not tier:
        logger.warning(f"[Policy] UPDATE TIER — tier_id={tier_id} not found")
        raise HTTPException(404, "Policy tier not found")
    logger.info(f"[Policy] TIER UPDATED — id={tier.id} '{tier.label}'")
    return tier


@router.delete("/tiers/{tier_id}", status_code=204)
async def delete_tier(tier_id: int, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    logger.warning(f"[Policy] DELETE TIER — tier_id={tier_id} | by '{admin.username}'")
    deleted = await LibraryRepository.delete_policy_tier(db, tier_id)
    if not deleted:
        logger.warning(f"[Policy] DELETE TIER — tier_id={tier_id} not found")
        raise HTTPException(404, "Policy tier not found")
    logger.info(f"[Policy] TIER DELETED — id={tier_id}")
    return None


# ── Settings ──────────────────────────────────────────────────────────────────
@router.get("/settings", response_model=List[schemas.AppSetting])
async def list_settings(db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    settings_list = await LibraryRepository.list_settings(db)
    logger.debug(f"[Policy] List settings — {len(settings_list)} setting(s) returned")
    return settings_list


@router.put("/settings/{key}", response_model=schemas.AppSetting)
async def update_setting(
    key: str, payload: schemas.AppSettingUpdate, db: AsyncSession = Depends(get_db), admin=Depends(require_admin)
):
    logger.info(f"[Policy] UPDATE SETTING — key='{key}' new_value={payload.setting_value} | by '{admin.username}'")
    setting = await LibraryRepository.update_setting(db, key, payload.setting_value)
    if not setting:
        logger.warning(f"[Policy] UPDATE SETTING — key='{key}' not found")
        raise HTTPException(404, "Setting key not found")
    logger.info(f"[Policy] SETTING SAVED — '{key}'={setting.setting_value}")
    return setting
