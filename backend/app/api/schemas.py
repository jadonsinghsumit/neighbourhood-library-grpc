from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── Policy tiers ──────────────────────────────────────────────────────────────
class PolicyTierBase(BaseModel):
    label: str
    threshold_days: int = Field(ge=1, description="Overdue days at/after which this tier activates")
    flat_fine: float = Field(ge=0)
    daily_increment: float = Field(ge=0, default=0)
    triggers_blacklist: bool = False


class PolicyTierCreate(PolicyTierBase):
    pass


class PolicyTierUpdate(BaseModel):
    label: Optional[str] = None
    threshold_days: Optional[int] = Field(default=None, ge=1)
    flat_fine: Optional[float] = Field(default=None, ge=0)
    daily_increment: Optional[float] = Field(default=None, ge=0)
    triggers_blacklist: Optional[bool] = None


class PolicyTier(PolicyTierBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


# ── App settings ──────────────────────────────────────────────────────────────
class AppSetting(BaseModel):
    setting_key: str
    setting_value: float
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AppSettingUpdate(BaseModel):
    setting_value: float


# ── Books ─────────────────────────────────────────────────────────────────────
class BookCreate(BaseModel):
    title: str
    author: str
    isbn: str
    quantity: Optional[int] = 1


class Book(BaseModel):
    id: int
    title: str
    author: str
    isbn: str
    is_available: bool

    model_config = ConfigDict(from_attributes=True)


class GroupedInventory(BaseModel):
    title: str
    author: str
    isbn: str
    total_copies: int
    available_copies: int


class BookAdminUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    new_isbn: Optional[str] = None
    new_total_quantity: Optional[int] = Field(default=None, ge=1)


class BookUpdateResult(BaseModel):
    isbn: str
    title: str
    author: str
    total_copies: int
    available_copies: int
    loaned_copies: int


# ── Members ───────────────────────────────────────────────────────────────────
class MemberCreate(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    email_otp: Optional[str] = None  # required when otp_new_member_email setting == 1
    phone_otp: Optional[str] = None  # required when otp_new_member_sms setting == 1


class Member(BaseModel):
    id: int
    name: str
    email: str
    phone: Optional[str] = None
    member_code: int
    is_blacklisted: bool
    total_unpaid_fines: float

    model_config = ConfigDict(from_attributes=True)


# ── Loans ─────────────────────────────────────────────────────────────────────
class LoanRequest(BaseModel):
    member_id: int
    book_id: int


class ReturnRequest(BaseModel):
    book_id: int


class ReturnResult(BaseModel):
    message: str
    fine_incurred: float
    member_blacklisted: bool


class LoanRecord(BaseModel):
    id: int
    member_id: int
    book_id: int
    borrowed_at: datetime
    due_at: datetime
    returned_at: Optional[datetime] = None
    book: Book
    member: Member

    model_config = ConfigDict(from_attributes=True)


# ── Auth ──────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str
    role: str = Field(pattern="^(admin|staff)$")


class TokenResponse(BaseModel):
    access_token: str
    role: str
    username: str


# ── Staff users ───────────────────────────────────────────────────────────────
class StaffUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6)
    role: str = Field(default="staff", pattern="^(admin|staff)$")


class StaffUserUpdate(BaseModel):
    password: Optional[str] = Field(default=None, min_length=6)
    role: Optional[str] = Field(default=None, pattern="^(admin|staff)$")
    is_active: Optional[bool] = None


class StaffUserOut(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ── OTP ───────────────────────────────────────────────────────────────────────
class ContactOTPRequest(BaseModel):
    """Request OTP before updating an existing member's contact details."""
    member_id: int
    purpose: str = Field(pattern="^(update_email|update_phone|update_contact)$")


class ContactUpdateRequest(BaseModel):
    """Submit verified OTP alongside new contact details."""
    new_email: Optional[EmailStr] = None
    new_phone: Optional[str] = None
    otp_code: str
    purpose: str = Field(pattern="^(update_email|update_phone|update_contact)$")


class PreVerifyRequest(BaseModel):
    """Send OTP to a contact before new-member creation."""
    contact: str  # email or phone value
    purpose: str = Field(pattern="^(verify_email|verify_phone)$")


class PreVerifyConfirm(BaseModel):
    contact: str
    purpose: str
    otp_code: str


# ── Frontend logging ──────────────────────────────────────────────────────────
class FrontendLogPayload(BaseModel):
    level: str = Field(pattern="^(debug|info|warn|warning|error|critical)$")
    message: str = Field(max_length=2000)
