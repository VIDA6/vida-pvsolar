"""Shared bill identity helpers used by storage and history assembly."""
from __future__ import annotations

from ..platform.bills import BillRecord


def billing_period(bill: BillRecord):
    """Return normalized billing-period endpoints when available."""
    start = (
        bill.billing_period_start.normalized_date
        if bill.billing_period_start
        else None
    )
    end = (
        bill.billing_period_end.normalized_date
        if bill.billing_period_end
        else None
    )
    return start, end


def account_key(bill: BillRecord) -> str | None:
    """Return the stable account key used for bill grouping."""
    return bill.account_id or bill.meter_id
