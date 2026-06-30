"""Utilities shared by all HTTP-to-gRPC gateway routers."""

from datetime import datetime

import grpc
from fastapi import HTTPException

_GRPC_TO_HTTP = {
    grpc.StatusCode.INVALID_ARGUMENT: 400,
    grpc.StatusCode.UNAUTHENTICATED: 401,
    grpc.StatusCode.PERMISSION_DENIED: 403,
    grpc.StatusCode.NOT_FOUND: 404,
    grpc.StatusCode.FAILED_PRECONDITION: 409,
    grpc.StatusCode.ALREADY_EXISTS: 409,
}


def grpc_error_to_http(exc: grpc.RpcError) -> HTTPException:
    status_code = _GRPC_TO_HTTP.get(exc.code(), 500)
    return HTTPException(status_code=status_code, detail=exc.details() or "Internal error")


def auth_meta(user) -> tuple:
    """Build gRPC metadata from the authenticated FastAPI user."""
    return (
        ("x-caller-username", user.username),
        ("x-caller-role", user.role),
    )


# ── proto-message → dict helpers (used by response_model serialization) ────────

def _book(msg) -> dict:
    return {
        "id": msg.id,
        "title": msg.title,
        "author": msg.author,
        "isbn": msg.isbn,
        "is_available": msg.is_available,
    }


def _member(msg) -> dict:
    return {
        "id": msg.id,
        "name": msg.name,
        "email": msg.email,
        "phone": msg.phone or None,
        "member_code": msg.member_code,
        "is_blacklisted": msg.is_blacklisted,
        "total_unpaid_fines": msg.total_unpaid_fines,
    }


def _loan(msg) -> dict:
    return {
        "id": msg.id,
        "member_id": msg.member_id,
        "book_id": msg.book_id,
        "borrowed_at": datetime.fromisoformat(msg.borrowed_at),
        "due_at": datetime.fromisoformat(msg.due_at),
        "returned_at": datetime.fromisoformat(msg.returned_at) if msg.returned_at else None,
        "book": _book(msg.book),
        "member": _member(msg.member),
    }


def _staff(msg) -> dict:
    return {
        "id": msg.id,
        "username": msg.username,
        "role": msg.role,
        "is_active": msg.is_active,
        "created_at": datetime.fromisoformat(msg.created_at) if msg.created_at else datetime.utcnow(),
    }


def _tier(msg) -> dict:
    return {
        "id": msg.id,
        "label": msg.label,
        "threshold_days": msg.threshold_days,
        "flat_fine": msg.flat_fine,
        "daily_increment": msg.daily_increment,
        "triggers_blacklist": msg.triggers_blacklist,
    }


def _setting(msg) -> dict:
    return {
        "setting_key": msg.setting_key,
        "setting_value": msg.setting_value,
        "description": msg.description or None,
    }
