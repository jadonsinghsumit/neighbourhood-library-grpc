from typing import List

import grpc
from fastapi import APIRouter, Depends

from app.api import schemas
from app.core.security import require_admin
from app.grpc_client import staff_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import _staff, auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/staff", tags=["staff"])


@router.get("/", response_model=List[schemas.StaffUserOut])
async def list_staff(admin=Depends(require_admin)):
    try:
        resp = await staff_stub().ListStaff(library_pb2.Empty(), metadata=auth_meta(admin))
        return [schemas.StaffUserOut(**_staff(u)) for u in resp.staff]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/", response_model=schemas.StaffUserOut, status_code=201)
async def create_staff(payload: schemas.StaffUserCreate, admin=Depends(require_admin)):
    try:
        resp = await staff_stub().CreateStaff(
            library_pb2.CreateStaffRequest(
                username=payload.username,
                password=payload.password,
                role=payload.role,
            ),
            metadata=auth_meta(admin),
        )
        return schemas.StaffUserOut(**_staff(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.put("/{user_id}", response_model=schemas.StaffUserOut)
async def update_staff(user_id: int, payload: schemas.StaffUserUpdate, admin=Depends(require_admin)):
    set_fields = list(payload.model_dump(exclude_unset=True).keys())
    data = payload.model_dump(exclude_unset=True)
    try:
        resp = await staff_stub().UpdateStaff(
            library_pb2.UpdateStaffRequest(
                user_id=user_id,
                password=data.get("password", ""),
                role=data.get("role", ""),
                is_active=data.get("is_active", True),
                set_fields=set_fields,
            ),
            metadata=auth_meta(admin),
        )
        return schemas.StaffUserOut(**_staff(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.delete("/{user_id}", status_code=204)
async def delete_staff(user_id: int, admin=Depends(require_admin)):
    try:
        await staff_stub().DeleteStaff(
            library_pb2.StaffIdRequest(user_id=user_id), metadata=auth_meta(admin)
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
