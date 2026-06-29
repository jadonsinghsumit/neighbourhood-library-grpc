import logging
import re
from typing import List

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.models.database import get_db
from app.repositories.library_repo import LibraryRepository
from app.services.otp.service import (
    check_contact_verification,
    consume_contact_verification,
    consume_member_otp,
    issue_contact_verification,
    issue_member_otp,
)

router = APIRouter(prefix="/api/v1/members", tags=["members"])
logger = logging.getLogger("library_audit")


def _validate_email_format(email: str) -> None:
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as exc:
        raise HTTPException(400, f"Invalid email address: {exc}")


def _validate_phone_format(phone: str) -> None:
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 9 or len(digits) > 15:
        raise HTTPException(400, "Phone number must contain 9–15 digits (including country code)")


@router.get("/", response_model=List[schemas.Member])
async def read_members(db: AsyncSession = Depends(get_db), user=Depends(get_current_user)):
    logger.debug(f"[Members] List all members — requested by '{user.username}'")
    members = await LibraryRepository.list_members(db)
    logger.debug(f"[Members] Returned {len(members)} member(s)")
    return members


@router.post("/", response_model=schemas.Member, status_code=status.HTTP_201_CREATED)
async def create_member(
    member: schemas.MemberCreate,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    logger.info(f"[Members] REGISTER ATTEMPT — name='{member.name}' email='{member.email}' phone='{member.phone}' | by '{user.username}'")
    _validate_email_format(member.email)
    if member.phone:
        _validate_phone_format(member.phone)

    existing = await LibraryRepository.get_member_by_email(db, member.email)
    if existing:
        logger.warning(f"[Members] REGISTER REJECTED — email '{member.email}' already registered (id={existing.id})")
        raise HTTPException(400, "Email ID is already linked to another member.")

    if member.phone:
        existing_phone = await LibraryRepository.get_member_by_phone(db, member.phone)
        if existing_phone:
            logger.warning(f"[Members] REGISTER REJECTED — phone '{member.phone}' already registered (id={existing_phone.id})")
            raise HTTPException(400, "Phone number is already linked to another member.")

    email_otp_setting = await LibraryRepository.get_setting(db, "otp_new_member_email")
    sms_otp_setting = await LibraryRepository.get_setting(db, "otp_new_member_sms")

    if email_otp_setting and float(email_otp_setting.setting_value) == 1:
        if not member.email_otp:
            logger.warning(f"[Members] REGISTER REJECTED — email OTP required but not provided for '{member.email}'")
            raise HTTPException(400, "Email OTP is required. Call /members/pre-verify first.")
        logger.debug(f"[Members] Verifying email OTP for '{member.email}'")
        verified = await consume_contact_verification(db, member.email, "verify_email", member.email_otp)
        if not verified:
            logger.warning(f"[Members] REGISTER REJECTED — invalid/expired email OTP for '{member.email}'")
            raise HTTPException(400, "Invalid or expired email OTP")
        logger.info(f"[Members] Email OTP verified for '{member.email}'")

    if sms_otp_setting and float(sms_otp_setting.setting_value) == 1 and member.phone:
        if not member.phone_otp:
            logger.warning(f"[Members] REGISTER REJECTED — phone OTP required but not provided for '{member.phone}'")
            raise HTTPException(400, "Phone OTP is required. Call /members/pre-verify first.")
        logger.debug(f"[Members] Verifying phone OTP for '{member.phone}'")
        verified = await consume_contact_verification(db, member.phone, "verify_phone", member.phone_otp)
        if not verified:
            logger.warning(f"[Members] REGISTER REJECTED — invalid/expired phone OTP for '{member.phone}'")
            raise HTTPException(400, "Invalid or expired phone OTP")
        logger.info(f"[Members] Phone OTP verified for '{member.phone}'")

    new_member = await LibraryRepository.create_member(db, member.name, member.email, member.phone)
    logger.info(f"[Members] MEMBER REGISTERED — id={new_member.id} code={new_member.member_code} name='{new_member.name}' email='{new_member.email}'")
    return new_member


@router.post("/pre-verify")
async def pre_verify_contact(
    payload: schemas.PreVerifyRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Validate contact format, generate OTP, and attempt delivery.
    Returns dev_otp only when no real delivery channel is configured."""
    logger.info(f"[Members] PRE-VERIFY OTP — contact='{payload.contact}' purpose='{payload.purpose}' | by '{user.username}'")
    if payload.purpose == "verify_email":
        _validate_email_format(payload.contact)
    elif payload.purpose == "verify_phone":
        _validate_phone_format(payload.contact)

    code, delivered = await issue_contact_verification(db, payload.contact, payload.purpose)
    if delivered:
        logger.info(f"[Members] OTP DELIVERED — contact='{payload.contact}' purpose='{payload.purpose}'")
    else:
        logger.warning(f"[Members] OTP DEV-MODE — contact='{payload.contact}' no delivery channel configured")
    result: dict = {"delivered": delivered}
    if not delivered:
        result["dev_otp"] = code  # visible in UI only when SMTP/SMS not configured
    return result


@router.post("/pre-verify/check")
async def check_pre_verify(
    payload: schemas.PreVerifyConfirm,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Validate OTP without consuming it — for UI feedback before registration submits."""
    logger.debug(f"[Members] PRE-VERIFY CHECK — contact='{payload.contact}' purpose='{payload.purpose}' | by '{user.username}'")
    valid = await check_contact_verification(db, payload.contact, payload.purpose, payload.otp_code)
    if not valid:
        logger.warning(f"[Members] PRE-VERIFY CHECK FAILED — invalid/expired OTP for '{payload.contact}'")
        raise HTTPException(400, "Invalid or expired OTP")
    logger.info(f"[Members] PRE-VERIFY CHECK OK — contact='{payload.contact}' purpose='{payload.purpose}'")
    return {"verified": True}


@router.post("/pre-verify/confirm")
async def confirm_pre_verify(
    payload: schemas.PreVerifyConfirm,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    logger.debug(f"[Members] PRE-VERIFY CONFIRM — contact='{payload.contact}' purpose='{payload.purpose}' | by '{user.username}'")
    verified = await consume_contact_verification(db, payload.contact, payload.purpose, payload.otp_code)
    if not verified:
        logger.warning(f"[Members] PRE-VERIFY CONFIRM FAILED — invalid/expired OTP for '{payload.contact}'")
        raise HTTPException(400, "Invalid or expired OTP")
    logger.info(f"[Members] PRE-VERIFY CONFIRMED — contact='{payload.contact}' purpose='{payload.purpose}'")
    return {"message": "Contact verified successfully"}


@router.post("/{member_id}/request-contact-otp")
async def request_contact_otp(
    member_id: int,
    payload: schemas.ContactOTPRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    """Send OTP to the member's current email AND phone before updating either."""
    logger.info(f"[Members] REQUEST CONTACT OTP — member_id={member_id} purpose='{payload.purpose}' | by '{user.username}'")
    member = await LibraryRepository.get_member(db, member_id)
    if not member:
        logger.warning(f"[Members] REQUEST CONTACT OTP — member_id={member_id} not found")
        raise HTTPException(404, "Member not found")
    code, delivered = await issue_member_otp(
        db,
        member_id,
        payload.purpose,
        send_to_email=member.email,
        send_to_phone=member.phone,
    )
    if delivered:
        logger.info(f"[Members] CONTACT OTP DELIVERED — member_id={member_id} '{member.name}' email='{member.email}'")
    else:
        logger.warning(f"[Members] CONTACT OTP DEV-MODE — member_id={member_id} no delivery channel configured")
    result: dict = {"delivered": delivered}
    if not delivered:
        result["dev_otp"] = code
    return result


@router.put("/{member_id}/update-contact", response_model=schemas.Member)
async def update_contact(
    member_id: int,
    payload: schemas.ContactUpdateRequest,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    logger.info(
        f"[Members] UPDATE CONTACT — member_id={member_id} "
        f"new_email='{payload.new_email}' new_phone='{payload.new_phone}' | by '{user.username}'"
    )
    if payload.new_email:
        _validate_email_format(payload.new_email)
    if payload.new_phone:
        _validate_phone_format(payload.new_phone)

    member = await LibraryRepository.get_member(db, member_id)
    if not member:
        logger.warning(f"[Members] UPDATE CONTACT — member_id={member_id} not found")
        raise HTTPException(404, "Member not found")

    if payload.new_email:
        clash = await LibraryRepository.get_member_by_email(db, payload.new_email)
        if clash and clash.id != member_id:
            logger.warning(f"[Members] UPDATE CONTACT REJECTED — email '{payload.new_email}' in use by member_id={clash.id}")
            raise HTTPException(400, "Email ID is already linked to another member.")

    if payload.new_phone:
        clash = await LibraryRepository.get_member_by_phone(db, payload.new_phone)
        if clash and clash.id != member_id:
            logger.warning(f"[Members] UPDATE CONTACT REJECTED — phone '{payload.new_phone}' in use by member_id={clash.id}")
            raise HTTPException(400, "Phone number is already linked to another member.")

    verified = await consume_member_otp(db, member_id, payload.purpose, payload.otp_code)
    if not verified:
        logger.warning(f"[Members] UPDATE CONTACT REJECTED — invalid/expired OTP for member_id={member_id}")
        raise HTTPException(400, "Invalid or expired OTP")

    updated = await LibraryRepository.update_member_contact(
        db, member_id, payload.new_email, payload.new_phone
    )
    logger.info(
        f"[Members] CONTACT UPDATED — member_id={member_id} '{member.name}' "
        f"email='{updated.email}' phone='{updated.phone}'"
    )
    return updated


@router.delete("/{member_id}", status_code=status.HTTP_200_OK)
async def delete_member(
    member_id: int,
    db: AsyncSession = Depends(get_db),
    admin=Depends(require_admin),
):
    """
    Admin: permanently delete a member.
    Blocked if the member still has books on loan or has unpaid fines outstanding.
    All returned loan history is removed before the member row is deleted.
    """
    logger.warning(f"[Members] DELETE ATTEMPT — member_id={member_id} | by '{admin.username}'")

    member = await LibraryRepository.get_member(db, member_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Member not found")

    # Guard 1 — outstanding loans
    active_loans = await LibraryRepository.count_active_loans_for_member(db, member_id)
    if active_loans > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete — member has {active_loans} book(s) currently on loan. "
                   "Return all borrowed books before deleting this member.",
        )

    # Guard 2 — unpaid fines
    unpaid = float(member.total_unpaid_fines)
    if unpaid > 0:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot delete — member has ₹{unpaid:.2f} in unpaid fines. "
                   "Clear all outstanding fines before deleting this member.",
        )

    result = await LibraryRepository.delete_member(db, member_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Member not found")

    logger.warning(f"[Members] MEMBER DELETED — member_id={member_id} name='{member.name}' | by '{admin.username}'")
    return {"detail": "Member deleted successfully."}
