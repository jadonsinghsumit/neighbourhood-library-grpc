import pytest


@pytest.mark.asyncio
async def test_default_tiers_are_seeded(client):
    res = await client.get("/api/v1/policies/tiers")
    assert res.status_code == 200
    tiers = res.json()
    assert len(tiers) == 5
    thresholds = sorted(t["threshold_days"] for t in tiers)
    assert thresholds == [2, 5, 10, 15, 30]


@pytest.mark.asyncio
async def test_admin_can_create_custom_tier(client):
    res = await client.post(
        "/api/v1/policies/tiers",
        json={"label": "Grace period", "threshold_days": 1, "flat_fine": 5, "daily_increment": 0, "triggers_blacklist": False},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["threshold_days"] == 1
    assert body["flat_fine"] == 5.0


@pytest.mark.asyncio
async def test_duplicate_threshold_rejected(client):
    res = await client.post(
        "/api/v1/policies/tiers",
        json={"label": "dup", "threshold_days": 2, "flat_fine": 1, "daily_increment": 0, "triggers_blacklist": False},
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_admin_can_update_tier(client):
    tiers = (await client.get("/api/v1/policies/tiers")).json()
    tier_id = tiers[0]["id"]
    res = await client.put(f"/api/v1/policies/tiers/{tier_id}", json={"flat_fine": 999})
    assert res.status_code == 200
    assert res.json()["flat_fine"] == 999.0


@pytest.mark.asyncio
async def test_admin_can_delete_tier(client):
    tiers = (await client.get("/api/v1/policies/tiers")).json()
    tier_id = tiers[0]["id"]
    res = await client.delete(f"/api/v1/policies/tiers/{tier_id}")
    assert res.status_code == 204

    remaining = (await client.get("/api/v1/policies/tiers")).json()
    assert tier_id not in [t["id"] for t in remaining]


@pytest.mark.asyncio
async def test_settings_crud(client):
    res = await client.get("/api/v1/policies/settings")
    assert res.status_code == 200
    keys = [s["setting_key"] for s in res.json()]
    assert "max_copies_per_title" in keys

    update_res = await client.put("/api/v1/policies/settings/max_copies_per_title", json={"setting_value": 2})
    assert update_res.status_code == 200
    assert update_res.json()["setting_value"] == 2.0
