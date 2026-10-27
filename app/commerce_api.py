"""Opt-in commerce routes. The existing Auth0 and MCP endpoints are unchanged."""
from __future__ import annotations
import json
from pathlib import Path
import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from .services import vida_commerce as policy
from .services import vida_commerce_store as store

router = APIRouter(tags=["commerce"])
ORIGIN = "https://vida-pvsolar.onrender.com"
COOKIE = "__Secure-vida-billing"


class Checkout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str = Field(pattern="^(one_time|monthly|annual)$")


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=40, max_length=100)


def ready():
    if not policy.enabled():
        raise HTTPException(503, "VIDA commerce is awaiting verified Whop configuration")


def user(request: Request) -> tuple[str, str]:
    principal = getattr(request.state, "principal", None)
    if principal:
        try:
            return policy.identity(principal)
        except policy.CommerceError:
            raise HTTPException(401, "Verified Auth0 authentication required") from None
    if request.headers.get("origin") not in (None, ORIGIN):
        raise HTTPException(403, "Invalid billing origin")
    if request.method != "GET" and request.headers.get("origin") != ORIGIN:
        raise HTTPException(403, "Billing origin required")
    try:
        return store.browser_identity(request.cookies.get(COOKIE, ""))
    except policy.CommerceError:
        raise HTTPException(401, "Open billing from your authenticated VIDA account") from None


def unavailable():
    return HTTPException(503, "Billing verification is unavailable; do not pay again")


@router.get("/pricing", response_class=HTMLResponse)
def pricing():
    return HTMLResponse(Path(__file__).with_name("commerce_pricing.html").read_text(), headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self' https://whop.com",
    })


@router.get("/billing/assets/{name}")
def asset(name: str):
    if name not in {"commerce_pricing.js", "commerce_pricing.css"}:
        raise HTTPException(404)
    return Response(Path(__file__).with_name(name).read_text(), media_type="text/javascript" if name.endswith("js") else "text/css",
                    headers={"X-Content-Type-Options": "nosniff"})


@router.get("/billing/catalog")
def catalog():
    # Informational prices are expected configuration, not a claim of live verification.
    return {"enabled": policy.enabled(), "plans": [{"key": p.key, "price": str(p.price), "currency": "USD", "trial_days": p.trial}
                                                    for p in policy.plans().values()]}


@router.post("/v1/commerce/session")
def create_session(request: Request):
    ready()
    try:
        issuer, subject = policy.identity(getattr(request.state, "principal", None))
    except policy.CommerceError:
        raise HTTPException(401, "Verified Auth0 authentication required") from None
    try:
        ticket = store.session(issuer, subject)
    except (policy.CommerceError, psycopg.Error):
        raise unavailable() from None
    return JSONResponse({"billing_url": ORIGIN + "/pricing#ticket=" + ticket}, headers={"Cache-Control": "no-store"})


@router.post("/billing/session")
def exchange(data: Ticket, request: Request):
    ready()
    if request.headers.get("origin") != ORIGIN:
        raise HTTPException(403, "Invalid billing origin")
    try:
        token = store.exchange(data.ticket)
    except policy.CommerceError:
        raise HTTPException(401, "Invalid or expired billing ticket") from None
    except psycopg.Error:
        raise unavailable() from None
    response = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
    response.set_cookie(COOKIE, token, max_age=900, secure=True, httponly=True, samesite="strict", path="/billing")
    return response


@router.post("/billing/checkout")
@router.post("/v1/commerce/checkout")
def checkout(data: Checkout, request: Request):
    ready()
    issuer, subject = user(request)
    try:
        url = store.checkout(issuer, subject, data.plan)
    except (policy.CommerceError, psycopg.Error, OSError):
        raise unavailable() from None
    return JSONResponse({"checkout_url": url}, headers={"Cache-Control": "no-store"})


@router.get("/billing/status")
@router.get("/v1/commerce/status")
def status(request: Request):
    ready()
    issuer, subject = user(request)
    try:
        result = store.status(issuer, subject)
    except (policy.CommerceError, psycopg.Error, OSError):
        raise unavailable() from None
    return JSONResponse({"purchases": result}, headers={"Cache-Control": "no-store"})


@router.post("/v1/commerce/evaluations/{purchase}")
def evaluate(purchase: str, payload: dict, request: Request):
    ready()
    issuer, subject = user(request)
    from .platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
    from .services.engineering_pipeline import run_engineering_pipeline
    from pydantic import ValidationError
    try:
        validated = UnifiedEngineeringPipelineRequest.model_validate(payload)
    except ValidationError:
        raise HTTPException(422, "Invalid engineering project input") from None
    try:
        result = store.evaluate(issuer, subject, purchase, validated.model_dump(mode="json"),
            lambda data: run_engineering_pipeline(UnifiedEngineeringPipelineRequest.model_validate(data)).model_dump(mode="json"))
    except policy.CommerceError as exc:
        if str(exc) in {"PURCHASE_NOT_FOUND", "REPORT_NOT_FOUND"}:
            raise HTTPException(404, "Purchase not found") from None
        if str(exc) == "SINGLE_PROJECT_QUOTA_EXHAUSTED":
            raise HTTPException(409, "This purchase is already assigned to another project evaluation") from None
        raise unavailable() from None
    except psycopg.Error:
        raise unavailable() from None
    return JSONResponse(result, headers={"Cache-Control": "no-store"})


@router.get("/billing/reports/{report_id}")
@router.get("/v1/commerce/reports/{report_id}")
def report(report_id: str, request: Request):
    ready()
    issuer, subject = user(request)
    try:
        result = store.report(issuer, subject, report_id)
    except policy.CommerceError:
        raise HTTPException(404, "Report not found") from None
    except psycopg.Error:
        raise unavailable() from None
    return Response(json.dumps(result, ensure_ascii=False), media_type="application/json",
                    headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="vida-project-report.json"'})
