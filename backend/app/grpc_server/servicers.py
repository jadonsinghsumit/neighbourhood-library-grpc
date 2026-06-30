"""
gRPC servicer implementations for every service defined in proto/library.proto.

Architecture
────────────
The FastAPI HTTP gateway (port 8000) validates JWT tokens via the existing
get_current_user / require_admin dependencies and then calls into this gRPC
server (port 50051) as a trusted internal sidecar.  Auth metadata forwarded
by the gateway:
  x-caller-username  — authenticated user's username
  x-caller-role      — authenticated user's role ("admin" | "staff")

These servicers trust that metadata.  The gRPC port is internal-only and
must never be exposed to the internet.
"""

import logging
import re

import grpc
import grpc.aio
from email_validator import EmailNotValidError, validate_email
from fastapi import HTTPException
from sqlalchemy import select

from app.core.security import create_access_token, hash_password, verify_password
from app.grpc_generated import library_pb2, library_pb2_grpc
from app.models.database import AsyncSessionLocal, StaffUserModel
from app.repositories.library_repo import LibraryRepository
from app.services.library_service import LibraryService
from app.services.otp.service import (
    check_contact_verification,
    consume_contact_verification,
    consume_member_otp,
    issue_contact_verification,
    issue_member_otp,
)

logger = logging.getLogger("library_audit")

# ── gRPC status-code mapping ───────────────────────────────────────────────────

_HTTP_TO_GRPC = {
    400: grpc.StatusCode.INVALID_ARGUMENT,
    401: grpc.StatusCode.UNAUTHENTICATED,
    403: grpc.StatusCode.PERMISSION_DENIED,
    404: grpc.StatusCode.NOT_FOUND,
    409: grpc.StatusCode.FAILED_PRECONDITION,
    422: grpc.StatusCode.INVALID_ARGUMENT,
}


async def _abort(context: grpc.aio.ServicerContext, exc: HTTPException) -> None:
    code = _HTTP_TO_GRPC.get(exc.status_code, grpc.StatusCode.INTERNAL)
    await context.abort(code, str(exc.detail))


def _meta(context: grpc.aio.ServicerContext) -> dict:
    return dict(context.invocation_metadata())


def _caller(context: grpc.aio.ServicerContext) -> tuple[str, str]:
    """Return (username, role) from gRPC metadata."""
    m = _meta(context)
    return m.get("x-caller-username", ""), m.get("x-caller-role", "")


# ── Proto-message builder helpers ─────────────────────────────────────────────

def _book_msg(b) -> library_pb2.BookMessage:
    return library_pb2.BookMessage(
        id=b.id,
        title=b.title,
        author=b.author,
        isbn=b.isbn,
        is_available=b.is_available,
    )


def _member_msg(m) -> library_pb2.MemberMessage:
    return library_pb2.MemberMessage(
        id=m.id,
        name=m.name,
        email=m.email or "",
        phone=m.phone or "",
        member_code=m.member_code,
        is_blacklisted=m.is_blacklisted,
        total_unpaid_fines=float(m.total_unpaid_fines or 0),
    )


def _loan_msg(loan) -> library_pb2.LoanMessage:
    return library_pb2.LoanMessage(
        id=loan.id,
        member_id=loan.member_id,
        book_id=loan.book_id,
        borrowed_at=loan.borrowed_at.isoformat() if loan.borrowed_at else "",
        due_at=loan.due_at.isoformat() if loan.due_at else "",
        returned_at=loan.returned_at.isoformat() if loan.returned_at else "",
        book=_book_msg(loan.book) if loan.book else library_pb2.BookMessage(),
        member=_member_msg(loan.member) if loan.member else library_pb2.MemberMessage(),
    )


def _staff_msg(u) -> library_pb2.StaffUserMessage:
    return library_pb2.StaffUserMessage(
        id=u.id,
        username=u.username,
        role=u.role,
        is_active=u.is_active,
        created_at=u.created_at.isoformat() if u.created_at else "",
    )


def _tier_msg(t) -> library_pb2.PolicyTierMessage:
    return library_pb2.PolicyTierMessage(
        id=t.id,
        label=t.label,
        threshold_days=t.threshold_days,
        flat_fine=float(t.flat_fine),
        daily_increment=float(t.daily_increment),
        triggers_blacklist=t.triggers_blacklist,
    )


def _setting_msg(s) -> library_pb2.AppSettingMessage:
    return library_pb2.AppSettingMessage(
        setting_key=s.setting_key,
        setting_value=float(s.setting_value),
        description=s.description or "",
    )


# ── Validation helpers ─────────────────────────────────────────────────────────

def _validate_email(email: str) -> None:
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as exc:
        raise HTTPException(400, f"Invalid email address: {exc}")


def _validate_phone(phone: str) -> None:
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 9 or len(digits) > 15:
        raise HTTPException(400, "Phone number must contain 9–15 digits (including country code)")


# ═══════════════════════════════════════════════════════════════════════════════
#  AuthServicer
# ═══════════════════════════════════════════════════════════════════════════════

class AuthServicer(library_pb2_grpc.AuthServiceServicer):
    async def Login(self, request: library_pb2.LoginRequest, context: grpc.aio.ServicerContext):
        logger.debug(f"[gRPC/Auth] Login attempt: username='{request.username}' role='{request.role}'")
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(StaffUserModel).where(StaffUserModel.username == request.username)
                )
                user = result.scalar_one_or_none()
                if not user:
                    logger.warning(f"[gRPC/Auth] LOGIN FAILED — username not found: '{request.username}'")
                    raise HTTPException(401, "Invalid username or password")
                if not verify_password(request.password, user.password_hash):
                    logger.warning(f"[gRPC/Auth] LOGIN FAILED — wrong password for user '{request.username}'")
                    raise HTTPException(401, "Invalid username or password")
                if not user.is_active:
                    logger.warning(f"[gRPC/Auth] LOGIN BLOCKED — account inactive: '{request.username}'")
                    raise HTTPException(403, "Account is inactive")
                if request.role != user.role:
                    logger.warning(
                        f"[gRPC/Auth] LOGIN BLOCKED — role mismatch: user='{request.username}' "
                        f"actual_role='{user.role}' requested_role='{request.role}'"
                    )
                    raise HTTPException(403, f"This account is not registered as '{request.role}'")

                token = create_access_token({"sub": user.username, "role": user.role})
                logger.info(f"[gRPC/Auth] LOGIN SUCCESS: username='{user.username}' role='{user.role}'")
                return library_pb2.TokenResponse(
                    access_token=token,
                    role=user.role,
                    username=user.username,
                )
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.TokenResponse()

    async def GetMe(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.debug(f"[gRPC/Auth] GetMe — caller='{username}'")
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(StaffUserModel).where(StaffUserModel.username == username)
                )
                user = result.scalar_one_or_none()
                if not user:
                    raise HTTPException(404, "User not found")
                return _staff_msg(user)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.StaffUserMessage()


# ═══════════════════════════════════════════════════════════════════════════════
#  MemberServicer
# ═══════════════════════════════════════════════════════════════════════════════

class MemberServicer(library_pb2_grpc.MemberServiceServicer):
    async def ListMembers(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.debug(f"[gRPC/Members] ListMembers — caller='{username}'")
        async with AsyncSessionLocal() as db:
            members = await LibraryRepository.list_members(db)
        logger.debug(f"[gRPC/Members] Returned {len(members)} member(s)")
        return library_pb2.ListMembersResponse(members=[_member_msg(m) for m in members])

    async def CreateMember(self, request: library_pb2.CreateMemberRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Members] REGISTER ATTEMPT — name='{request.name}' email='{request.email}' "
            f"phone='{request.phone}' | by '{username}'"
        )
        try:
            _validate_email(request.email)
            if request.phone:
                _validate_phone(request.phone)

            async with AsyncSessionLocal() as db:
                existing = await LibraryRepository.get_member_by_email(db, request.email)
                if existing:
                    raise HTTPException(400, "Email ID is already linked to another member.")

                if request.phone:
                    existing_phone = await LibraryRepository.get_member_by_phone(db, request.phone)
                    if existing_phone:
                        raise HTTPException(400, "Phone number is already linked to another member.")

                email_otp_setting = await LibraryRepository.get_setting(db, "otp_new_member_email")
                sms_otp_setting = await LibraryRepository.get_setting(db, "otp_new_member_sms")

                if email_otp_setting and float(email_otp_setting.setting_value) == 1:
                    if not request.email_otp:
                        raise HTTPException(400, "Email OTP is required. Call /members/pre-verify first.")
                    verified = await consume_contact_verification(db, request.email, "verify_email", request.email_otp)
                    if not verified:
                        raise HTTPException(400, "Invalid or expired email OTP")

                if sms_otp_setting and float(sms_otp_setting.setting_value) == 1 and request.phone:
                    if not request.phone_otp:
                        raise HTTPException(400, "Phone OTP is required. Call /members/pre-verify first.")
                    verified = await consume_contact_verification(db, request.phone, "verify_phone", request.phone_otp)
                    if not verified:
                        raise HTTPException(400, "Invalid or expired phone OTP")

                new_member = await LibraryRepository.create_member(db, request.name, request.email, request.phone)
                logger.info(
                    f"[gRPC/Members] MEMBER REGISTERED — id={new_member.id} code={new_member.member_code} "
                    f"name='{new_member.name}'"
                )
                return _member_msg(new_member)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.MemberMessage()

    async def DeleteMember(self, request: library_pb2.MemberIdRequest, context: grpc.aio.ServicerContext):
        _, caller_role = _caller(context)
        username, _ = _caller(context)
        logger.warning(f"[gRPC/Members] DELETE ATTEMPT — member_id={request.member_id} | by '{username}'")
        try:
            async with AsyncSessionLocal() as db:
                member = await LibraryRepository.get_member(db, request.member_id)
                if not member:
                    raise HTTPException(404, "Member not found")

                active_loans = await LibraryRepository.count_active_loans_for_member(db, request.member_id)
                if active_loans > 0:
                    raise HTTPException(
                        409,
                        f"Cannot delete — member has {active_loans} book(s) currently on loan. "
                        "Return all borrowed books before deleting this member.",
                    )

                unpaid = float(member.total_unpaid_fines)
                if unpaid > 0:
                    raise HTTPException(
                        409,
                        f"Cannot delete — member has ₹{unpaid:.2f} in unpaid fines. "
                        "Clear all outstanding fines before deleting this member.",
                    )

                result = await LibraryRepository.delete_member(db, request.member_id)
                if result is None:
                    raise HTTPException(404, "Member not found")

                logger.warning(
                    f"[gRPC/Members] MEMBER DELETED — member_id={request.member_id} name='{member.name}' | by '{username}'"
                )
                return library_pb2.DeleteResponse(detail="Member deleted successfully.")
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.DeleteResponse()

    async def PreVerify(self, request: library_pb2.PreVerifyRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Members] PRE-VERIFY OTP — contact='{request.contact}' "
            f"purpose='{request.purpose}' | by '{username}'"
        )
        try:
            if request.purpose == "verify_email":
                _validate_email(request.contact)
            elif request.purpose == "verify_phone":
                _validate_phone(request.contact)

            async with AsyncSessionLocal() as db:
                code, delivered = await issue_contact_verification(db, request.contact, request.purpose)

            if delivered:
                logger.info(f"[gRPC/Members] OTP DELIVERED — contact='{request.contact}'")
            else:
                logger.warning(f"[gRPC/Members] OTP DEV-MODE — contact='{request.contact}' no delivery channel")

            return library_pb2.OtpDeliveryResponse(
                delivered=delivered,
                dev_otp=code if not delivered else "",
            )
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.OtpDeliveryResponse()

    async def PreVerifyCheck(
        self, request: library_pb2.PreVerifyConfirmRequest, context: grpc.aio.ServicerContext
    ):
        logger.debug(
            f"[gRPC/Members] PRE-VERIFY CHECK — contact='{request.contact}' purpose='{request.purpose}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                valid = await check_contact_verification(db, request.contact, request.purpose, request.otp_code)
            if not valid:
                raise HTTPException(400, "Invalid or expired OTP")
            return library_pb2.CheckResponse(verified=True)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.CheckResponse()

    async def PreVerifyConfirm(
        self, request: library_pb2.PreVerifyConfirmRequest, context: grpc.aio.ServicerContext
    ):
        logger.debug(
            f"[gRPC/Members] PRE-VERIFY CONFIRM — contact='{request.contact}' purpose='{request.purpose}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                verified = await consume_contact_verification(
                    db, request.contact, request.purpose, request.otp_code
                )
            if not verified:
                raise HTTPException(400, "Invalid or expired OTP")
            logger.info(
                f"[gRPC/Members] PRE-VERIFY CONFIRMED — contact='{request.contact}' purpose='{request.purpose}'"
            )
            return library_pb2.ConfirmResponse(message="Contact verified successfully")
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.ConfirmResponse()

    async def RequestContactOtp(
        self, request: library_pb2.RequestContactOtpRequest, context: grpc.aio.ServicerContext
    ):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Members] REQUEST CONTACT OTP — member_id={request.member_id} "
            f"purpose='{request.purpose}' | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                member = await LibraryRepository.get_member(db, request.member_id)
                if not member:
                    raise HTTPException(404, "Member not found")
                code, delivered = await issue_member_otp(
                    db,
                    request.member_id,
                    request.purpose,
                    send_to_email=member.email,
                    send_to_phone=member.phone,
                )
            if delivered:
                logger.info(f"[gRPC/Members] CONTACT OTP DELIVERED — member_id={request.member_id}")
            else:
                logger.warning(f"[gRPC/Members] CONTACT OTP DEV-MODE — member_id={request.member_id}")
            return library_pb2.OtpDeliveryResponse(
                delivered=delivered,
                dev_otp=code if not delivered else "",
            )
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.OtpDeliveryResponse()

    async def UpdateContact(self, request: library_pb2.UpdateContactRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Members] UPDATE CONTACT — member_id={request.member_id} "
            f"new_email='{request.new_email}' new_phone='{request.new_phone}' | by '{username}'"
        )
        try:
            if request.new_email:
                _validate_email(request.new_email)
            if request.new_phone:
                _validate_phone(request.new_phone)

            async with AsyncSessionLocal() as db:
                member = await LibraryRepository.get_member(db, request.member_id)
                if not member:
                    raise HTTPException(404, "Member not found")

                if request.new_email:
                    clash = await LibraryRepository.get_member_by_email(db, request.new_email)
                    if clash and clash.id != request.member_id:
                        raise HTTPException(400, "Email ID is already linked to another member.")

                if request.new_phone:
                    clash = await LibraryRepository.get_member_by_phone(db, request.new_phone)
                    if clash and clash.id != request.member_id:
                        raise HTTPException(400, "Phone number is already linked to another member.")

                verified = await consume_member_otp(db, request.member_id, request.purpose, request.otp_code)
                if not verified:
                    raise HTTPException(400, "Invalid or expired OTP")

                updated = await LibraryRepository.update_member_contact(
                    db, request.member_id, request.new_email, request.new_phone
                )
                logger.info(
                    f"[gRPC/Members] CONTACT UPDATED — member_id={request.member_id} "
                    f"email='{updated.email}' phone='{updated.phone}'"
                )
                return _member_msg(updated)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.MemberMessage()


# ═══════════════════════════════════════════════════════════════════════════════
#  BookServicer
# ═══════════════════════════════════════════════════════════════════════════════

class BookServicer(library_pb2_grpc.BookServiceServicer):
    async def ListBooks(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.debug(f"[gRPC/Books] ListBooks — caller='{username}'")
        async with AsyncSessionLocal() as db:
            books = await LibraryRepository.list_books(db)
        return library_pb2.ListBooksResponse(books=[_book_msg(b) for b in books])

    async def GetBookByIsbn(self, request: library_pb2.IsbnRequest, context: grpc.aio.ServicerContext):
        logger.debug(f"[gRPC/Books] GetBookByIsbn — isbn='{request.isbn}'")
        async with AsyncSessionLocal() as db:
            book = await LibraryRepository.get_book_by_isbn(db, request.isbn)
        if book:
            return library_pb2.BookOrNullResponse(found=True, book=_book_msg(book))
        return library_pb2.BookOrNullResponse(found=False)

    async def GetGroupedInventory(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        logger.debug(f"[gRPC/Books] GetGroupedInventory")
        async with AsyncSessionLocal() as db:
            inv = await LibraryRepository.get_grouped_inventory(db)
        items = [
            library_pb2.GroupedItem(
                title=row["title"],
                author=row["author"],
                isbn=row["isbn"],
                total_copies=row["total_copies"],
                available_copies=row["available_copies"],
            )
            for row in inv
        ]
        return library_pb2.GroupedInventoryResponse(items=items)

    async def AddBooks(self, request: library_pb2.AddBooksRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Books] ADD BOOK — title='{request.title}' isbn='{request.isbn}' "
            f"qty={request.quantity} | by '{username}'"
        )
        async with AsyncSessionLocal() as db:
            result = await LibraryRepository.create_or_increment_book(
                db, request.title, request.author, request.isbn, request.quantity or 1
            )
        logger.info(f"[gRPC/Books] Book id={result.id} created/updated — isbn='{request.isbn}'")
        return _book_msg(result)

    async def UpdateBookByIsbn(
        self, request: library_pb2.UpdateBookByIsbnRequest, context: grpc.aio.ServicerContext
    ):
        username, _ = _caller(context)
        normalized = request.isbn.strip().upper()
        logger.info(
            f"[gRPC/Books] ADMIN UPDATE BOOK — isbn='{normalized}' | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                loaned = await LibraryRepository.count_loaned_copies_by_isbn(db, normalized)

                if request.has_quantity and request.new_total_quantity < loaned:
                    raise HTTPException(
                        422,
                        f"Cannot reduce to {request.new_total_quantity} — {loaned} cop(ies) currently on loan.",
                    )

                new_isbn = request.new_isbn.strip().upper() if request.new_isbn else None
                updated_count = await LibraryRepository.update_books_by_isbn(
                    db, normalized, request.title or None, request.author or None, new_isbn
                )
                if updated_count == 0:
                    raise HTTPException(404, f"No books found with ISBN '{request.isbn}'")

                effective_isbn = new_isbn if new_isbn else normalized

                if request.has_quantity:
                    counts = await LibraryRepository.adjust_quantity_by_isbn(
                        db, effective_isbn, request.new_total_quantity, loaned
                    )
                else:
                    inv = await LibraryRepository.get_grouped_inventory(db)
                    row = next((r for r in inv if r["isbn"] == effective_isbn), None)
                    counts = (
                        {"total_copies": row["total_copies"], "available_copies": row["available_copies"]}
                        if row
                        else {"total_copies": updated_count, "available_copies": updated_count - loaned}
                    )

                sample = await LibraryRepository.get_book_by_isbn(db, effective_isbn)
                logger.info(
                    f"[gRPC/Books] ADMIN UPDATE DONE — isbn='{normalized}'→'{effective_isbn}' "
                    f"total={counts['total_copies']} loaned={loaned}"
                )
                return library_pb2.BookUpdateResult(
                    isbn=effective_isbn,
                    title=sample.title if sample else (request.title or ""),
                    author=sample.author if sample else (request.author or ""),
                    total_copies=counts["total_copies"],
                    available_copies=counts["available_copies"],
                    loaned_copies=loaned,
                )
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.BookUpdateResult()

    async def DeleteBookByIsbn(self, request: library_pb2.IsbnRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.warning(f"[gRPC/Books] ADMIN DELETE — isbn='{request.isbn}' | by '{username}'")
        try:
            async with AsyncSessionLocal() as db:
                deleted = await LibraryRepository.delete_books_by_isbn(db, request.isbn)
                if not deleted:
                    loaned = await LibraryRepository.count_loaned_copies_by_isbn(db, request.isbn)
                    raise HTTPException(
                        409,
                        f"Cannot delete — {loaned} cop(ies) of this book are currently on loan.",
                    )
            logger.warning(f"[gRPC/Books] ADMIN DELETED — isbn='{request.isbn.strip().upper()}'")
            return library_pb2.Empty()
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.Empty()


# ═══════════════════════════════════════════════════════════════════════════════
#  LoanServicer
# ═══════════════════════════════════════════════════════════════════════════════

class LoanServicer(library_pb2_grpc.LoanServiceServicer):
    async def BorrowBook(self, request: library_pb2.BorrowBookRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Loans] BORROW REQUEST — member_id={request.member_id} "
            f"book_id={request.book_id} | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                loan = await LibraryService.borrow_book(db, request.member_id, request.book_id)
            logger.info(
                f"[gRPC/Loans] BORROW SUCCESS — loan_id={loan.id} "
                f"member='{loan.member.name}' book='{loan.book.title}'"
            )
            return _loan_msg(loan)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.LoanMessage()

    async def ReturnBook(self, request: library_pb2.ReturnBookRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(f"[gRPC/Loans] RETURN REQUEST — book_id={request.book_id} | by '{username}'")
        try:
            async with AsyncSessionLocal() as db:
                message, fine_incurred, member_blacklisted = await LibraryService.return_book(db, request.book_id)
            if fine_incurred > 0:
                logger.warning(f"[gRPC/Loans] FINE INCURRED — book_id={request.book_id} fine=₹{fine_incurred:.2f}")
            if member_blacklisted:
                logger.warning(f"[gRPC/Loans] MEMBER BLACKLISTED — book_id={request.book_id}")
            logger.info(
                f"[gRPC/Loans] RETURN DONE — book_id={request.book_id} "
                f"fine=₹{fine_incurred:.2f} blacklisted={member_blacklisted}"
            )
            return library_pb2.ReturnResponse(
                message=message,
                fine_incurred=fine_incurred,
                member_blacklisted=member_blacklisted,
            )
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.ReturnResponse()

    async def ListActiveLoans(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.debug(f"[gRPC/Loans] ListActiveLoans — caller='{username}'")
        async with AsyncSessionLocal() as db:
            loans = await LibraryRepository.get_active_loans(db)
        return library_pb2.ListLoansResponse(loans=[_loan_msg(l) for l in loans])

    async def ListActiveLoansByMember(
        self, request: library_pb2.MemberIdRequest, context: grpc.aio.ServicerContext
    ):
        logger.debug(f"[gRPC/Loans] ListActiveLoansByMember — member_id={request.member_id}")
        async with AsyncSessionLocal() as db:
            loans = await LibraryRepository.get_active_loans_by_member(db, request.member_id)
        return library_pb2.ListLoansResponse(loans=[_loan_msg(l) for l in loans])


# ═══════════════════════════════════════════════════════════════════════════════
#  PolicyServicer
# ═══════════════════════════════════════════════════════════════════════════════

class PolicyServicer(library_pb2_grpc.PolicyServiceServicer):
    async def ListTiers(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        async with AsyncSessionLocal() as db:
            tiers = await LibraryRepository.list_policy_tiers(db)
        return library_pb2.ListTiersResponse(tiers=[_tier_msg(t) for t in tiers])

    async def CreateTier(self, request: library_pb2.CreateTierRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Policy] CREATE TIER — label='{request.label}' threshold={request.threshold_days}d "
            f"| by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                existing = await LibraryRepository.get_policy_tier_by_threshold(db, request.threshold_days)
                if existing:
                    raise HTTPException(400, f"A tier for threshold_days={request.threshold_days} already exists.")
                tier = await LibraryRepository.create_policy_tier(
                    db,
                    {
                        "label": request.label,
                        "threshold_days": request.threshold_days,
                        "flat_fine": request.flat_fine,
                        "daily_increment": request.daily_increment,
                        "triggers_blacklist": request.triggers_blacklist,
                    },
                )
                logger.info(f"[gRPC/Policy] TIER CREATED — id={tier.id} '{tier.label}'")
                return _tier_msg(tier)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.PolicyTierMessage()

    async def UpdateTier(self, request: library_pb2.UpdateTierRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(f"[gRPC/Policy] UPDATE TIER — tier_id={request.tier_id} | by '{username}'")
        try:
            _all = {
                "label": request.label,
                "threshold_days": request.threshold_days,
                "flat_fine": request.flat_fine,
                "daily_increment": request.daily_increment,
                "triggers_blacklist": request.triggers_blacklist,
            }
            changes = {k: v for k, v in _all.items() if k in list(request.set_fields)}
            async with AsyncSessionLocal() as db:
                tier = await LibraryRepository.update_policy_tier(db, request.tier_id, changes)
            if not tier:
                raise HTTPException(404, "Policy tier not found")
            logger.info(f"[gRPC/Policy] TIER UPDATED — id={tier.id}")
            return _tier_msg(tier)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.PolicyTierMessage()

    async def DeleteTier(self, request: library_pb2.TierIdRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.warning(f"[gRPC/Policy] DELETE TIER — tier_id={request.tier_id} | by '{username}'")
        try:
            async with AsyncSessionLocal() as db:
                deleted = await LibraryRepository.delete_policy_tier(db, request.tier_id)
            if not deleted:
                raise HTTPException(404, "Policy tier not found")
            return library_pb2.Empty()
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.Empty()

    async def ListSettings(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        async with AsyncSessionLocal() as db:
            settings_list = await LibraryRepository.list_settings(db)
        return library_pb2.ListSettingsResponse(settings=[_setting_msg(s) for s in settings_list])

    async def UpdateSetting(self, request: library_pb2.UpdateSettingRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Policy] UPDATE SETTING — key='{request.key}' value={request.setting_value} | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                setting = await LibraryRepository.update_setting(db, request.key, request.setting_value)
            if not setting:
                raise HTTPException(404, "Setting key not found")
            logger.info(f"[gRPC/Policy] SETTING SAVED — '{request.key}'={setting.setting_value}")
            return _setting_msg(setting)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.AppSettingMessage()


# ═══════════════════════════════════════════════════════════════════════════════
#  AdminServicer
# ═══════════════════════════════════════════════════════════════════════════════

class AdminServicer(library_pb2_grpc.AdminServiceServicer):
    async def SyncBlacklist(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.warning(f"[gRPC/Admin] MANUAL BLACKLIST SYNC — by '{username}'")
        async with AsyncSessionLocal() as db:
            count = await LibraryService.sync_blacklists(db)
        if count > 0:
            logger.warning(f"[gRPC/Admin] BLACKLIST SYNC COMPLETE — {count} new member(s) suspended")
        else:
            logger.info("[gRPC/Admin] BLACKLIST SYNC COMPLETE — no new suspensions")
        return library_pb2.SyncBlacklistResponse(
            message=f"Successfully updated blacklists. {count} new members suspended."
        )


# ═══════════════════════════════════════════════════════════════════════════════
#  StaffServicer
# ═══════════════════════════════════════════════════════════════════════════════

class StaffServicer(library_pb2_grpc.StaffServiceServicer):
    async def ListStaff(self, request: library_pb2.Empty, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.debug(f"[gRPC/Staff] ListStaff — caller='{username}'")
        async with AsyncSessionLocal() as db:
            result = await db.execute(select(StaffUserModel).order_by(StaffUserModel.username))
            users = list(result.scalars().all())
        return library_pb2.ListStaffResponse(staff=[_staff_msg(u) for u in users])

    async def CreateStaff(self, request: library_pb2.CreateStaffRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Staff] CREATE STAFF — username='{request.username}' role='{request.role}' | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(StaffUserModel).where(StaffUserModel.username == request.username)
                )
                if result.scalar_one_or_none():
                    raise HTTPException(400, "Username already exists")
                user = StaffUserModel(
                    username=request.username,
                    password_hash=hash_password(request.password),
                    role=request.role,
                )
                db.add(user)
                await db.commit()
                await db.refresh(user)
                logger.info(f"[gRPC/Staff] STAFF CREATED — id={user.id} username='{user.username}'")
                return _staff_msg(user)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.StaffUserMessage()

    async def UpdateStaff(self, request: library_pb2.UpdateStaffRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.info(
            f"[gRPC/Staff] UPDATE STAFF — user_id={request.user_id} "
            f"set_fields={list(request.set_fields)} | by '{username}'"
        )
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(StaffUserModel).where(StaffUserModel.id == request.user_id)
                )
                user = result.scalar_one_or_none()
                if not user:
                    raise HTTPException(404, "Staff user not found")

                fields = set(request.set_fields)
                if "password" in fields and request.password:
                    user.password_hash = hash_password(request.password)
                if "role" in fields and request.role:
                    user.role = request.role
                if "is_active" in fields:
                    user.is_active = request.is_active

                await db.commit()
                await db.refresh(user)
                return _staff_msg(user)
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.StaffUserMessage()

    async def DeleteStaff(self, request: library_pb2.StaffIdRequest, context: grpc.aio.ServicerContext):
        username, _ = _caller(context)
        logger.warning(f"[gRPC/Staff] DELETE STAFF — user_id={request.user_id} | by '{username}'")
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(StaffUserModel).where(StaffUserModel.id == request.user_id)
                )
                user = result.scalar_one_or_none()
                if not user:
                    raise HTTPException(404, "Staff user not found")
                logger.warning(
                    f"[gRPC/Staff] STAFF DELETED — id={user.id} username='{user.username}' role='{user.role}'"
                )
                await db.delete(user)
                await db.commit()
            return library_pb2.Empty()
        except HTTPException as exc:
            await _abort(context, exc)
            return library_pb2.Empty()


# ═══════════════════════════════════════════════════════════════════════════════
#  LogServicer
# ═══════════════════════════════════════════════════════════════════════════════

_FRONTEND_LEVEL_MAP = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warn": logging.WARNING,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


class LogServicer(library_pb2_grpc.LogServiceServicer):
    async def RecordFrontendLog(
        self, request: library_pb2.FrontendLogRequest, context: grpc.aio.ServicerContext
    ):
        level = _FRONTEND_LEVEL_MAP.get(request.level.lower(), logging.INFO)
        logger.log(level, f"[FRONTEND] {request.message}")
        return library_pb2.LogResponse(status="ok")


# ═══════════════════════════════════════════════════════════════════════════════
#  Server factory
# ═══════════════════════════════════════════════════════════════════════════════

def build_grpc_server() -> grpc.aio.Server:
    """Create and configure the async gRPC server with all servicers."""
    server = grpc.aio.server()

    library_pb2_grpc.add_AuthServiceServicer_to_server(AuthServicer(), server)
    library_pb2_grpc.add_MemberServiceServicer_to_server(MemberServicer(), server)
    library_pb2_grpc.add_BookServiceServicer_to_server(BookServicer(), server)
    library_pb2_grpc.add_LoanServiceServicer_to_server(LoanServicer(), server)
    library_pb2_grpc.add_PolicyServiceServicer_to_server(PolicyServicer(), server)
    library_pb2_grpc.add_AdminServiceServicer_to_server(AdminServicer(), server)
    library_pb2_grpc.add_StaffServiceServicer_to_server(StaffServicer(), server)
    library_pb2_grpc.add_LogServiceServicer_to_server(LogServicer(), server)

    return server
