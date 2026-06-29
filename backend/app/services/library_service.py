"""
Business logic layer. All public methods are async and take an AsyncSession.
"""
import logging
from datetime import timedelta
from typing import Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.database import get_naive_utc_now
from app.repositories.library_repo import LibraryRepository

logger = logging.getLogger("library_audit")


class PolicyEngine:
    """Pure functions over policy tiers - no DB access, easy to unit test."""

    @staticmethod
    def calculate_fine(tiers, days_overdue: int) -> float:
        if days_overdue <= 0 or not tiers:
            return 0.0

        active_tier = None
        for tier in sorted(tiers, key=lambda t: t.threshold_days):
            if days_overdue >= tier.threshold_days:
                active_tier = tier

        if active_tier is None:
            return 0.0

        extra_days = days_overdue - active_tier.threshold_days
        return float(active_tier.flat_fine) + float(active_tier.daily_increment) * extra_days

    @staticmethod
    def is_blacklist_triggered(tiers, days_overdue: int) -> bool:
        if days_overdue <= 0:
            return False
        for tier in tiers:
            if tier.triggers_blacklist and days_overdue >= tier.threshold_days:
                return True
        return False


class LibraryService:
    @staticmethod
    async def sync_blacklists(db: AsyncSession) -> int:
        logger.debug("[Service] Running blacklist sync against active loans")
        tiers = await LibraryRepository.list_policy_tiers(db)
        now = get_naive_utc_now()
        active_loans = await LibraryRepository.get_active_loans(db)
        logger.debug(f"[Service] Blacklist sync: evaluating {len(active_loans)} active loan(s) against {len(tiers)} tier(s)")

        flagged_member_ids = set()
        for loan in active_loans:
            days_overdue = (now - loan.due_at).days
            if days_overdue > 0:
                logger.debug(f"[Service] Loan id={loan.id} member_id={loan.member_id} overdue by {days_overdue}d")
            if PolicyEngine.is_blacklist_triggered(tiers, days_overdue):
                flagged_member_ids.add(loan.member_id)
                logger.warning(f"[Service] Blacklist triggered — member_id={loan.member_id} overdue={days_overdue}d")

        blacklisted_count = 0
        for member_id in flagged_member_ids:
            member = await LibraryRepository.get_member(db, member_id)
            if member and not member.is_blacklisted:
                member.is_blacklisted = True
                blacklisted_count += 1
                logger.warning(f"[Service] MEMBER SUSPENDED — id={member_id} '{member.name}'")

        await db.commit()
        logger.info(f"[Service] Blacklist sync complete — {blacklisted_count} new suspension(s)")
        return blacklisted_count

    @staticmethod
    async def borrow_book(db: AsyncSession, member_id: int, book_id: int):
        logger.debug(f"[Service] borrow_book called: member_id={member_id} book_id={book_id}")
        await LibraryService.sync_blacklists(db)  # auto-sync before borrowing

        member = await LibraryRepository.get_member(db, member_id)
        if not member:
            logger.warning(f"[Service] BORROW REJECTED — member_id={member_id} not found")
            raise HTTPException(status_code=404, detail="Member does not exist.")
        if member.is_blacklisted:
            logger.warning(f"[Service] BORROW BLOCKED — member '{member.name}' (id={member_id}) is suspended")
            raise HTTPException(
                status_code=403, detail="Account suspended due to unpaid fines or severe overdues."
            )

        book = await LibraryRepository.get_book(db, book_id)
        if not book or not book.is_available:
            logger.warning(f"[Service] BORROW REJECTED — book_id={book_id} unavailable or not found")
            raise HTTPException(status_code=400, detail="Book is currently unavailable.")

        max_copies_setting = await LibraryRepository.get_setting(db, "max_copies_per_title")
        max_copies = int(max_copies_setting.setting_value) if max_copies_setting else 1
        logger.debug(f"[Service] Policy: max_copies_per_title={max_copies}")

        active_isbn_count = await LibraryRepository.count_active_loans_by_isbn(db, member_id, book.isbn)
        logger.debug(f"[Service] Member id={member_id} already holds {active_isbn_count} copy(ies) of ISBN '{book.isbn}'")
        if active_isbn_count >= max_copies:
            logger.warning(
                f"[Service] BORROW REJECTED — policy violation: member_id={member_id} "
                f"already holds {active_isbn_count}/{max_copies} copies of '{book.title}'"
            )
            raise HTTPException(
                status_code=403,
                detail=f"Policy violation: Cannot borrow more than {max_copies} copy of the same title.",
            )

        book.is_available = False
        due_date = get_naive_utc_now() + timedelta(days=settings.default_loan_days)

        from app.models.database import BorrowRecordModel

        loan = BorrowRecordModel(member_id=member_id, book_id=book_id, due_at=due_date)
        db.add(loan)
        await db.commit()
        await db.refresh(loan, attribute_names=["book", "member"])
        logger.info(
            f"[Service] BOOK BORROWED — loan_id={loan.id} member='{member.name}' "
            f"book='{book.title}' isbn='{book.isbn}' due={due_date.date()}"
        )
        return loan

    @staticmethod
    async def return_book(db: AsyncSession, book_id: int) -> Tuple[str, float, bool]:
        logger.debug(f"[Service] return_book called: book_id={book_id}")
        book = await LibraryRepository.get_book(db, book_id)
        loan = await LibraryRepository.get_active_loan_by_book(db, book_id)
        if not loan:
            logger.warning(f"[Service] RETURN REJECTED — no active loan for book_id={book_id}")
            raise HTTPException(status_code=400, detail="No active borrowing record found.")

        now = get_naive_utc_now()
        days_overdue = (now - loan.due_at).days
        if days_overdue > 0:
            logger.warning(f"[Service] Book id={book_id} is overdue by {days_overdue} day(s)")
        else:
            logger.debug(f"[Service] Book id={book_id} returned on time ({-days_overdue}d early)")

        tiers = await LibraryRepository.list_policy_tiers(db)
        fine_amount = PolicyEngine.calculate_fine(tiers, days_overdue)
        should_blacklist = PolicyEngine.is_blacklist_triggered(tiers, days_overdue)
        logger.debug(f"[Service] Fine calculated: ₹{fine_amount:.2f} | blacklist_trigger={should_blacklist}")

        loan.returned_at = now
        book.is_available = True

        member = await LibraryRepository.get_member(db, loan.member_id)
        member_blacklisted = False
        if member:
            if fine_amount > 0:
                old_fines = float(member.total_unpaid_fines)
                member.total_unpaid_fines = old_fines + fine_amount
                logger.warning(
                    f"[Service] FINE APPLIED — member '{member.name}' id={member.id} "
                    f"+₹{fine_amount:.2f} (total=₹{member.total_unpaid_fines:.2f})"
                )
            if should_blacklist and not member.is_blacklisted:
                member.is_blacklisted = True
                member_blacklisted = True
                logger.warning(
                    f"[Service] MEMBER BLACKLISTED ON RETURN — id={member.id} '{member.name}' "
                    f"overdue={days_overdue}d"
                )

        await db.commit()
        logger.info(
            f"[Service] BOOK RETURNED — loan_id={loan.id} book='{book.title}' "
            f"member='{member.name if member else loan.member_id}' "
            f"fine=₹{fine_amount:.2f} blacklisted={member_blacklisted}"
        )
        return "Book returned successfully.", fine_amount, member_blacklisted
