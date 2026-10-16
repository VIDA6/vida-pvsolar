from __future__ import annotations

import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import integration_api, security
from app.main import app
from app.platform.integrations import IncomingRequestPayload
from app.services import (
    equipment_catalog,
    integration_security,
    integration_service,
    integration_storage,
    load_catalog,
)
from app.services.catalog_population import (
    generic_load_records,
    official_seed_records,
)


@pytest.fixture(scope="module")
def integration_env(tmp_path_factory):
    root = tmp_path_factory.mktemp("integration_core")
    integration_db = root / "integrations.sqlite3"
    equipment_db = root / "equipment.sqlite3"
    load_db = root / "loads.sqlite3"

    official = official_seed_records()
    sungrow = next(
        x for x in official
        if x.equipment_type == "INVERTER" and x.manufacturer == "Sungrow"
    )
    equipment_catalog.insert_revisions_bulk(equipment_db, [sungrow])

    pump = next(
        x for x in generic_load_records()
        if x.device_name == "Centrifugal Pump 15 kW 3-Phase"
    )
    load_catalog.insert_revision(load_db, pump)

    return {
        "root": root,
        "integration_db": integration_db,
        "equipment_db": equipment_db,
        "load_db": load_db,
        "sungrow": sungrow,
        "pump": pump,
        "secret": "pytest-solarsanj-secret",
    }


def canonical_body(payload: dict) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def signed_headers(secret: str, body: bytes, timestamp: int | None = None):
    ts = str(int(time.time()) if timestamp is None else timestamp)
    return {
        "content-type": "application/json",
        "x-vida-timestamp": ts,
        "x-vida-signature": "sha256=" + integration_security.sign_payload(
            secret, ts, body
        ),
    }


def base_payload(request_id="solar-req-1"):
    return {
        "source_request_id": request_id,
        "correlation_id": "corr-001",
        "customer": {
            "full_name": "Test Customer",
            "phone": "+000000000",
        },
        "site": {
            "latitude_deg": 35.7,
            "longitude_deg": 51.4,
            "site_type": "ROOFTOP",
        },
        "loads": [],
        "bill": None,
        "requirements": {},
        "equipment_preferences": [],
        "attachments": [],
    }
def test_hmac_valid_invalid_and_stale():
    body = b'{"x":1}'
    secret = "secret"
    now = int(time.time())
    ts = str(now)
    signature = integration_security.sign_payload(secret, ts, body)

    integration_security.verify_hmac(
        secret=secret,
        timestamp=ts,
        signature=signature,
        body=body,
        max_skew_seconds=300,
        now_epoch=now,
    )

    with pytest.raises(
        integration_security.WebhookSecurityError,
        match="WEBHOOK_SIGNATURE_INVALID",
    ):
        integration_security.verify_hmac(
            secret=secret,
            timestamp=ts,
            signature="0" * 64,
            body=body,
            max_skew_seconds=300,
            now_epoch=now,
        )

    with pytest.raises(
        integration_security.WebhookSecurityError,
        match="WEBHOOK_TIMESTAMP_STALE",
    ):
        integration_security.verify_hmac(
            secret=secret,
            timestamp=str(now - 301),
            signature=integration_security.sign_payload(
                secret, str(now - 301), body
            ),
            body=body,
            max_skew_seconds=300,
            now_epoch=now,
        )


def test_readiness_blockers_are_explicit():
    payload = IncomingRequestPayload.model_validate(base_payload("needs-info"))
    readiness, blockers = integration_service.assess_readiness(payload)
    assert readiness == "NEEDS_INFORMATION"
    assert blockers == ["LOADS_OR_BILL_REQUIRED", "REQUIREMENTS_MISSING"]
def test_receive_request_is_semantically_idempotent(integration_env):
    payload_dict = base_payload("semantic-retry")
    payload_dict["loads"] = [{
        "name": "Custom load",
        "count": 1,
        "typical_power_w": 1000,
    }]
    payload_dict["requirements"] = {"project_type": "ROOFTOP"}
    payload = IncomingRequestPayload.model_validate(payload_dict)

    first = integration_service.receive_request(
        integration_env["integration_db"],
        source="SOLARSANJ",
        payload=payload,
        raw_body=canonical_body(payload_dict),
    )
    second = integration_service.receive_request(
        integration_env["integration_db"],
        source="SOLARSANJ",
        payload=payload,
        raw_body=json.dumps(payload_dict, indent=2).encode("utf-8"),
    )
    assert first.idempotent_replay is False
    assert second.idempotent_replay is True
    assert first.request.request_id == second.request.request_id
    assert first.request.raw_payload_hash != integration_service._hash_bytes(
        json.dumps(payload_dict, indent=2).encode("utf-8")
    )


def test_same_source_request_different_payload_conflicts(integration_env):
    payload_dict = base_payload("conflict-request")
    payload_dict["loads"] = [{
        "name": "Load",
        "count": 1,
        "typical_power_w": 1000,
    }]
    payload_dict["requirements"] = {"project_type": "ROOFTOP"}
    first = IncomingRequestPayload.model_validate(payload_dict)
    integration_service.receive_request(
        integration_env["integration_db"],
        source="SOLARSANJ",
        payload=first,
        raw_body=canonical_body(payload_dict),
    )

    changed = dict(payload_dict)
    changed["requirements"] = {"project_type": "GROUND"}
    with pytest.raises(
        integration_service.IntegrationConflict,
        match="IDEMPOTENCY_CONFLICT",
    ):
        integration_service.receive_request(
            integration_env["integration_db"],
            source="SOLARSANJ",
            payload=IncomingRequestPayload.model_validate(changed),
            raw_body=canonical_body(changed),
        )
def test_project_conversion_pins_catalog_revisions(integration_env):
    pump = integration_env["pump"]
    sungrow = integration_env["sungrow"]
    payload_dict = base_payload("convert-request")
    payload_dict["loads"] = [{
        "load_catalog_id": pump.load_id,
        "load_catalog_revision": pump.revision,
        "count": 3,
    }]
    payload_dict["requirements"] = {
        "project_type": "ROOFTOP",
        "intent": "TARGET_CAPACITY",
    }
    payload_dict["equipment_preferences"] = [{
        "kind": "INVERTER",
        "catalog_id": sungrow.catalog_id,
        "revision": sungrow.revision,
    }]
    receipt = integration_service.receive_request(
        integration_env["integration_db"],
        source="SOLARSANJ",
        payload=IncomingRequestPayload.model_validate(payload_dict),
        raw_body=canonical_body(payload_dict),
    )
    draft = integration_service.convert_to_project_draft(
        integration_env["integration_db"],
        integration_env["equipment_db"],
        integration_env["load_db"],
        receipt.request.request_id,
    )
    assert draft.engineering_readiness == "READY_FOR_ENGINEERING"
    assert len(draft.loads) == 1
    assert draft.loads[0].count == 3
    assert draft.loads[0].load_catalog_id == pump.load_id
    assert draft.loads[0].load_catalog_revision == pump.revision
    assert len(draft.equipment_preferences) == 1
    assert draft.equipment_preferences[0].catalog_id == sungrow.catalog_id
    assert draft.equipment_preferences[0].revision == sungrow.revision

    repeated = integration_service.convert_to_project_draft(
        integration_env["integration_db"],
        integration_env["equipment_db"],
        integration_env["load_db"],
        receipt.request.request_id,
    )
    assert repeated.project_id == draft.project_id

    stored = integration_storage.get_request(
        integration_env["integration_db"], receipt.request.request_id
    )
    assert stored.status == "CONVERTED"
    assert stored.project_id == draft.project_id
def test_solarsanj_api_hmac_bypasses_bearer_only_for_webhook(
    monkeypatch, integration_env
):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(integration_env["integration_db"]),
        equipment_db_path=str(integration_env["equipment_db"]),
        load_db_path=str(integration_env["load_db"]),
        solarsanj_webhook_secret=integration_env["secret"],
        api_token="global-api-token",
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    monkeypatch.setattr(security, "settings", cfg)

    client = TestClient(app)
    payload = base_payload("api-hmac-1")
    payload["loads"] = [{
        "name": "Custom load",
        "count": 1,
        "typical_power_w": 1500,
    }]
    payload["requirements"] = {"project_type": "ROOFTOP"}
    body = canonical_body(payload)

    response = client.post(
        "/v1/integrations/solarsanj/requests",
        content=body,
        headers=signed_headers(integration_env["secret"], body),
    )
    assert response.status_code == 201
    assert response.json()["request"]["source"] == "SOLARSANJ"
    assert response.json()["idempotent_replay"] is False

    replay = client.post(
        "/v1/integrations/solarsanj/requests",
        content=body,
        headers=signed_headers(integration_env["secret"], body),
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True

    inbox_unauthorized = client.get("/v1/integrations/requests")
    assert inbox_unauthorized.status_code == 401

    inbox = client.get(
        "/v1/integrations/requests",
        headers={"authorization": "Bearer global-api-token"},
        params={"source": "SOLARSANJ"},
    )
    assert inbox.status_code == 200
    assert inbox.json()["total"] >= 1
    assert all(x["source"] == "SOLARSANJ" for x in inbox.json()["items"])
def test_solarsanj_api_rejects_bad_signature_and_conflict(
    monkeypatch, integration_env
):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(integration_env["integration_db"]),
        solarsanj_webhook_secret=integration_env["secret"],
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    client = TestClient(app)

    payload = base_payload("api-conflict-1")
    payload["loads"] = [{
        "name": "Load",
        "count": 1,
        "typical_power_w": 1000,
    }]
    payload["requirements"] = {"project_type": "ROOFTOP"}
    body = canonical_body(payload)

    bad = client.post(
        "/v1/integrations/solarsanj/requests",
        content=body,
        headers={
            "content-type": "application/json",
            "x-vida-timestamp": str(int(time.time())),
            "x-vida-signature": "sha256=" + "0" * 64,
        },
    )
    assert bad.status_code == 401

    good = client.post(
        "/v1/integrations/solarsanj/requests",
        content=body,
        headers=signed_headers(integration_env["secret"], body),
    )
    assert good.status_code == 201

    payload["requirements"] = {"project_type": "GROUND"}
    changed = canonical_body(payload)
    conflict = client.post(
        "/v1/integrations/solarsanj/requests",
        content=changed,
        headers=signed_headers(integration_env["secret"], changed),
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "IDEMPOTENCY_CONFLICT"


def test_missing_webhook_secret_is_explicit_503(monkeypatch, integration_env):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(integration_env["integration_db"]),
        solarsanj_webhook_secret="",
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    client = TestClient(app)
    body = canonical_body(base_payload("missing-secret"))
    response = client.post(
        "/v1/integrations/solarsanj/requests",
        content=body,
        headers={
            "content-type": "application/json",
            "x-vida-timestamp": str(int(time.time())),
            "x-vida-signature": "sha256=" + "0" * 64,
        },
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "WEBHOOK_SECRET_NOT_CONFIGURED"
