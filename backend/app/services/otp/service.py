"""
OTP generation, verification, and delivery.

Email:  Sends via SMTP (set SMTP_USERNAME / SMTP_PASSWORD / SMTP_FROM_EMAIL in .env).
        For Gmail use an App Password: Google Account → Security → 2-Step Verification → App passwords.
SMS:    Sends via Fast2SMS (set FAST2SMS_API_KEY in .env) — works for Indian numbers.

When credentials are absent the OTP is written to library_audit log AND returned in the
API response as `dev_otp` so the frontend can display it directly during development.
"""
import asyncio
import logging
import secrets
import smtplib
import string
from datetime import timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.database import ContactVerificationModel, OTPRecordModel, get_naive_utc_now

logger = logging.getLogger("library_audit")
OTP_TTL_MINUTES = 10


def _generate_code() -> str:
    return "".join(secrets.choice(string.digits) for _ in range(6))


# ── Email delivery ─────────────────────────────────────────────────────────────

def _smtp_send_sync(to_email: str, code: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Your Library Hub OTP"
    msg["From"] = f"{settings.smtp_from_name} <{settings.smtp_from_email}>"
    msg["To"] = to_email
    html_body = f"""
    <div style="font-family:sans-serif;max-width:480px;margin:auto;padding:24px;border:1px solid #e5e7eb;border-radius:12px">
      <h2 style="color:#1e40af;margin-bottom:8px">Neighborhood Library Hub</h2>
      <p style="color:#374151">Your one-time verification code is:</p>
      <div style="font-size:38px;font-weight:800;letter-spacing:10px;color:#1e40af;padding:16px 0;text-align:center">
        {code}
      </div>
      <p style="color:#6b7280;font-size:13px">
        This code expires in <strong>{OTP_TTL_MINUTES} minutes</strong>.
        Do not share it with anyone.
      </p>
    </div>
    """
    msg.attach(MIMEText(html_body, "html"))
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.login(settings.smtp_username, settings.smtp_password)
        server.sendmail(settings.smtp_from_email, to_email, msg.as_string())


async def _send_email_otp(to_email: str, code: str) -> bool:
    """Returns True if email was actually sent, False if in dev-mode (no credentials)."""
    if not (settings.smtp_username and settings.smtp_password and settings.smtp_from_email):
        logger.info(f"[DEV-OTP-EMAIL] To:{to_email}  Code:****** (check UI dev-mode box; set SMTP_* in .env for real delivery)")
        return False
    try:
        await asyncio.to_thread(_smtp_send_sync, to_email, code)
        logger.info(f"[OTP-EMAIL-SENT] To:{to_email}")
        return True
    except Exception as exc:
        logger.error(f"[OTP-EMAIL-FAIL] To:{to_email}  Error:{type(exc).__name__}: {exc}")
        return False


# ── SMS delivery (Fast2SMS) ────────────────────────────────────────────────────

async def _send_sms_otp(to_phone: str, code: str) -> bool:
    """Returns True if SMS was actually sent, False if in dev-mode (no credentials).
    Tries Fast2SMS first, then 2Factor.in, then falls back to dev-mode log."""
    normalized = "".join(c for c in to_phone if c.isdigit())

    # ── Fast2SMS ──────────────────────────────────────────────────────────────
    if settings.fast2sms_api_key:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://www.fast2sms.com/dev/bulkV2",
                    headers={"authorization": settings.fast2sms_api_key},
                    params={"variables_values": code, "route": "otp", "numbers": normalized},
                )
            data = resp.json()
            if resp.status_code == 200 and data.get("return"):
                logger.info(f"[OTP-SMS-SENT via Fast2SMS] To:{to_phone}")
                return True
            logger.error(f"[OTP-SMS-FAIL Fast2SMS] To:{to_phone}  HTTP:{resp.status_code}")
        except Exception as exc:
            logger.error(f"[OTP-SMS-FAIL Fast2SMS] To:{to_phone}  Error:{type(exc).__name__}")

    # ── 2Factor.in ────────────────────────────────────────────────────────────
    if settings.two_factor_api_key:
        try:
            _2f_url = f"https://2factor.in/API/V1/{settings.two_factor_api_key}/SMS/{normalized}/{code}"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(_2f_url)
            data = resp.json()
            if data.get("Status") == "Success":
                logger.info(f"[OTP-SMS-SENT via 2Factor] To:{to_phone}")
                return True
            logger.error(f"[OTP-SMS-FAIL 2Factor] To:{to_phone}  Status:{data.get('Status')} Details:{data.get('Details')}")
        except Exception as exc:
            logger.error(f"[OTP-SMS-FAIL 2Factor] To:{to_phone}  Error:{type(exc).__name__}")

    # ── Twilio ────────────────────────────────────────────────────────────────
    if settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from_number:
        try:
            to_e164 = f"+{normalized}" if not to_phone.startswith("+") else to_phone
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json",
                    auth=(settings.twilio_account_sid, settings.twilio_auth_token),
                    data={
                        "From": settings.twilio_from_number,
                        "To": to_e164,
                        "Body": f"Your Library Hub OTP is {code}. Valid for {OTP_TTL_MINUTES} minutes. Do not share.",
                    },
                )
            if resp.status_code == 201:
                logger.info(f"[OTP-SMS-SENT via Twilio] To:{to_phone}")
                return True
            logger.error(f"[OTP-SMS-FAIL Twilio] To:{to_phone}  HTTP:{resp.status_code}")
        except Exception as exc:
            logger.error(f"[OTP-SMS-FAIL Twilio] To:{to_phone}  Error:{type(exc).__name__}")

    # ── Dev-mode fallback ─────────────────────────────────────────────────────
    logger.info(f"[DEV-OTP-SMS] To:{to_phone}  Code:****** (check UI dev-mode box; configure SMS provider in .env for real delivery)")
    return False


# ── For existing-member contact updates ───────────────────────────────────────

async def issue_member_otp(
    db: AsyncSession,
    member_id: int,
    purpose: str,
    send_to_email: Optional[str] = None,
    send_to_phone: Optional[str] = None,
) -> tuple[str, bool]:
    """Returns (otp_code, delivered) where delivered=True if at least one channel actually sent."""
    code = _generate_code()
    expires_at = get_naive_utc_now() + timedelta(minutes=OTP_TTL_MINUTES)
    db.add(OTPRecordModel(member_id=member_id, otp_code=code, purpose=purpose, expires_at=expires_at))
    await db.commit()

    email_sent = await _send_email_otp(send_to_email, code) if send_to_email else False
    sms_sent = await _send_sms_otp(send_to_phone, code) if send_to_phone else False
    return code, (email_sent or sms_sent)


async def consume_member_otp(db: AsyncSession, member_id: int, purpose: str, code: str) -> bool:
    now = get_naive_utc_now()
    result = await db.execute(
        select(OTPRecordModel).where(
            OTPRecordModel.member_id == member_id,
            OTPRecordModel.purpose == purpose,
            OTPRecordModel.otp_code == code,
            OTPRecordModel.is_used == False,  # noqa: E712
            OTPRecordModel.expires_at > now,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        return False
    record.is_used = True
    await db.commit()
    return True


# ── For pre-registration contact verification (new members) ───────────────────

async def issue_contact_verification(db: AsyncSession, contact: str, purpose: str) -> tuple[str, bool]:
    """Returns (otp_code, delivered) where delivered=True if OTP was actually sent."""
    code = _generate_code()
    expires_at = get_naive_utc_now() + timedelta(minutes=OTP_TTL_MINUTES)
    db.add(ContactVerificationModel(
        contact=contact.lower().strip(),
        otp_code=code,
        purpose=purpose,
        expires_at=expires_at,
    ))
    await db.commit()

    if purpose == "verify_email":
        delivered = await _send_email_otp(contact, code)
    elif purpose == "verify_phone":
        delivered = await _send_sms_otp(contact, code)
    else:
        delivered = False
    return code, delivered


async def check_contact_verification(db: AsyncSession, contact: str, purpose: str, code: str) -> bool:
    """Validate OTP without consuming it — for UI feedback before registration."""
    now = get_naive_utc_now()
    result = await db.execute(
        select(ContactVerificationModel).where(
            ContactVerificationModel.contact == contact.lower().strip(),
            ContactVerificationModel.purpose == purpose,
            ContactVerificationModel.otp_code == code,
            ContactVerificationModel.is_used == False,  # noqa: E712
            ContactVerificationModel.expires_at > now,
        )
    )
    return result.scalar_one_or_none() is not None


async def consume_contact_verification(db: AsyncSession, contact: str, purpose: str, code: str) -> bool:
    now = get_naive_utc_now()
    result = await db.execute(
        select(ContactVerificationModel).where(
            ContactVerificationModel.contact == contact.lower().strip(),
            ContactVerificationModel.purpose == purpose,
            ContactVerificationModel.otp_code == code,
            ContactVerificationModel.is_used == False,  # noqa: E712
            ContactVerificationModel.expires_at > now,
        )
    )
    record = result.scalar_one_or_none()
    if record is None:
        return False
    record.is_used = True
    await db.commit()
    return True
