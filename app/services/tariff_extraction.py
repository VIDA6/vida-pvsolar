"""Evidence-only tariff/cost view for Phase 8; this is not a tariff engine."""
from __future__ import annotations

from ..platform.bills import BillRecord


def tariff_view(bill: BillRecord) -> dict:
    tariff = bill.tariff
    tariff_unknown = (
        tariff is None
        or (
            tariff.tariff_name is None
            and tariff.tariff_code is None
            and all(
                value is None
                for value in (
                    tariff.energy_rate if tariff else None,
                    tariff.peak_rate if tariff else None,
                    tariff.mid_peak_rate if tariff else None,
                    tariff.off_peak_rate if tariff else None,
                    tariff.demand_rate if tariff else None,
                    tariff.fixed_charge if tariff else None,
                    tariff.tax_rate if tariff else None,
                )
            )
        )
    )
    blended = None
    if (
        bill.total_amount is not None
        and bill.consumption_kwh is not None
        and bill.consumption_kwh > 0
    ):
        blended = bill.total_amount / bill.consumption_kwh
    warnings: list[str] = []
    if tariff_unknown:
        warnings.append('TARIFF_NOT_IDENTIFIED')
    if bill.total_amount is not None and bill.currency == 'UNKNOWN':
        warnings.append('UNKNOWN_CURRENCY')
    return {
        'bill_id': bill.bill_id,
        'tariff_unknown': tariff_unknown,
        'tariff': tariff.model_dump(mode='json') if tariff else None,
        'effective_blended_cost_per_kwh': blended,
        'currency': bill.currency,
        'warnings': warnings,
    }


# Backward-compatible service name used by the Phase 8 API route.
def tariff_evidence(bill: BillRecord) -> dict:
    return tariff_view(bill)
