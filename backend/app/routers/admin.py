import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_admin
from app.models.database import get_db
from app.services.library_service import LibraryService

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])
logger = logging.getLogger("library_audit")


@router.post("/sync-blacklist")
async def trigger_blacklist_sync(db: AsyncSession = Depends(get_db), admin=Depends(require_admin)):
    logger.warning(f"[Admin] MANUAL BLACKLIST SYNC triggered by admin '{admin.username}'")
    count = await LibraryService.sync_blacklists(db)
    if count > 0:
        logger.warning(f"[Admin] BLACKLIST SYNC COMPLETE — {count} new member(s) suspended")
    else:
        logger.info(f"[Admin] BLACKLIST SYNC COMPLETE — no new suspensions")
    return {"message": f"Successfully updated blacklists. {count} new members suspended."}
