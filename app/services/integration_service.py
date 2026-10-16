"""Shared Integration Core used by SolarSanj and future Pars Energy intake."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.bills import BillRecord
from ..platform.integrations import (
    IncomingRequest,
    IncomingRequestPayload,
    IncomingRequestReceipt,
    ProjectIntakeDraft,
)
from ..platform.loads import ProjectLoadInstance
from . import catalog_search, equipment_catalog, integration_storage, load_catalog


class IntegrationConflict(ValueError):
    """Raised when an idempotency key is reused with conflicting payload data."""


def _canonical_json(payload: IncomingRequestPayload) -> str:
    return json.dumps(
        payload.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _hash_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _request_id(source: str, source_request_id: str) -> str:
    digest = _hash_text(f"{source}|{source_request_id}")[:24]
    return f"intake.{digest}"


def _project_id(request_id: str) -> str:
    return "project." + _hash_text(request_id)[:24]


def assess_readiness(payload: IncomingRequestPayload) -> tuple[str, list[str]]:
    blockers: list[str] = []

    site = payload.site
    has_location = (
        site.latitude_deg is not None
        or site.geometry is not None
        or bool(site.address)
        or bool(site.province and site.city)
    )
    if not has_location:
        blockers.append("SITE_LOCATION_REQUIRED")

    requirements = payload.requirements or {}
    has_alternative_energy_basis = any(
        requirements.get(key) is not None
        for key in (
            "requested_capacity_kwp",
            "monthly_consumption_kwh",
            "peak_load_kw",
        )
    )
    if not payload.loads and payload.bill is None and not has_alternative_energy_basis:
        blockers.append("LOADS_OR_BILL_REQUIRED")

    if not requirements:
        blockers.append("REQUIREMENTS_MISSING")

    return (
        ("READY_FOR_ENGINEERING" if not blockers else "NEEDS_INFORMATION"),
        blockers,
    )


def receive_request(
    db_path: str | Path,
    *,
    source: str,
    payload: IncomingRequestPayload,
    raw_body: bytes,
    readiness_override: tuple[str, list[str]] | None = None,
) -> IncomingRequestReceipt:
    canonical = _canonical_json(payload)
    payload_hash = _hash_text(canonical)
    existing = integration_storage.get_by_source_request(
        db_path, source, payload.source_request_id
    )
    if existing is not None:
        if existing.payload_hash != payload_hash:
            raise IntegrationConflict("IDEMPOTENCY_CONFLICT")
        return IncomingRequestReceipt(
            request=existing, idempotent_replay=True
        )

    readiness, blockers = (
        readiness_override
        if readiness_override is not None
        else assess_readiness(payload)
    )
    now = datetime.now(timezone.utc)
    request = IncomingRequest(
        request_id=_request_id(source, payload.source_request_id),
        source=source,
        **payload.model_dump(mode="python"),
        status="VALIDATED" if readiness != "INVALID" else "INVALID",
        engineering_readiness=readiness,
        blockers=blockers,
        received_at=now,
        raw_payload_hash=_hash_bytes(raw_body),
        payload_hash=payload_hash,
    )
    integration_storage.insert_request(db_path, request, canonical)
    return IncomingRequestReceipt(
        request=request, idempotent_replay=False
    )
def _project_load_from_payload(
    raw: dict,
    *,
    index: int,
    load_db_path: str | Path,
) -> tuple[ProjectLoadInstance | None, list[str]]:
    blockers: list[str] = []
    catalog_id = raw.get("load_catalog_id")
    revision = raw.get("load_catalog_revision")
    catalog = None
    if catalog_id:
        if revision is None:
            return None, [f"LOAD_{index}_CATALOG_REVISION_REQUIRED"]
        catalog = load_catalog.get_load(load_db_path, str(catalog_id), int(revision))
        if catalog is None:
            return None, [f"LOAD_{index}_CATALOG_RECORD_NOT_FOUND"]

    count = raw.get("count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        blockers.append(f"LOAD_{index}_COUNT_REQUIRED")

    name = raw.get("name") or raw.get("device_name")
    if not name and catalog:
        name = catalog.get("device_name")
    if not name:
        blockers.append(f"LOAD_{index}_NAME_REQUIRED")

    power = raw.get("typical_power_w")
    if power is None and catalog:
        power = catalog.get("typical_power_w") or catalog.get("rated_power_w")
    if not isinstance(power, (int, float)) or isinstance(power, bool) or power <= 0:
        blockers.append(f"LOAD_{index}_POWER_REQUIRED")

    if blockers:
        return None, blockers

    values = {
        "instance_id": f"request-load-{index + 1}",
        "load_catalog_id": str(catalog_id) if catalog_id else None,
        "load_catalog_revision": int(revision) if revision is not None else None,
        "name": str(name),
        "count": count,
        "typical_power_w": float(power),
        "source_type": "DATABASE" if catalog else "USER_INPUT",
        "source_reference": (
            f"load catalog {catalog_id} revision {revision}"
            if catalog else "external integration request"
        ),
        "confidence": catalog.get("confidence", "UNKNOWN") if catalog else "UNKNOWN",
    }
    for target, source_key in (
        ("rated_power_w", "rated_power_w"),
        ("standby_power_w", "standby_power_w"),
        ("voltage_v", "voltage_v"),
        ("phase", "phase"),
        ("frequency_hz", "frequency_hz"),
        ("power_factor", "power_factor"),
        ("operating_hours_per_day", "operating_hours_per_day"),
        ("criticality", "criticality"),
        ("simultaneous_operation_group", "simultaneous_group"),
    ):
        value = raw.get(source_key)
        if value is None and catalog:
            value = catalog.get(source_key)
        if value is not None:
            values[target] = value
    try:
        return ProjectLoadInstance.model_validate(values), []
    except Exception:
        return None, [f"LOAD_{index}_INVALID"]
def convert_to_project_draft(
    integration_db_path: str | Path,
    equipment_db_path: str | Path,
    load_db_path: str | Path,
    request_id: str,
) -> ProjectIntakeDraft:
    existing = integration_storage.get_project_draft(
        integration_db_path, request_id
    )
    if existing is not None:
        return existing

    request = integration_storage.get_request(
        integration_db_path, request_id
    )
    if request is None:
        raise ValueError("INCOMING_REQUEST_NOT_FOUND")
    if request.engineering_readiness == "INVALID":
        raise ValueError("INCOMING_REQUEST_INVALID")

    blockers = list(request.blockers)
    project_loads: list[ProjectLoadInstance] = []
    for i, raw in enumerate(request.loads):
        instance, load_blockers = _project_load_from_payload(
            raw, index=i, load_db_path=load_db_path
        )
        blockers.extend(load_blockers)
        if instance is not None:
            project_loads.append(instance)

    pinned = []
    unresolved = []
    for i, pref in enumerate(request.equipment_preferences):
        try:
            kind = pref.get("kind")
            catalog_id = pref.get("catalog_id")
            revision = pref.get("revision")
            if not kind or not catalog_id or revision is None:
                raise ValueError("incomplete preference")
            pinned.append(catalog_search.pin_selection(
                equipment_db_path,
                load_db_path,
                kind=str(kind),
                catalog_id=str(catalog_id),
                revision=int(revision),
            ))
        except Exception:
            unresolved.append(pref)
            blockers.append(f"EQUIPMENT_PREFERENCE_{i}_UNRESOLVED")

    bill_record = None
    if request.bill is not None:
        try:
            bill_record = BillRecord.model_validate(
                request.bill
            ).model_dump(mode="json")
        except Exception:
            blockers.append("BILL_NOT_CANONICAL")

    readiness = (
        "READY_FOR_ENGINEERING"
        if not blockers else "NEEDS_INFORMATION"
    )
    draft = ProjectIntakeDraft(
        project_id=request.project_id or _project_id(request.request_id),
        request_id=request.request_id,
        source=request.source,
        source_request_id=request.source_request_id,
        correlation_id=request.correlation_id,
        customer=request.customer,
        site=request.site,
        loads=project_loads,
        bill_record=bill_record,
        requirements=request.requirements,
        equipment_preferences=pinned,
        unresolved_equipment_preferences=unresolved,
        blockers=list(dict.fromkeys(blockers)),
        engineering_readiness=readiness,
        created_at=datetime.now(timezone.utc),
    )
    return integration_storage.save_project_draft(
        integration_db_path, draft
    )
