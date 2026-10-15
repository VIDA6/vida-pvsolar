from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import integration_api, security
from app.main import app
from app.platform.crm import Company, Customer, FollowUp, Lead, Opportunity, ProjectReference, Ticket
from app.platform.integrations import IncomingRequestPayload
from app.services import integration_security, integration_service, integration_storage


@pytest.fixture(scope="module")
def pars_env(tmp_path_factory):
    root = tmp_path_factory.mktemp("pars_energy")
    return {
        "integration_db": root / "integrations.sqlite3",
        "equipment_db": root / "equipment.sqlite3",
        "load_db": root / "loads.sqlite3",
        "secret": "pytest-pars-energy-secret",
    }


def body(payload: dict) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def headers(secret: str, raw: bytes):
    ts = str(int(time.time()))
    return {
        "content-type": "application/json",
        "x-vida-timestamp": ts,
        "x-vida-signature": "sha256=" + integration_security.sign_payload(
            secret, ts, raw
        ),
    }


def lead_payload(request_id: str, correlation_id="corr-pars-001"):
    return {
        "source_request_id": request_id,
        "correlation_id": correlation_id,
        "customer": {
            "full_name": "Pars Energy Lead",
            "company": "Example Industrial Co",
        },
        "site": {
            "address": "Corporate lead intake address",
            "site_type": "UNKNOWN",
        },
        "loads": [],
        "bill": None,
        "requirements": {},
        "equipment_preferences": [],
        "attachments": [],
    }
def test_pars_energy_webhook_uses_shared_hmac_core(monkeypatch, pars_env):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(pars_env["integration_db"]),
        equipment_db_path=str(pars_env["equipment_db"]),
        load_db_path=str(pars_env["load_db"]),
        pars_energy_webhook_secret=pars_env["secret"],
        api_token="global-token",
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    monkeypatch.setattr(security, "settings", cfg)

    client = TestClient(app)
    payload = lead_payload("pars-api-1")
    raw = body(payload)
    response = client.post(
        "/v1/integrations/pars-energy/requests",
        content=raw,
        headers=headers(pars_env["secret"], raw),
    )
    assert response.status_code == 201
    request = response.json()["request"]
    assert request["source"] == "PARS_ENERGY"
    assert request["correlation_id"] == "corr-pars-001"
    assert request["engineering_readiness"] == "NEEDS_INFORMATION"
    assert request["blockers"] == [
        "LOADS_OR_BILL_REQUIRED",
        "REQUIREMENTS_MISSING",
    ]

    replay = client.post(
        "/v1/integrations/pars-energy/requests",
        content=raw,
        headers=headers(pars_env["secret"], raw),
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True

    inbox = client.get(
        "/v1/integrations/requests",
        headers={"authorization": "Bearer global-token"},
        params={"source": "PARS_ENERGY"},
    )
    assert inbox.status_code == 200
    assert all(x["source"] == "PARS_ENERGY" for x in inbox.json()["items"])
def test_same_source_request_id_can_exist_across_sources(pars_env):
    payload_dict = lead_payload("shared-request-id", "corr-shared")
    payload_dict["loads"] = [{
        "name": "Custom load",
        "count": 1,
        "typical_power_w": 1000,
    }]
    payload_dict["requirements"] = {"project_type": "ROOFTOP"}
    payload = IncomingRequestPayload.model_validate(payload_dict)

    pars = integration_service.receive_request(
        pars_env["integration_db"],
        source="PARS_ENERGY",
        payload=payload,
        raw_body=body(payload_dict),
    )
    solar = integration_service.receive_request(
        pars_env["integration_db"],
        source="SOLARSANJ",
        payload=payload,
        raw_body=body(payload_dict),
    )
    assert pars.request.request_id != solar.request.request_id
    assert pars.request.source_request_id == solar.request.source_request_id
    assert pars.request.correlation_id == solar.request.correlation_id == "corr-shared"

    pars_rows = integration_storage.list_requests(
        pars_env["integration_db"], source="PARS_ENERGY", limit=100
    )
    solar_rows = integration_storage.list_requests(
        pars_env["integration_db"], source="SOLARSANJ", limit=100
    )
    assert any(x.source_request_id == "shared-request-id" for x in pars_rows.items)
    assert any(x.source_request_id == "shared-request-id" for x in solar_rows.items)
def test_pars_energy_ready_lead_converts_to_project_draft(pars_env):
    payload_dict = lead_payload("pars-ready-1", "corr-ready")
    payload_dict["loads"] = [{
        "name": "Site Load",
        "count": 2,
        "typical_power_w": 2500,
        "criticality": "IMPORTANT",
    }]
    payload_dict["requirements"] = {
        "project_type": "GROUND",
        "intent": "TARGET_CAPACITY",
        "target_dc_kwp": 20,
    }
    receipt = integration_service.receive_request(
        pars_env["integration_db"],
        source="PARS_ENERGY",
        payload=IncomingRequestPayload.model_validate(payload_dict),
        raw_body=body(payload_dict),
    )
    assert receipt.request.engineering_readiness == "READY_FOR_ENGINEERING"

    draft = integration_service.convert_to_project_draft(
        pars_env["integration_db"],
        pars_env["equipment_db"],
        pars_env["load_db"],
        receipt.request.request_id,
    )
    assert draft.source == "PARS_ENERGY"
    assert draft.correlation_id == "corr-ready"
    assert draft.engineering_readiness == "READY_FOR_ENGINEERING"
    assert len(draft.loads) == 1
    assert draft.loads[0].count == 2
    assert draft.loads[0].typical_power_w == 2500
    assert draft.project_id.startswith("project.")
def test_pars_energy_bad_signature_is_rejected(monkeypatch, pars_env):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(pars_env["integration_db"]),
        pars_energy_webhook_secret=pars_env["secret"],
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    client = TestClient(app)
    payload = lead_payload("pars-bad-signature")
    raw = body(payload)
    response = client.post(
        "/v1/integrations/pars-energy/requests",
        content=raw,
        headers={
            "content-type": "application/json",
            "x-vida-timestamp": str(int(time.time())),
            "x-vida-signature": "sha256=" + "0" * 64,
        },
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "WEBHOOK_SIGNATURE_INVALID"


def test_crm_contracts_are_typed_foundation_only():
    now = datetime.now(timezone.utc)
    customer = Customer(
        customer_id="customer.1",
        name="Customer",
    )
    company = Company(
        company_id="company.1",
        name="Company",
    )
    lead = Lead(
        lead_id="lead.1",
        source="PARS_ENERGY",
        correlation_id="corr-crm",
        customer_id=customer.customer_id,
        company_id=company.company_id,
        status="NEW",
        created_at=now,
    )
    opportunity = Opportunity(
        opportunity_id="opp.1",
        lead_id=lead.lead_id,
        customer_id=customer.customer_id,
        company_id=company.company_id,
        status="OPEN",
        created_at=now,
    )
    project = ProjectReference(
        project_id="project.1",
        correlation_id="corr-crm",
        source_request_ids=["pars-1", "solar-1"],
    )
    follow_up = FollowUp(
        follow_up_id="follow.1",
        subject_type="OPPORTUNITY",
        subject_id=opportunity.opportunity_id,
        status="OPEN",
    )
    ticket = Ticket(
        ticket_id="ticket.1",
        subject_type="PROJECT",
        subject_id=project.project_id,
        status="OPEN",
        title="Engineering information needed",
        created_at=now,
    )
    assert lead.source == "PARS_ENERGY"
    assert project.source_request_ids == ["pars-1", "solar-1"]
    assert follow_up.status == "OPEN"
    assert ticket.status == "OPEN"


def test_public_pars_energy_ingress_rejects_legacy_private_contract(
    monkeypatch, pars_env
):
    cfg = replace(
        integration_api.settings,
        integration_db_path=str(pars_env["integration_db"]),
        pars_energy_webhook_secret=pars_env["secret"],
        api_token="global-token",
    )
    monkeypatch.setattr(integration_api, "settings", cfg)
    monkeypatch.setattr(security, "settings", cfg)

    client = TestClient(app)
    legacy_payload = {
        "source_request_id": "legacy-private-contract",
        "customer": {"company": "Example Co"},
        "site": {"available_area_m2": 600, "shading": "NONE"},
        "project_type": "ROOFTOP",
        "grid_mode": "ON_GRID",
        "monthly_consumption_kwh": 18000,
    }
    raw = body(legacy_payload)

    unversioned = client.post(
        "/v1/integrations/pars-energy/requests",
        content=raw,
        headers=headers(pars_env["secret"], raw),
    )
    assert unversioned.status_code == 422
    assert unversioned.json()["detail"] == "WEBHOOK_PAYLOAD_INVALID"

    explicit_legacy = client.post(
        "/v1/integrations/pars-energy/requests",
        content=raw,
        headers={
            **headers(pars_env["secret"], raw),
            integration_api.CONTRACT_HEADER: "pars_tida_screening_v1",
        },
    )
    assert explicit_legacy.status_code == 400
    assert explicit_legacy.json()["detail"] == "UNSUPPORTED_INTEGRATION_CONTRACT"
