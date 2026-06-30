import grpc
from fastapi import APIRouter

from app.api import schemas
from app.grpc_client import log_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import grpc_error_to_http

router = APIRouter(tags=["logs"])


@router.post("/api/v1/logs/frontend")
async def record_frontend_log(payload: schemas.FrontendLogPayload):
    try:
        resp = await log_stub().RecordFrontendLog(
            library_pb2.FrontendLogRequest(level=payload.level, message=payload.message)
        )
        return {"status": resp.status}
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
