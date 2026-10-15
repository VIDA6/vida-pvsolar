"""Verified Whop webhook -> durable inbox -> authoritative API snapshot.

No entitlement writes. No client-provided identity may activate premium.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .whop_api_reconciliation import (
    WhopReconciliationError, fetch_membership,
    membership_id_from_verified_event, reconcile_membership,
)
from .whop_verified_inbox import record_verified_delivery


def process_verified_whop_delivery(
    path: str | Path, *, event: dict, event_id: str, raw_body: bytes,
    api_key: str, expected_plan_id: str, expected_company_id: str,
) -> str:
    """Return reconciled or duplicate; raise on provider failure.

    Even duplicate deliveries are rechecked when pending; a failed provider
    lookup is never acknowledged as successfully reconciled.
    """
    membership_id = membership_id_from_verified_event(event)
    if not all((api_key, expected_plan_id, expected_company_id)):
        raise WhopReconciliationError("RECONCILIATION_NOT_CONFIGURED")
    record_verified_delivery(
        path, event_id=event_id, event_type=event["type"], raw_body=raw_body,
    )
    # Network call outside transaction; retry after any transient failure.
    authoritative = fetch_membership(membership_id, api_key)
    outcome = reconcile_membership(
        path, membership_id=membership_id, membership=authoritative,
        expected_plan_id=expected_plan_id,
        expected_company_id=expected_company_id,
    )
    with sqlite3.connect(path, timeout=10) as db:
        db.execute(
            "UPDATE whop_verified_delivery SET state=? WHERE event_id=?",
            ("reconciled_" + outcome, event_id),
        )
    return outcome
