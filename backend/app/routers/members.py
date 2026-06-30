from typing import List

import grpc
from fastapi import APIRouter, Depends, status

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.grpc_client import member_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import _member, auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/members", tags=["members"])


@router.get("/", response_model=List[schemas.Member])
async def read_members(user=Depends(get_current_user)):
    try:
        resp = await member_stub().ListMembers(library_pb2.Empty(), metadata=auth_meta(user))
        return [schemas.Member(**_member(m)) for m in resp.members]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/", response_model=schemas.Member, status_code=status.HTTP_201_CREATED)
async def create_member(member: schemas.MemberCreate, user=Depends(get_current_user)):
    try:
        resp = await member_stub().CreateMember(
            library_pb2.CreateMemberRequest(
                name=member.name,
                email=member.email,
                phone=member.phone or "",
                email_otp=member.email_otp or "",
                phone_otp=member.phone_otp or "",
            ),
            metadata=auth_meta(user),
        )
        return schemas.Member(**_member(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/pre-verify")
async def pre_verify_contact(payload: schemas.PreVerifyRequest, user=Depends(get_current_user)):
    try:
        resp = await member_stub().PreVerify(
            library_pb2.PreVerifyRequest(contact=payload.contact, purpose=payload.purpose),
            metadata=auth_meta(user),
        )
        result: dict = {"delivered": resp.delivered}
        if not resp.delivered:
            result["dev_otp"] = resp.dev_otp
        return result
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/pre-verify/check")
async def check_pre_verify(payload: schemas.PreVerifyConfirm, user=Depends(get_current_user)):
    try:
        resp = await member_stub().PreVerifyCheck(
            library_pb2.PreVerifyConfirmRequest(
                contact=payload.contact, purpose=payload.purpose, otp_code=payload.otp_code
            ),
            metadata=auth_meta(user),
        )
        return {"verified": resp.verified}
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/pre-verify/confirm")
async def confirm_pre_verify(payload: schemas.PreVerifyConfirm, user=Depends(get_current_user)):
    try:
        resp = await member_stub().PreVerifyConfirm(
            library_pb2.PreVerifyConfirmRequest(
                contact=payload.contact, purpose=payload.purpose, otp_code=payload.otp_code
            ),
            metadata=auth_meta(user),
        )
        return {"message": resp.message}
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/{member_id}/request-contact-otp")
async def request_contact_otp(
    member_id: int, payload: schemas.ContactOTPRequest, user=Depends(get_current_user)
):
    try:
        resp = await member_stub().RequestContactOtp(
            library_pb2.RequestContactOtpRequest(member_id=member_id, purpose=payload.purpose),
            metadata=auth_meta(user),
        )
        result: dict = {"delivered": resp.delivered}
        if not resp.delivered:
            result["dev_otp"] = resp.dev_otp
        return result
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.put("/{member_id}/update-contact", response_model=schemas.Member)
async def update_contact(
    member_id: int, payload: schemas.ContactUpdateRequest, user=Depends(get_current_user)
):
    try:
        resp = await member_stub().UpdateContact(
            library_pb2.UpdateContactRequest(
                member_id=member_id,
                new_email=payload.new_email or "",
                new_phone=payload.new_phone or "",
                otp_code=payload.otp_code,
                purpose=payload.purpose,
            ),
            metadata=auth_meta(user),
        )
        return schemas.Member(**_member(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.delete("/{member_id}", status_code=status.HTTP_200_OK)
async def delete_member(member_id: int, admin=Depends(require_admin)):
    try:
        resp = await member_stub().DeleteMember(
            library_pb2.MemberIdRequest(member_id=member_id), metadata=auth_meta(admin)
        )
        return {"detail": resp.detail}
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
