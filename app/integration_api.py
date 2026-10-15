"""Secure provider-neutral external-integration HTTP API.

Public ingress accepts only the canonical Integration Core contract. Private
provider compatibility adapters must translate into that contract before
calling Vida.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from .config import settings
from .platform.integrations import (
    IncomingRequestPayload,
    IntegrationSource,
    RequestStatus,
)
from .services import (
    integration_security,
    integration_service,
    integration_storage,
)

router = APIRouter(tags=["integrations"])

CURRENT_CONTRACT_VERSION = "integration-core-v1"
CONTRACT_HEADER = "x-vida-contract-version"
_SUPPORTED_PARS_CONTRACTS = {CURRENT_CONTRACT_VERSION}


def _secret_for(source: str) -> str:
    if source == "SOLARSANJ":
        return settings.solarsanj_webhook_secret
    if source == "PARS_ENERGY":
        return settings.pars_energy_webhook_secret
    raise ValueError("UNKNOWN_INTEGRATION_SOURCE")


def _verify_webhook(source: str, request: Request, body: bytes) -> None:
    try:
        integration_security.verify_hmac(
            secret=_secret_for(source),
            timestamp=request.headers.get("x-vida-timestamp"),
            signature=request.headers.get("x-vida-signature"),
            body=body,
            max_skew_seconds=settings.webhook_max_skew_seconds,
        )
    except integration_security.WebhookSecurityError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


def _read_json(body: bytes) -> object:
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=422, detail="WEBHOOK_PAYLOAD_INVALID") from None


def _persist(
    source: str,
    payload: IncomingRequestPayload,
    body: bytes,
    *,
    readiness_override: tuple[str, list[str]] | None = None,
):
    try:
        return integration_service.receive_request(
            settings.integration_db_path,
            source=source,
            payload=payload,
            raw_body=body,
            readiness_override=readiness_override,
        )
    except integration_service.IntegrationConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


def _receipt_response(receipt):
    return JSONResponse(
        status_code=200 if receipt.idempotent_replay else 201,
        content=receipt.model_dump(mode="json"),
        headers={"X-Vida-Contract-Version": CURRENT_CONTRACT_VERSION},
    )


async def _receive(source: str, request: Request):
    body = await request.body()
    if len(body) > settings.integration_max_body_bytes:
        raise HTTPException(status_code=413, detail="WEBHOOK_BODY_TOO_LARGE")
    _verify_webhook(source, request, body)

    raw = _read_json(body)
    try:
        payload = IncomingRequestPayload.model_validate(raw)
    except ValidationError:
        raise HTTPException(status_code=422, detail="WEBHOOK_PAYLOAD_INVALID") from None

    return _receipt_response(_persist(source, payload, body))


@router.post("/v1/integrations/solarsanj/requests")
async def solarsanj_request(request: Request):
    return await _receive("SOLARSANJ", request)


@router.post("/v1/integrations/pars-energy/requests")
async def pars_energy_request(request: Request):
    """Accept only the canonical Integration Core contract."""
    body = await request.body()
    if len(body) > settings.integration_max_body_bytes:
        raise HTTPException(status_code=413, detail="WEBHOOK_BODY_TOO_LARGE")

    _verify_webhook("PARS_ENERGY", request, body)

    requested_contract = request.headers.get(CONTRACT_HEADER)
    if requested_contract and requested_contract not in _SUPPORTED_PARS_CONTRACTS:
        raise HTTPException(
            status_code=400,
            detail="UNSUPPORTED_INTEGRATION_CONTRACT",
        )

    raw = _read_json(body)
    try:
        payload = IncomingRequestPayload.model_validate(raw)
    except ValidationError:
        raise HTTPException(
            status_code=422,
            detail="WEBHOOK_PAYLOAD_INVALID",
        ) from None

    return _receipt_response(_persist("PARS_ENERGY", payload, body))


@router.get("/v1/integrations/requests")
def integration_inbox(
    source: IntegrationSource | None = None,
    status: RequestStatus | None = None,
    limit: int = 20,
    offset: int = 0,
):
    try:
        return integration_storage.list_requests(
            settings.integration_db_path,
            source=source,
            status=status,
            limit=limit,
            offset=offset,
        ).model_dump(mode="json")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@router.get("/v1/integrations/requests/{request_id}")
def integration_request_detail(request_id: str):
    result = integration_storage.get_request(
        settings.integration_db_path, request_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="INCOMING_REQUEST_NOT_FOUND")
    return result.model_dump(mode="json")


@router.post("/v1/integrations/requests/{request_id}/convert")
def integration_convert(request_id: str):
    try:
        return integration_service.convert_to_project_draft(
            settings.integration_db_path,
            settings.equipment_db_path,
            settings.load_db_path,
            request_id,
        ).model_dump(mode="json")
    except ValueError as exc:
        code = str(exc)
        raise HTTPException(
            status_code=404 if code == "INCOMING_REQUEST_NOT_FOUND" else 400,
            detail=code,
        ) from None


@router.get("/v1/integrations/requests/{request_id}/project-draft")
def integration_project_draft(request_id: str):
    result = integration_storage.get_project_draft(
        settings.integration_db_path, request_id
    )
    if result is None:
        raise HTTPException(status_code=404, detail="PROJECT_DRAFT_NOT_FOUND")
    return result.model_dump(mode="json")
