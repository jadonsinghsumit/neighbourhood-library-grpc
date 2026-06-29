"""
Async SQLAlchemy 2.0 ORM layer.

Everything here is async end-to-end: async engine, AsyncSession, async
generator dependency. There is no sync Session anywhere in this app -
mixing sync calls into an async FastAPI app is what causes blocking /
event-loop-starvation bugs, so we deliberately keep this single-path.
"""
import secrets
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base, relationship

from app.core.config import settings

connect_args = {}
if settings.database_url.startswith("sqlite"):
    # aiosqlite-specific: allow the single test/dev connection to be reused
    # across the async event loop without "different thread" errors.
    connect_args = {"check_same_thread": False}

engine = create_async_engine(settings.database_url, echo=False, future=True, connect_args=connect_args)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


def get_naive_utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def generate_unique_member_code(session: AsyncSession) -> int:
    for _ in range(1000):
        code = 100000 + secrets.randbelow(900000)
        result = await session.execute(select(MemberModel).where(MemberModel.member_code == code))
        if result.scalar_one_or_none() is None:
            return code
    raise RuntimeError("Failed to generate unique 6-digit member ID code.")


class BookModel(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    author = Column(String(255), nullable=False)
    isbn = Column(String(20), index=True, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)


class MemberModel(Base):
    __tablename__ = "members"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    phone = Column(String(20), nullable=True)
    member_code = Column(Integer, unique=True, index=True, nullable=False)
    is_blacklisted = Column(Boolean, default=False, nullable=False)
    total_unpaid_fines = Column(Numeric(10, 2), default=0.00, nullable=False)


class BorrowRecordModel(Base):
    __tablename__ = "borrow_records"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id", ondelete="RESTRICT"), nullable=False)
    book_id = Column(Integer, ForeignKey("books.id", ondelete="RESTRICT"), nullable=False)
    borrowed_at = Column(DateTime, default=get_naive_utc_now, nullable=False)
    due_at = Column(DateTime, nullable=False)
    returned_at = Column(DateTime, nullable=True)

    book = relationship("BookModel", lazy="selectin")
    member = relationship("MemberModel", lazy="selectin")


class PolicyTierModel(Base):
    """
    Admin-defined overdue policy tier.

    A loan is "in" the tier with the highest threshold_days that is <= the
    loan's current days_overdue. Fine = flat_fine + daily_increment * (days
    beyond that tier's threshold). If triggers_blacklist is true on any tier
    whose threshold has been reached, the member is blacklisted.

    Example matching the original ask:
      threshold=2,  flat=10,  daily_increment=0,  blacklist=False
      threshold=5,  flat=50,  daily_increment=20, blacklist=False
      threshold=10, flat=150, daily_increment=25, blacklist=False
      threshold=15, flat=300, daily_increment=30, blacklist=True
      threshold=30, flat=750, daily_increment=50, blacklist=True
    """

    __tablename__ = "policy_tiers"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String(120), nullable=False)
    threshold_days = Column(Integer, nullable=False, unique=True)
    flat_fine = Column(Numeric(10, 2), nullable=False, default=0)
    daily_increment = Column(Numeric(10, 2), nullable=False, default=0)
    triggers_blacklist = Column(Boolean, nullable=False, default=False)


class AppSettingModel(Base):
    """Simple scalar admin settings that aren't tiered (e.g. max copies/title)."""

    __tablename__ = "app_settings"

    setting_key = Column(String(50), primary_key=True)
    setting_value = Column(Numeric(10, 2), nullable=False)
    description = Column(String(255))


class StaffUserModel(Base):
    __tablename__ = "staff_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="staff")  # "admin" | "staff"
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=get_naive_utc_now, nullable=False)


class OTPRecordModel(Base):
    """OTP for existing-member contact updates."""

    __tablename__ = "otp_records"

    id = Column(Integer, primary_key=True, index=True)
    member_id = Column(Integer, ForeignKey("members.id", ondelete="CASCADE"), nullable=False)
    otp_code = Column(String(6), nullable=False)
    purpose = Column(String(50), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=get_naive_utc_now, nullable=False)


class ContactVerificationModel(Base):
    """OTP for pre-registration email/phone verification (before member exists)."""

    __tablename__ = "contact_verifications"

    id = Column(Integer, primary_key=True, index=True)
    contact = Column(String(255), nullable=False)  # email or phone
    otp_code = Column(String(6), nullable=False)
    purpose = Column(String(50), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=get_naive_utc_now, nullable=False)
