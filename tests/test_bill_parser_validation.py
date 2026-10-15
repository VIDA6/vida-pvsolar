from __future__ import annotations

from datetime import date, datetime, timezone

from app.platform.document_intelligence import OCRBlock
from app.services.bill_normalization import (
    normalize_date, normalize_text, parse_number,
)
from app.services.bill_parser import parse_bill
from app.platform.bills import IntervalConsumptionPoint
from app.services.bill_validation import validate_bill
from tests.bill_fixtures import fixture_bbox, make_bill, make_extraction


def test_persian_digits_and_characters_are_normalized():
    assert normalize_text("۱۲۳۴ ك ي") == "1234 ک ی"


def test_arabic_indic_digits_are_normalized():
    assert normalize_text("١٢٣٤") == "1234"


def test_persian_thousands_separator_parses_without_scale_change():
    assert parse_number("۱٬۲۳۴") == 1234.0


def test_solar_hijri_date_is_normalized_to_gregorian():
    result = normalize_date("1405/01/01")
    assert result.calendar == "SOLAR_HIJRI"
    assert result.normalized_date == date(2026, 3, 21)


def test_parser_extracts_core_bill_fields():
    extraction = make_extraction(
        "Electricity bill\n"
        "Consumption: 1234 kWh\n"
        "Billing Days: 30\n"
        "Previous Reading: 1000 kWh\n"
        "Current Reading: 2234 kWh\n"
        "Peak kWh: 400\n"
        "Mid Peak: 500\n"
        "Off Peak: 334\n"
        "Maximum Demand: 12 kW\n"
        "Total Amount: 2500000 IRR\n"
        "Bill ID: 123456\n"
        "Payment ID: 987654"
    )
    bill, is_bill, score, reasons = parse_bill(extraction)
    assert is_bill is True
    assert score >= .45
    assert bill.consumption_kwh == 1234
    assert bill.billing_days == 30
    assert bill.maximum_demand_kw == 12
    assert bill.currency == "IRR"
    assert bill.bill_identifier == "123456"
    assert any(reason.startswith("FOUND:") for reason in reasons)
def test_raw_persian_value_is_preserved_separately_from_normalized_value():
    bill, _, _, _ = parse_bill(make_extraction(
        "برق\nمصرف دوره: ۱٬۲۳۴ kWh"
    ))
    evidence = next(
        item for item in bill.field_provenance
        if item.field_name == "consumption_kwh"
    )
    assert "۱٬۲۳۴" in evidence.raw_value
    assert evidence.normalized_value == "1234.0"


def test_currency_is_not_silently_converted():
    bill, _, _, _ = parse_bill(make_extraction(
        "Electricity bill\nConsumption: 100 kWh\nTotal Amount: 1000"
    ))
    assert bill.currency == "UNKNOWN"
    assert bill.total_amount == 1000
    assert "UNKNOWN_CURRENCY" in bill.review_flags


def test_ocr_bounding_box_is_preserved_in_field_provenance():
    block = OCRBlock(
        text="Consumption: 1234 kWh",
        page=1,
        bounding_box=fixture_bbox(),
        confidence=.97,
        language="en",
        reading_order=0,
    )
    bill, _, _, _ = parse_bill(make_extraction(
        "ignored", ocr=True, blocks=[block]
    ))
    evidence = next(
        item for item in bill.field_provenance
        if item.field_name == "consumption_kwh"
    )
    assert evidence.bounding_box == fixture_bbox()
    assert evidence.extraction_method == "OCR"


def test_missing_consumption_is_blocked_not_zero_filled():
    bill = make_bill().model_copy(update={"consumption_kwh": None})
    result = validate_bill(bill)
    issue = next(
        issue for issue in result.issues
        if issue.code == "BILL_CONSUMPTION_MISSING"
    )
    assert issue.severity == "BLOCKED"
    assert result.status == "REVIEW_REQUIRED"
def test_current_below_previous_reading_is_blocked():
    bill = make_bill().model_copy(update={
        "previous_reading": 2000.0,
        "current_reading": 1500.0,
    })
    result = validate_bill(bill)
    issue = next(
        issue for issue in result.issues
        if issue.code == "METER_READING_CONFLICT"
    )
    assert issue.severity == "BLOCKED"


def test_component_energy_and_cost_mismatches_are_detected():
    bill = make_bill(kwh=1000, total=1000).model_copy(update={
        "peak_kwh": 100.0,
        "mid_peak_kwh": 100.0,
        "off_peak_kwh": 100.0,
        "fixed_charge": 100.0,
        "energy_charge": 100.0,
        "tax": 100.0,
    })
    codes = {issue.code for issue in validate_bill(bill).issues}
    assert "ENERGY_COMPONENT_MISMATCH" in codes
    assert "TOTAL_COST_MISMATCH" in codes


def test_nonpositive_billing_days_are_rejected_by_validation():
    bill = make_bill().model_copy(update={"billing_days": 0})
    result = validate_bill(bill)
    issue = next(
        issue for issue in result.issues
        if issue.code == "BILL_PERIOD_INVALID"
    )
    assert issue.severity == "BLOCKED"
    assert result.status == "REJECTED"


def test_interval_consumption_contract_is_timezone_and_unit_safe():
    point = IntervalConsumptionPoint(
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        energy_kwh=1.25,
        source_format="SMART_METER",
    )
    assert point.energy_kwh == 1.25
    assert point.source_format == "SMART_METER"
