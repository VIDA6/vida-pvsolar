from __future__ import annotations

from app.platform.bills import ProfileCalibrationRequest
from app.services.bill_profile_calibration import calibrate_profile
from app.services.consumption_history import build_history, summarize_history
from app.services.tariff_extraction import tariff_evidence
from tests.bill_fixtures import make_bill, make_hourly_template


def test_one_bill_history_has_daily_and_blended_cost():
    history = build_history([make_bill(kwh=310.0, total=620.0)])
    assert len(history.entries) == 1
    entry = history.entries[0]
    assert entry.kwh_per_day == 10.0
    assert entry.effective_blended_cost_per_kwh == 2.0


def test_duplicate_bill_is_excluded_from_history_totals():
    first = make_bill(kwh=100.0, bill_id="bill.a")
    duplicate = first.model_copy(update={"bill_id": "bill.b"})
    history = build_history([first, duplicate])
    statuses = [item.status for item in history.entries]
    assert statuses == ["MEASURED", "EXCLUDED_DUPLICATE"]
    assert summarize_history(history).total_kwh == 100.0


def test_overlapping_bill_is_excluded():
    first = make_bill(month=1, kwh=100.0)
    second = make_bill(month=2, kwh=200.0).model_copy(update={
        "billing_period_start": first.billing_period_end.model_copy(update={
            "raw_date": "2026-01-20",
            "normalized_date": first.billing_period_end.normalized_date.replace(day=20),
        }),
        "billing_days": 40,
    })
    history = build_history([first, second])
    assert history.entries[1].status == "EXCLUDED_OVERLAP"
    assert "OVERLAPPING_BILL_PERIOD" in history.entries[1].warnings


def test_six_bills_produce_seasonality_but_estimated_annualization():
    bills = [make_bill(month=m, kwh=100.0 * m) for m in range(1, 7)]
    summary = summarize_history(build_history(bills))
    assert summary.bill_count == 6
    assert len(summary.seasonality_index) == 6
    assert summary.annualized_status == "ESTIMATED"


def test_twelve_months_produce_measured_annual_total():
    bills = [make_bill(month=m, kwh=100.0 * m) for m in range(1, 13)]
    summary = summarize_history(build_history(bills))
    assert summary.bill_count == 12
    assert summary.total_kwh == 7800.0
    assert summary.annualized_kwh == 7800.0
    assert summary.annualized_status == "MEASURED"
    assert summary.peak_month == "2026-12"
    assert summary.low_month == "2026-01"


def test_missing_month_is_reported():
    bills = [make_bill(month=1), make_bill(month=3)]
    summary = summarize_history(build_history(bills))
    assert any(item == "MISSING_PERIOD:2026-02" for item in summary.warnings)


def test_tariff_evidence_never_infers_rate_from_blended_cost():
    bill = make_bill(kwh=100.0, total=250.0, currency="TOMAN")
    result = tariff_evidence(bill)
    assert result["tariff_unknown"] is True
    assert result["tariff"] is None
    assert result["effective_blended_cost_per_kwh"] == 2.5
    assert result["currency"] == "TOMAN"


def test_twelve_month_bill_calibration_produces_8760_and_zero_monthly_error():
    template = make_hourly_template(2026)
    bills = [make_bill(month=m, kwh=1000.0) for m in range(1, 13)]
    result = calibrate_profile(ProfileCalibrationRequest(
        template=template.model_dump(mode="json"),
        bills=bills,
    ))
    assert len(result.profile["points"]) == 8760
    assert result.profile["profile_type"] == "BILL_CALIBRATED"
    assert result.profile["source_type"] == "ESTIMATED"
    assert len(result.metrics) == 12
    assert max(abs(item.monthly_error_kwh) for item in result.metrics) < 1e-6
    assert abs(result.annual_error_kwh) < 1e-6
    assert result.confidence == 0.75
