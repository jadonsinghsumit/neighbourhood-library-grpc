"""
Async data-access layer. Every method awaits the session - no sync
SQLAlchemy calls anywhere here.
"""
from typing import List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.database import (
    AppSettingModel,
    BookModel,
    BorrowRecordModel,
    MemberModel,
    PolicyTierModel,
    StaffUserModel,
    generate_unique_member_code,
)

DEFAULT_TIERS = [
    dict(label="Minor late fee", threshold_days=2, flat_fine=10, daily_increment=0, triggers_blacklist=False),
    dict(label="Extended overdue", threshold_days=5, flat_fine=50, daily_increment=20, triggers_blacklist=False),
    dict(label="Severe overdue", threshold_days=10, flat_fine=150, daily_increment=25, triggers_blacklist=False),
    dict(label="Pre-suspension warning", threshold_days=15, flat_fine=300, daily_increment=30, triggers_blacklist=True),
    dict(label="Account suspension", threshold_days=30, flat_fine=750, daily_increment=50, triggers_blacklist=True),
]

DEFAULT_SETTINGS = [
    ("max_copies_per_title", 1, "Max active copies of the same ISBN a single member may hold at once"),
    ("otp_new_member_email", 0, "Require email OTP verification when registering a new member (0=off, 1=on)"),
    ("otp_new_member_sms", 0, "Require SMS OTP verification when registering a new member (0=off, 1=on)"),
]


class LibraryRepository:
    # ---------------- seeding ----------------
    @staticmethod
    async def seed_defaults(db: AsyncSession) -> None:
        existing_tiers = (await db.execute(select(PolicyTierModel))).scalars().first()
        if not existing_tiers:
            for t in DEFAULT_TIERS:
                db.add(PolicyTierModel(**t))

        for key, value, description in DEFAULT_SETTINGS:
            existing = await db.execute(select(AppSettingModel).where(AppSettingModel.setting_key == key))
            if existing.scalar_one_or_none() is None:
                db.add(AppSettingModel(setting_key=key, setting_value=value, description=description))

        # Seed default admin user only when no admin-role user exists at all
        any_admin = await db.execute(
            select(StaffUserModel).where(StaffUserModel.role == "admin")
        )
        if any_admin.scalar_one_or_none() is None:
            db.add(StaffUserModel(
                username="admin",
                password_hash=hash_password("admin1234"),
                role="admin",
                is_active=True,
            ))

        await db.commit()

    # ---------------- policy tiers ----------------
    @staticmethod
    async def list_policy_tiers(db: AsyncSession) -> List[PolicyTierModel]:
        result = await db.execute(select(PolicyTierModel).order_by(PolicyTierModel.threshold_days))
        return list(result.scalars().all())

    @staticmethod
    async def get_policy_tier(db: AsyncSession, tier_id: int) -> Optional[PolicyTierModel]:
        result = await db.execute(select(PolicyTierModel).where(PolicyTierModel.id == tier_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_policy_tier_by_threshold(db: AsyncSession, threshold_days: int) -> Optional[PolicyTierModel]:
        result = await db.execute(select(PolicyTierModel).where(PolicyTierModel.threshold_days == threshold_days))
        return result.scalar_one_or_none()

    @staticmethod
    async def create_policy_tier(db: AsyncSession, data: dict) -> PolicyTierModel:
        tier = PolicyTierModel(**data)
        db.add(tier)
        await db.commit()
        await db.refresh(tier)
        return tier

    @staticmethod
    async def update_policy_tier(db: AsyncSession, tier_id: int, data: dict) -> Optional[PolicyTierModel]:
        tier = await LibraryRepository.get_policy_tier(db, tier_id)
        if not tier:
            return None
        for key, value in data.items():
            if value is not None:
                setattr(tier, key, value)
        await db.commit()
        await db.refresh(tier)
        return tier

    @staticmethod
    async def delete_policy_tier(db: AsyncSession, tier_id: int) -> bool:
        tier = await LibraryRepository.get_policy_tier(db, tier_id)
        if not tier:
            return False
        await db.delete(tier)
        await db.commit()
        return True

    # ---------------- app settings ----------------
    @staticmethod
    async def list_settings(db: AsyncSession) -> List[AppSettingModel]:
        result = await db.execute(select(AppSettingModel).order_by(AppSettingModel.setting_key))
        return list(result.scalars().all())

    @staticmethod
    async def get_setting(db: AsyncSession, key: str) -> Optional[AppSettingModel]:
        result = await db.execute(select(AppSettingModel).where(AppSettingModel.setting_key == key))
        return result.scalar_one_or_none()

    @staticmethod
    async def update_setting(db: AsyncSession, key: str, value: float) -> Optional[AppSettingModel]:
        setting = await LibraryRepository.get_setting(db, key)
        if not setting:
            return None
        setting.setting_value = value
        await db.commit()
        await db.refresh(setting)
        return setting

    # ---------------- books ----------------
    @staticmethod
    async def list_books(db: AsyncSession) -> List[BookModel]:
        result = await db.execute(select(BookModel))
        return list(result.scalars().all())

    @staticmethod
    async def get_book(db: AsyncSession, book_id: int) -> Optional[BookModel]:
        result = await db.execute(select(BookModel).where(BookModel.id == book_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_book_by_isbn(db: AsyncSession, isbn: str) -> Optional[BookModel]:
        normalized_isbn = isbn.strip().upper()
        result = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized_isbn))
        return result.scalars().first()

    @staticmethod
    async def get_grouped_inventory(db: AsyncSession) -> List[dict]:
        sub_avail = (
            select(
                func.upper(BookModel.isbn).label("isbn"),
                func.count(BookModel.id).label("avail_count"),
            )
            .where(BookModel.is_available == True)  # noqa: E712
            .group_by(func.upper(BookModel.isbn))
            .subquery()
        )

        stmt = (
            select(
                BookModel.title,
                BookModel.author,
                func.upper(BookModel.isbn).label("normalized_isbn"),
                func.count(BookModel.id).label("total_count"),
                func.coalesce(sub_avail.c.avail_count, 0).label("available_count"),
            )
            .outerjoin(sub_avail, func.upper(BookModel.isbn) == sub_avail.c.isbn)
            .group_by(BookModel.title, BookModel.author, func.upper(BookModel.isbn), sub_avail.c.avail_count)
        )

        result = await db.execute(stmt)
        rows = result.all()
        return [
            {"title": r[0], "author": r[1], "isbn": r[2], "total_copies": r[3], "available_copies": r[4]}
            for r in rows
        ]

    @staticmethod
    async def create_or_increment_book(
        db: AsyncSession, title: str, author: str, isbn: str, quantity: int = 1
    ) -> Optional[BookModel]:
        normalized_isbn = isbn.strip().upper()
        existing_result = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized_isbn))
        existing_copies = list(existing_result.scalars().all())
        if existing_copies:
            for copy in existing_copies:
                copy.title = title
                copy.author = author
                copy.isbn = normalized_isbn
            await db.flush()

        new_copies = []
        for _ in range(quantity):
            new_copy = BookModel(title=title, author=author, isbn=normalized_isbn, is_available=True)
            db.add(new_copy)
            new_copies.append(new_copy)

        await db.commit()
        for nc in new_copies:
            await db.refresh(nc)
        return new_copies[0] if new_copies else None

    @staticmethod
    async def count_loaned_copies_by_isbn(db: AsyncSession, isbn: str) -> int:
        """Count copies currently on loan (no returned_at) for a given ISBN."""
        normalized = isbn.strip().upper()
        result = await db.execute(
            select(func.count(BorrowRecordModel.id))
            .join(BookModel, BorrowRecordModel.book_id == BookModel.id)
            .where(
                func.upper(BookModel.isbn) == normalized,
                BorrowRecordModel.returned_at.is_(None),
            )
        )
        return result.scalar() or 0

    @staticmethod
    async def update_books_by_isbn(
        db: AsyncSession,
        isbn: str,
        title: Optional[str] = None,
        author: Optional[str] = None,
        new_isbn: Optional[str] = None,
    ) -> int:
        """Update metadata on every copy sharing the given ISBN. Returns copy count."""
        normalized = isbn.strip().upper()
        result = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized))
        copies = list(result.scalars().all())
        new_normalized = new_isbn.strip().upper() if new_isbn else None
        for copy in copies:
            if title is not None:
                copy.title = title
            if author is not None:
                copy.author = author
            if new_normalized is not None:
                copy.isbn = new_normalized
        await db.commit()
        return len(copies)

    @staticmethod
    async def adjust_quantity_by_isbn(
        db: AsyncSession, isbn: str, new_total: int, loaned_count: int
    ) -> dict:
        """
        Set the total copy count for an ISBN to new_total.
        Caller must ensure new_total >= loaned_count.
        Removes only available (not loaned) copies when reducing.
        Returns {total_copies, available_copies}.
        """
        normalized = isbn.strip().upper()
        result = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized))
        copies = list(result.scalars().all())
        current_total = len(copies)

        if new_total > current_total:
            first = copies[0]
            for _ in range(new_total - current_total):
                db.add(BookModel(title=first.title, author=first.author, isbn=normalized, is_available=True))
        elif new_total < current_total:
            available = [c for c in copies if c.is_available]
            to_remove = current_total - new_total
            for copy in available[:to_remove]:
                await db.delete(copy)

        await db.commit()

        result2 = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized))
        updated = list(result2.scalars().all())
        avail = sum(1 for c in updated if c.is_available)
        return {"total_copies": len(updated), "available_copies": avail}

    @staticmethod
    async def delete_books_by_isbn(db: AsyncSession, isbn: str) -> bool:
        """Delete all copies of an ISBN. Returns False (without deleting) if any copy is on loan."""
        loaned = await LibraryRepository.count_loaned_copies_by_isbn(db, isbn)
        if loaned > 0:
            return False
        normalized = isbn.strip().upper()
        result = await db.execute(select(BookModel).where(func.upper(BookModel.isbn) == normalized))
        copies = list(result.scalars().all())
        for copy in copies:
            await db.delete(copy)
        await db.commit()
        return True

    # ---------------- members ----------------
    @staticmethod
    async def list_members(db: AsyncSession) -> List[MemberModel]:
        result = await db.execute(select(MemberModel))
        return list(result.scalars().all())

    @staticmethod
    async def get_member(db: AsyncSession, member_id: int) -> Optional[MemberModel]:
        result = await db.execute(select(MemberModel).where(MemberModel.id == member_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_member_by_email(db: AsyncSession, email: str) -> Optional[MemberModel]:
        result = await db.execute(select(MemberModel).where(MemberModel.email == email))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_member_by_phone(db: AsyncSession, phone: str) -> Optional[MemberModel]:
        result = await db.execute(select(MemberModel).where(MemberModel.phone == phone))
        return result.scalar_one_or_none()

    @staticmethod
    async def create_member(db: AsyncSession, name: str, email: str, phone: Optional[str] = None) -> MemberModel:
        code = await generate_unique_member_code(db)
        member = MemberModel(name=name, email=email, phone=phone, member_code=code)
        db.add(member)
        await db.commit()
        await db.refresh(member)
        return member

    @staticmethod
    async def count_active_loans_for_member(db: AsyncSession, member_id: int) -> int:
        """Count books currently on loan (not yet returned) for a member."""
        result = await db.execute(
            select(func.count(BorrowRecordModel.id)).where(
                BorrowRecordModel.member_id == member_id,
                BorrowRecordModel.returned_at.is_(None),
            )
        )
        return result.scalar() or 0

    @staticmethod
    async def delete_member(db: AsyncSession, member_id: int) -> Optional[dict]:
        """
        Admin delete a member.
        Caller must have already verified zero active loans and zero unpaid fines.
        Step 1 — delete all returned loan records to satisfy the FK RESTRICT.
        Step 2 — delete the member row (OTP records cascade-delete automatically).
        Returns {} on success, or None if the member was not found.
        """
        member = await LibraryRepository.get_member(db, member_id)
        if member is None:
            return None

        # Delete all (returned) loan records so FK RESTRICT is satisfied
        all_loans_result = await db.execute(
            select(BorrowRecordModel).where(BorrowRecordModel.member_id == member_id)
        )
        for loan in all_loans_result.scalars().all():
            await db.delete(loan)
        await db.flush()

        await db.delete(member)
        await db.commit()

        return {}

    # ---------------- loans ----------------
    @staticmethod
    async def count_active_loans_by_isbn(db: AsyncSession, member_id: int, isbn: str) -> int:
        normalized_isbn = isbn.strip().upper()
        result = await db.execute(
            select(func.count(BorrowRecordModel.id))
            .join(BookModel, BorrowRecordModel.book_id == BookModel.id)
            .where(
                BorrowRecordModel.member_id == member_id,
                BorrowRecordModel.returned_at.is_(None),
                func.upper(BookModel.isbn) == normalized_isbn,
            )
        )
        return result.scalar_one()

    @staticmethod
    async def get_active_loans(db: AsyncSession) -> List[BorrowRecordModel]:
        result = await db.execute(select(BorrowRecordModel).where(BorrowRecordModel.returned_at.is_(None)))
        return list(result.scalars().all())

    @staticmethod
    async def get_active_loans_by_member(db: AsyncSession, member_id: int) -> List[BorrowRecordModel]:
        result = await db.execute(
            select(BorrowRecordModel).where(
                BorrowRecordModel.member_id == member_id, BorrowRecordModel.returned_at.is_(None)
            )
        )
        return list(result.scalars().all())

    @staticmethod
    async def get_active_loan_by_book(db: AsyncSession, book_id: int) -> Optional[BorrowRecordModel]:
        result = await db.execute(
            select(BorrowRecordModel).where(
                BorrowRecordModel.book_id == book_id, BorrowRecordModel.returned_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def update_member_contact(
        db: AsyncSession,
        member_id: int,
        new_email: Optional[str],
        new_phone: Optional[str],
    ) -> Optional[MemberModel]:
        member = await LibraryRepository.get_member(db, member_id)
        if not member:
            return None
        if new_email:
            member.email = new_email
        if new_phone:
            member.phone = new_phone
        await db.commit()
        await db.refresh(member)
        return member
