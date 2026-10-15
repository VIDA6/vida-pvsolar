"""Bridge bill history into the Phase 7 load-profile calibration engine."""
from __future__ import annotations

import math
from collections import defaultdict

from ..platform.bills import (
    ProfileCalibrationMetric,
    ProfileCalibrationRequest,
    ProfileCalibrationResult,
)
from ..platform.loads import BillingMonth, BillCalibrationRequest, LoadProfileResult
from .consumption_history import build_history
from .load_profile import calibrate_to_bills


def _monthly_energy(profile: LoadProfileResult) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for point in profile.points:
        grouped[point.timestamp.strftime('%Y-%m')].append(
            float(point.energy_kwh or 0.0)
        )
    return {
        month: math.fsum(values)
        for month, values in grouped.items()
    }


def calibrate_profile(req: ProfileCalibrationRequest) -> ProfileCalibrationResult:
    template = LoadProfileResult.model_validate(req.template)
    history = build_history(req.bills)
    accepted = [
        entry for entry in history.entries
        if entry.status in {'MEASURED', 'ESTIMATED'}
    ]
    if not accepted:
        raise ValueError('No complete non-overlapping bills are available for calibration')

    targets: dict[str, float] = defaultdict(float)
    days: dict[str, int] = defaultdict(int)
    for entry in accepted:
        # Phase 8 uses period-end month as an explicit deterministic convention.
        month = entry.period_end.strftime('%Y-%m')
        targets[month] += entry.kwh
        days[month] += entry.billing_days

    bill_months = [
        BillingMonth(
            month=month,
            monthly_kwh=targets[month],
            billing_days=days[month],
        )
        for month in sorted(targets)
    ]
    calibrated = calibrate_to_bills(
        BillCalibrationRequest(template=template, bills=bill_months)
    )

    before = _monthly_energy(template)
    after = _monthly_energy(calibrated)
    metrics: list[ProfileCalibrationMetric] = []
    for month in sorted(targets):
        base = before.get(month, 0.0)
        target = targets[month]
        actual = after.get(month, 0.0)
        metrics.append(ProfileCalibrationMetric(
            month=month,
            before_kwh=base,
            target_kwh=target,
            after_kwh=actual,
            scale_factor=(target / base if base > 0 else 0.0),
            monthly_error_kwh=actual - target,
        ))

    bill_count = len(accepted)
    warnings = list(history.warnings)
    warnings.append('BILL_PERIOD_END_MONTH_MAPPING')
    if bill_count == 1:
        confidence = 0.35
        warnings.extend(['INSUFFICIENT_HISTORY', 'PROFILE_SYNTHETIC'])
    elif bill_count < 12:
        confidence = 0.60
        warnings.append('PROFILE_SYNTHETIC')
    else:
        confidence = 0.75
    if template.source_type == 'MEASURED':
        confidence = min(0.90, confidence + 0.15)

    annual_error = math.fsum(m.monthly_error_kwh for m in metrics)
    return ProfileCalibrationResult(
        profile=calibrated.model_dump(mode='json'),
        metrics=metrics,
        annual_error_kwh=annual_error,
        confidence=confidence,
        warnings=list(dict.fromkeys(warnings)),
    )
