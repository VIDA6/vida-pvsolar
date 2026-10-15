from __future__ import annotations

from datetime import datetime, timezone

from app.platform.crm import (
    CRMCustomField,
    CRMOwnership,
    Customer,
)
from app.platform.integrations import (
    IncomingRequest,
    IntegrationCustomer,
    IntegrationSite,
)
from app.services import crm_service, crm_storage


def _request(
    source_request_id: str,
    *,
    external_customer_id: str | None = None,
    project_id: str | None = None,
):
    return IncomingRequest(
        request_id=f"intake.{source_request_id}",
        source="PARS_ENERGY",
        source_request_id=source_request_id,
        correlation_id=f"corr-{source_request_id}",
        customer=IntegrationCustomer(
            customer_id=external_customer_id,
            full_name="CRM Test Customer",
            company="CRM Test Company",
            phone="+000000000",
            email="crm@example.test",
        ),
        site=IntegrationSite(
            site_id=f"site.{source_request_id}",
            latitude_deg=35.7,
            longitude_deg=51.4,
        ),
        loads=[],
        bill=None,
        requirements={"project_type": "ROOFTOP"},
        equipment_preferences=[],
        attachments=[],
        status="VALIDATED",
        engineering_readiness="READY_FOR_ENGINEERING",
        blockers=[],
        received_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
        raw_payload_hash="a" * 64,
        payload_hash="b" * 64,
        project_id=project_id,
    )


def test_crm_store_customer_update_has_audit_history(tmp_path):
    db = tmp_path / "crm.sqlite3"
    first = Customer(
        customer_id="customer.audit",
        name="Initial Name",
        email="old@example.test",
    )
    crm_service.save_record(db, "CUSTOMER", first, actor_id="user.manager")
    updated = Customer(
        customer_id="customer.audit",
        name="Updated Name",
        email="new@example.test",
    )
    crm_service.save_record(db, "CUSTOMER", updated, actor_id="user.manager")

    stored = crm_storage.get_record(db, "CUSTOMER", "customer.audit")
    assert stored == updated
    events = crm_storage.list_audit_events(
        db, "CUSTOMER", "customer.audit"
    )
    assert [event.action for event in events] == ["CREATE", "UPDATE"]
    assert events[0].before_hash is None
    assert events[1].before_hash is not None
    assert events[1].before_hash != events[1].after_hash
    assert events[1].changed_fields == ["email", "name"]


def test_integration_to_crm_is_idempotent_and_preserves_stable_links(tmp_path):
    db = tmp_path / "crm.sqlite3"
    request = _request("req-1", project_id="project.crm-1")

    first = crm_service.ingest_integration_request(db, request)
    second = crm_service.ingest_integration_request(db, request)

    assert first.idempotent_replay is False
    assert second.idempotent_replay is True
    assert first.lead == second.lead
    assert first.lead.integration_request_id == request.request_id
    assert first.lead.source_request_id == request.source_request_id
    assert first.lead.site_id == request.site.site_id
    assert first.lead.status == "QUALIFIED"
    assert first.project.project_id == "project.crm-1"
    assert first.project.source_request_ids == ["req-1"]


def test_crm_does_not_guess_cross_request_customer_identity(tmp_path):
    db = tmp_path / "crm.sqlite3"
    first = crm_service.ingest_integration_request(db, _request("req-a"))
    second = crm_service.ingest_integration_request(db, _request("req-b"))

    assert first.customer.name == second.customer.name
    assert first.customer.email == second.customer.email
    assert first.customer.customer_id != second.customer.customer_id


def test_explicit_external_customer_id_is_preserved(tmp_path):
    db = tmp_path / "crm.sqlite3"
    handoff = crm_service.ingest_integration_request(
        db,
        _request(
            "req-explicit",
            external_customer_id="customer.external-1",
        ),
    )
    assert handoff.customer.customer_id == "customer.external-1"
    assert handoff.lead.customer_id == "customer.external-1"


def test_custom_fields_and_ownership_are_typed_and_audited(tmp_path):
    db = tmp_path / "crm.sqlite3"
    field = CRMCustomField(
        subject_type="PROJECT",
        subject_id="project.crm",
        field_key="solar.segment",
        value="industrial",
        updated_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
    )
    owner = CRMOwnership(
        subject_type="PROJECT",
        subject_id="project.crm",
        owner_type="USER",
        owner_id="user.42",
        assigned_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
    )
    crm_service.set_custom_field(db, field, actor_id="user.manager")
    crm_service.assign_owner(db, owner, actor_id="user.manager")

    assert (
        crm_storage.get_record(
            db,
            "CUSTOM_FIELD",
            "PROJECT:project.crm:solar.segment",
        )
        == field
    )
    assert (
        crm_storage.get_record(
            db,
            "OWNERSHIP",
            "PROJECT:project.crm",
        )
        == owner
    )
    events = crm_storage.list_audit_events(
        db, "PROJECT", "project.crm"
    )
    assert len(events) == 2
    assert all(event.action == "CREATE" for event in events)


def test_list_records_is_bounded_and_filterable(tmp_path):
    db = tmp_path / "crm.sqlite3"
    for suffix in ("1", "2"):
        crm_service.ingest_integration_request(
            db, _request(f"req-{suffix}")
        )
    leads = crm_storage.list_records(
        db, "LEAD", status="QUALIFIED", limit=100
    )
    assert len(leads) == 2
    assert all(lead.status == "QUALIFIED" for lead in leads)


def test_schema_version_is_explicit(tmp_path):
    db = tmp_path / "crm.sqlite3"
    status = crm_storage.initialize_store(db)
    assert status == {
        "state": "READY",
        "schema_version": "1.0",
        "migration_version": 1,
    }
