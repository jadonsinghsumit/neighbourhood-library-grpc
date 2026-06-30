import grpc
from fastapi import APIRouter, Depends

from app.api import schemas
from app.core.security import get_current_user
from app.grpc_client import auth_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import auth_meta, grpc_error_to_http, _staff

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=schemas.TokenResponse)
async def login(payload: schemas.LoginRequest):
    try:
        resp = await auth_stub().Login(
            library_pb2.LoginRequest(
                username=payload.username,
                password=payload.password,
                role=payload.role,
            )
        )
        return schemas.TokenResponse(
            access_token=resp.access_token,
            role=resp.role,
            username=resp.username,
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/me", response_model=schemas.StaffUserOut)
async def get_me(user=Depends(get_current_user)):
    try:
        resp = await auth_stub().GetMe(library_pb2.Empty(), metadata=auth_meta(user))
        return schemas.StaffUserOut(**_staff(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
