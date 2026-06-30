from typing import List

import grpc
from fastapi import APIRouter, Depends

from app.api import schemas
from app.core.security import get_current_user
from app.grpc_client import loan_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import _loan, auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/loans", tags=["loans"])


@router.post("/borrow", response_model=schemas.LoanRecord)
async def borrow_book(req: schemas.LoanRequest, user=Depends(get_current_user)):
    try:
        resp = await loan_stub().BorrowBook(
            library_pb2.BorrowBookRequest(member_id=req.member_id, book_id=req.book_id),
            metadata=auth_meta(user),
        )
        return schemas.LoanRecord(**_loan(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/return", response_model=schemas.ReturnResult)
async def return_book(req: schemas.ReturnRequest, user=Depends(get_current_user)):
    try:
        resp = await loan_stub().ReturnBook(
            library_pb2.ReturnBookRequest(book_id=req.book_id),
            metadata=auth_meta(user),
        )
        return schemas.ReturnResult(
            message=resp.message,
            fine_incurred=resp.fine_incurred,
            member_blacklisted=resp.member_blacklisted,
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/active", response_model=List[schemas.LoanRecord])
async def read_active_loans(user=Depends(get_current_user)):
    try:
        resp = await loan_stub().ListActiveLoans(library_pb2.Empty(), metadata=auth_meta(user))
        return [schemas.LoanRecord(**_loan(l)) for l in resp.loans]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/active/member/{member_id}", response_model=List[schemas.LoanRecord])
async def read_active_loans_by_member(member_id: int, user=Depends(get_current_user)):
    try:
        resp = await loan_stub().ListActiveLoansByMember(
            library_pb2.MemberIdRequest(member_id=member_id), metadata=auth_meta(user)
        )
        return [schemas.LoanRecord(**_loan(l)) for l in resp.loans]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
