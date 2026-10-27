"""Stripe billing HTTP boundary."""
from __future__ import annotations

import asyncio

import os
import stripe
from fastapi import APIRouter, HTTPException, Request

from .config import settings
from .services import billing


router = APIRouter(prefix="/v1/billing", tags=["billing"])


@router.post("/webhook")
async def stripe_webhook(request: Request):
    """Verify Stripe's signature over the untouched raw request body."""
    signature = request.headers.get("Stripe-Signature")
    if not signature:
        raise HTTPException(
            status_code=400,
            detail="Missing Stripe-Signature header",
        )
    if not settings.stripe_webhook_secret:
        raise HTTPException(
            status_code=503,
            detail="Stripe webhook secret is not configured",
        )

    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(
            payload,
            signature,
            settings.stripe_webhook_secret,
        )
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid Stripe webhook payload",
        ) from None
    except stripe.error.SignatureVerificationError:
        raise HTTPException(
            status_code=400,
            detail="Invalid Stripe webhook signature",
        ) from None

    processed = billing.process_stripe_event(event)
    return {"received": True, **processed}


@router.post("/whop/webhook")
async def whop_webhook(request: Request):
    """Verify raw Whop signature; never grant access from an unrecognized payload.

    Full Expert product events update the signed event inbox. Premium calls
    still require a verified account link and a current Whop access check.
    """
    from .services.whop_webhook_verify import (
        WhopWebhookRejected, verify_whop_webhook,
    )
    secret = os.environ.get("VIDA_WHOP_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=503, detail="Whop webhook is not configured")
    raw = await request.body()
    try:
        event = verify_whop_webhook(raw, dict(request.headers), secret)
    except WhopWebhookRejected:
        raise HTTPException(status_code=400, detail="Invalid Whop webhook") from None
    from .services.vida_commerce import enabled as commerce_enabled, CommerceError
    if commerce_enabled():
        from .services.vida_commerce_store import process_delivery
        import psycopg
        try:
            outcome = await asyncio.to_thread(process_delivery, event, request.headers.get("webhook-id", ""), raw)
        except CommerceError as exc:
            if str(exc) == "DELIVERY_CONFLICT":
                raise HTTPException(409, "Whop delivery conflict") from None
            raise HTTPException(503, "Whop commerce reconciliation unavailable") from None
        except (psycopg.Error, OSError):
            raise HTTPException(503, "Whop commerce storage unavailable") from None
        return {"received": True, "reconciliation": outcome}
    # PostgreSQL takes precedence when configured. Never fall back to ephemeral
    # SQLite after a PostgreSQL connection failure.
    if os.environ.get("DATABASE_URL", "").strip():
        from .services.whop_postgres import (
            WhopPostgresError, process_postgres_delivery,
        )
        from .services.whop_api_reconciliation import WhopReconciliationError
        import psycopg
        try:
            from .services.whop_connect_events import expert_event_state, process_expert_delivery
            expert_state, _ = expert_event_state(event)
            if expert_state in {"expert_active", "expert_inactive", "ignored_other_product"}:
                outcome = process_expert_delivery(event=event,
                    event_id=request.headers.get("webhook-id", ""), raw_body=raw)
                return {"received": True, "reconciliation": outcome,
                        "premium_granted": False, "access_authority": "whop_product_api"}
            reconcile = os.environ.get("VIDA_WHOP_RECONCILE_ENABLED", "").lower() == "true"
            company_id = os.environ.get("VIDA_WHOP_COMPANY_ID", "")
            if reconcile and not company_id:
                from .services.whop_live_access import configured_product_company
                company_id = configured_product_company()
            outcome = process_postgres_delivery(
                event=event,
                event_id=request.headers.get("webhook-id", ""),
                raw_body=raw,
                reconcile=reconcile,
                api_key=os.environ.get("VIDA_WHOP_API_KEY", ""),
                plan_id=os.environ.get("VIDA_WHOP_PLAN_ID", ""),
                company_id=company_id,
            )
        except WhopPostgresError as exc:
            if str(exc) == "EVENT_ID_CONFLICT":
                raise HTTPException(status_code=409, detail="Whop delivery conflict") from None
            raise HTTPException(status_code=503, detail="Whop PostgreSQL unavailable") from None
        except (WhopReconciliationError, psycopg.Error, OSError, ValueError):
            raise HTTPException(status_code=503, detail="Whop PostgreSQL reconciliation failed") from None
        return {"received": True, "reconciliation": outcome, "premium_granted": False}
    # Signature-verified delivery only. Never create entitlements from this payload.
    # Opt-in while event schema and membership reconciliation remain unverified.
    inbox_path = os.environ.get("VIDA_WHOP_INBOX_DB_PATH", "").strip()
    if inbox_path:
        import sqlite3
        from .services.whop_verified_inbox import (
            WhopInboxRejected, record_verified_delivery,
        )
        delivery_id = request.headers.get("webhook-id", "")
        try:
            record_verified_delivery(
                inbox_path, event_id=delivery_id,
                event_type=event["type"], raw_body=raw,
            )
        except WhopInboxRejected:
            raise HTTPException(status_code=409, detail="Whop delivery conflict") from None
        except (OSError, sqlite3.DatabaseError):
            raise HTTPException(status_code=503, detail="Whop inbox unavailable") from None
    if os.environ.get("VIDA_WHOP_RECONCILE_ENABLED", "").lower() == "true":
        from .services.whop_webhook_pipeline import process_verified_whop_delivery
        from .services.whop_api_reconciliation import WhopReconciliationError
        from .services.whop_verified_inbox import WhopInboxRejected
        import sqlite3
        if not inbox_path:
            raise HTTPException(status_code=503, detail="Whop inbox not configured")
        try:
            result = process_verified_whop_delivery(
                inbox_path, event=event,
                event_id=request.headers.get("webhook-id", ""), raw_body=raw,
                api_key=os.environ.get("VIDA_WHOP_API_KEY", ""),
                expected_plan_id=os.environ.get("VIDA_WHOP_PLAN_ID", ""),
                expected_company_id=os.environ.get("VIDA_WHOP_COMPANY_ID", ""),
            )
        except WhopInboxRejected:
            raise HTTPException(status_code=409, detail="Whop delivery conflict") from None
        except (WhopReconciliationError, OSError, sqlite3.DatabaseError):
            raise HTTPException(status_code=503, detail="Whop reconciliation failed") from None
        return {"received": True, "reconciliation": result, "premium_granted": False}
    # No membership mutations here. Unknown events must not create entitlements.
    # Return a non-success status to prevent falsely acknowledging processing.
    raise HTTPException(
        status_code=503,
        detail="Whop event reconciliation is not yet enabled",
    )


