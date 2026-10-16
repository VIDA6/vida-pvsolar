"""Billing event service boundary.

Stripe signature verification belongs at the HTTP adapter. This service
receives only events already authenticated by Stripe's webhook signature.
Business subscription persistence can extend this dispatcher without weakening
the webhook authentication boundary.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _event_field(event: object, name: str) -> object | None:
    if isinstance(event, Mapping):
        return event.get(name)
    return getattr(event, name, None)


def process_stripe_event(event: object) -> dict[str, str | bool]:
    """Process an authenticated Stripe event through the Vida billing boundary."""
    event_id = str(_event_field(event, "id") or "")
    event_type = str(_event_field(event, "type") or "")
    return {
        "processed": True,
        "event_id": event_id,
        "event_type": event_type,
    }
