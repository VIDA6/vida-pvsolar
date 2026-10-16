"""Vida-native CRM core service.

No external CRM runtime dependency is required. Corteza patterns are used only as
architecture reference. Integration intake can be linked idempotently without
guessing cross-request customer identity.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

from ..platform.crm import (
    CRMIntegrationHandoff,
    Company,
    Customer,
    Lead,
    ProjectReference,
)
from ..platform.integrations import IncomingRequest
from . import crm_storage


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def _display_name(request: IncomingRequest) -> str | None:
    customer = request.customer
    return (
        customer.full_name
        or customer.email
        or customer.phone
    )


def ingest_integration_request(
    db_path: str | Path,
    request: IncomingRequest,
) -> CRMIntegrationHandoff:
    existing_lead_id = crm_storage.get_external_link(
        db_path, request.source, request.source_request_id
    )
    if existing_lead_id:
        lead = crm_storage.get_record(db_path, "LEAD", existing_lead_id)
        if lead is None:
            raise RuntimeError("CRM_EXTERNAL_LINK_BROKEN")
        customer = (
            crm_storage.get_record(db_path, "CUSTOMER", lead.customer_id)
            if lead.customer_id else None
        )
        company = (
            crm_storage.get_record(db_path, "COMPANY", lead.company_id)
            if lead.company_id else None
        )
        project = (
            crm_storage.get_record(db_path, "PROJECT", request.project_id)
            if request.project_id else None
        )
        return CRMIntegrationHandoff(
            lead=lead,
            customer=customer,
            company=company,
            project=project,
            idempotent_replay=True,
        )

    actor = f"integration:{request.source.lower()}"
    customer = None
    display_name = _display_name(request)
    if request.customer.customer_id or display_name:
        customer_id = (
            request.customer.customer_id
            or _stable_id(
                "customer", request.source, request.source_request_id
            )
        )
        customer = Customer(
            customer_id=customer_id,
            name=display_name or customer_id,
            phone=request.customer.phone,
            email=request.customer.email,
        )
        crm_storage.put_record(
            db_path, "CUSTOMER", customer, actor_id=actor
        )

    company = None
    if request.customer.company:
        company_id = _stable_id(
            "company", request.source, request.source_request_id
        )
        company = Company(
            company_id=company_id,
            name=request.customer.company,
        )
        crm_storage.put_record(
            db_path, "COMPANY", company, actor_id=actor
        )

    lead_status = {
        "READY_FOR_ENGINEERING": "QUALIFIED",
        "NEEDS_INFORMATION": "QUALIFYING",
        "INVALID": "DISQUALIFIED",
    }[request.engineering_readiness]
    lead = Lead(
        lead_id=_stable_id(
            "lead", request.source, request.source_request_id
        ),
        source=request.source,
        correlation_id=request.correlation_id,
        source_request_id=request.source_request_id,
        integration_request_id=request.request_id,
        customer_id=customer.customer_id if customer else None,
        company_id=company.company_id if company else None,
        site_id=request.site.site_id,
        status=lead_status,
        created_at=request.received_at,
    )
    crm_storage.put_record(db_path, "LEAD", lead, actor_id=actor)

    project = None
    if request.project_id:
        project = ProjectReference(
            project_id=request.project_id,
            correlation_id=request.correlation_id,
            source_request_ids=[request.source_request_id],
        )
        crm_storage.put_record(
            db_path, "PROJECT", project, actor_id=actor
        )

    crm_storage.save_external_link(
        db_path,
        source=request.source,
        source_request_id=request.source_request_id,
        integration_request_id=request.request_id,
        lead_id=lead.lead_id,
    )
    return CRMIntegrationHandoff(
        lead=lead,
        customer=customer,
        company=company,
        project=project,
        idempotent_replay=False,
    )


def save_record(
    db_path: str | Path,
    record_type: str,
    record,
    *,
    actor_id: str,
):
    return crm_storage.put_record(
        db_path, record_type, record, actor_id=actor_id
    )


def assign_owner(
    db_path: str | Path,
    ownership,
    *,
    actor_id: str,
):
    return crm_storage.put_record(
        db_path, "OWNERSHIP", ownership, actor_id=actor_id
    )


def set_custom_field(
    db_path: str | Path,
    field,
    *,
    actor_id: str,
):
    return crm_storage.put_record(
        db_path, "CUSTOM_FIELD", field, actor_id=actor_id
    )


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
