import grpc
from fastapi import APIRouter, Depends

from app.core.security import require_admin
from app.grpc_client import admin_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.post("/sync-blacklist")
async def trigger_blacklist_sync(admin=Depends(require_admin)):
    try:
        resp = await admin_stub().SyncBlacklist(library_pb2.Empty(), metadata=auth_meta(admin))
        return {"message": resp.message}
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
