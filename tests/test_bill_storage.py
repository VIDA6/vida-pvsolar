from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from app.platform.bills import BillCorrection, NormalizedDate
from app.services import bill_storage
from tests.bill_fixtures import make_analysis, make_bill, make_extraction


def test_status_does_not_create_database(tmp_path):
    db = tmp_path / "bills.sqlite3"
    status = bill_storage.store_status(db)
    assert status["state"] == "EMPTY_NOT_INITIALIZED"
    assert not db.exists()


def test_persist_and_retrieve_roundtrip(tmp_path):
    db = tmp_path / "bills.sqlite3"
    analysis = make_analysis()
    persisted = bill_storage.persist_analysis(db, analysis)
    assert persisted.persisted is True
    restored = bill_storage.get_bill(db, analysis.bill.bill_id)
    assert restored is not None
    assert restored.consumption_kwh == analysis.bill.consumption_kwh
    assert bill_storage.store_status(db)["bill_count"] == 1


def test_exact_document_duplicate_is_rejected(tmp_path):
    db = tmp_path / "bills.sqlite3"
    analysis = make_analysis()
    bill_storage.persist_analysis(db, analysis)
    with pytest.raises(ValueError, match="DUPLICATE_BILL"):
        bill_storage.persist_analysis(db, analysis)


def test_semantic_duplicate_is_rejected_even_with_new_document_hash(tmp_path):
    db = tmp_path / "bills.sqlite3"
    first = make_analysis()
    bill_storage.persist_analysis(db, first)
    second_extraction = make_extraction("Electricity bill\nConsumption: 999 kWh")
    second_bill = first.bill.model_copy(update={
        "bill_id": "bill.semantic.second",
        "document_id": second_extraction.document.document_id,
    })
    second = make_analysis(second_bill, second_extraction)
    with pytest.raises(ValueError, match="DUPLICATE_BILL"):
        bill_storage.persist_analysis(db, second)


def test_overlap_is_persisted_with_review_warning_not_double_counted(tmp_path):
    db = tmp_path / "bills.sqlite3"
    first = make_analysis(make_bill(month=1, kwh=100.0))
    bill_storage.persist_analysis(db, first)
    second_bill = make_bill(month=2, kwh=200.0, bill_id="bill.overlap").model_copy(update={
        "billing_period_start": NormalizedDate(
            raw_date="2026-01-20", calendar="GREGORIAN",
            normalized_date=date(2026, 1, 20), timezone="UTC", confidence=1.0,
        ),
        "billing_days": 40,
    })
    second = make_analysis(second_bill, make_extraction("Electricity bill\nConsumption: 200 kWh"))
    persisted = bill_storage.persist_analysis(db, second)
    assert "OVERLAPPING_BILL_PERIOD" in persisted.validation.review_flags
    rows = bill_storage.list_history_rows(db)
    assert len(rows) == 2


def test_correction_is_append_only_and_does_not_mutate_original_record(tmp_path):
    db = tmp_path / "bills.sqlite3"
    analysis = make_analysis()
    bill_storage.persist_analysis(db, analysis)
    original = bill_storage.get_bill(db, analysis.bill.bill_id)
    result = bill_storage.add_correction(db, BillCorrection(
        bill_id=analysis.bill.bill_id,
        field_name="consumption_kwh",
        original_value=str(original.consumption_kwh),
        corrected_value="999",
        corrected_by="pytest",
        correction_timestamp=datetime.now(timezone.utc),
    ))
    assert result["correction_id"].startswith("corr.")
    unchanged = bill_storage.get_bill(db, analysis.bill.bill_id)
    assert unchanged.consumption_kwh == original.consumption_kwh
