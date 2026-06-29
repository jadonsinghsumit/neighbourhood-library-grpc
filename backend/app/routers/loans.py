import logging
from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import get_current_user
from app.models.database import get_db
from app.repositories.library_repo import LibraryRepository
from app.services.library_service import LibraryService

router = APIRouter(prefix="/api/v1/loans", tags=["loans"])
logger = logging.getLogger("library_audit")


@router.post("/borrow", response_model=schemas.LoanRecord)
async def borrow_book(req: schemas.LoanRequest, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.info(f"[Loans] BORROW REQUEST — member_id={req.member_id} book_id={req.book_id} | by '{user.username}'")
    loan = await LibraryService.borrow_book(db, req.member_id, req.book_id)
    logger.info(
        f"[Loans] BORROW SUCCESS — loan_id={loan.id} member='{loan.member.name}' "
        f"book='{loan.book.title}' due={loan.due_at.date()}"
    )
    return loan


@router.post("/return", response_model=schemas.ReturnResult)
async def return_book(req: schemas.ReturnRequest, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.info(f"[Loans] RETURN REQUEST — book_id={req.book_id} | by '{user.username}'")
    message, fine_incurred, member_blacklisted = await LibraryService.return_book(db, req.book_id)
    if fine_incurred > 0:
        logger.warning(f"[Loans] FINE INCURRED — book_id={req.book_id} fine=₹{fine_incurred:.2f}")
    if member_blacklisted:
        logger.warning(f"[Loans] MEMBER BLACKLISTED — book_id={req.book_id} — triggered blacklist on return")
    logger.info(f"[Loans] RETURN DONE — book_id={req.book_id} fine=₹{fine_incurred:.2f} blacklisted={member_blacklisted}")
    return schemas.ReturnResult(message=message, fine_incurred=fine_incurred, member_blacklisted=member_blacklisted)


@router.get("/active", response_model=List[schemas.LoanRecord])
async def read_active_loans(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Loans] Active loans list requested by '{user.username}'")
    loans = await LibraryRepository.get_active_loans(db)
    logger.debug(f"[Loans] Returned {len(loans)} active loan(s)")
    return loans


@router.get("/active/member/{member_id}", response_model=List[schemas.LoanRecord])
async def read_active_loans_by_member(member_id: int, db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Loans] Active loans for member_id={member_id} requested by '{user.username}'")
    loans = await LibraryRepository.get_active_loans_by_member(db, member_id)
    logger.debug(f"[Loans] member_id={member_id} has {len(loans)} active loan(s)")
    return loans
