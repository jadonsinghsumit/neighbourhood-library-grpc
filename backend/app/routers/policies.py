from typing import List

import grpc
from fastapi import APIRouter, Depends

from app.api import schemas
from app.core.security import get_current_user, require_admin
from app.grpc_client import policy_stub
from app.grpc_generated import library_pb2
from app.routers._grpc_helpers import _setting, _tier, auth_meta, grpc_error_to_http

router = APIRouter(prefix="/api/v1/policies", tags=["policies"])


@router.get("/tiers", response_model=List[schemas.PolicyTier])
async def list_tiers(user=Depends(get_current_user)):
    try:
        resp = await policy_stub().ListTiers(library_pb2.Empty(), metadata=auth_meta(user))
        return [schemas.PolicyTier(**_tier(t)) for t in resp.tiers]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.post("/tiers", response_model=schemas.PolicyTier, status_code=201)
async def create_tier(payload: schemas.PolicyTierCreate, admin=Depends(require_admin)):
    try:
        resp = await policy_stub().CreateTier(
            library_pb2.CreateTierRequest(
                label=payload.label,
                threshold_days=payload.threshold_days,
                flat_fine=payload.flat_fine,
                daily_increment=payload.daily_increment,
                triggers_blacklist=payload.triggers_blacklist,
            ),
            metadata=auth_meta(admin),
        )
        return schemas.PolicyTier(**_tier(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.put("/tiers/{tier_id}", response_model=schemas.PolicyTier)
async def update_tier(tier_id: int, payload: schemas.PolicyTierUpdate, admin=Depends(require_admin)):
    set_fields = list(payload.model_dump(exclude_unset=True).keys())
    data = payload.model_dump(exclude_unset=True)
    try:
        resp = await policy_stub().UpdateTier(
            library_pb2.UpdateTierRequest(
                tier_id=tier_id,
                label=data.get("label", ""),
                threshold_days=data.get("threshold_days", 0),
                flat_fine=data.get("flat_fine", 0.0),
                daily_increment=data.get("daily_increment", 0.0),
                triggers_blacklist=data.get("triggers_blacklist", False),
                set_fields=set_fields,
            ),
            metadata=auth_meta(admin),
        )
        return schemas.PolicyTier(**_tier(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.delete("/tiers/{tier_id}", status_code=204)
async def delete_tier(tier_id: int, admin=Depends(require_admin)):
    try:
        await policy_stub().DeleteTier(
            library_pb2.TierIdRequest(tier_id=tier_id), metadata=auth_meta(admin)
        )
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.get("/settings", response_model=List[schemas.AppSetting])
async def list_settings(user=Depends(get_current_user)):
    try:
        resp = await policy_stub().ListSettings(library_pb2.Empty(), metadata=auth_meta(user))
        return [schemas.AppSetting(**_setting(s)) for s in resp.settings]
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)


@router.put("/settings/{key}", response_model=schemas.AppSetting)
async def update_setting(key: str, payload: schemas.AppSettingUpdate, admin=Depends(require_admin)):
    try:
        resp = await policy_stub().UpdateSetting(
            library_pb2.UpdateSettingRequest(key=key, setting_value=payload.setting_value),
            metadata=auth_meta(admin),
        )
        return schemas.AppSetting(**_setting(resp))
    except grpc.RpcError as exc:
        raise grpc_error_to_http(exc)
