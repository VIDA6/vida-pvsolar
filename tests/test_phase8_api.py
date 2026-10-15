from __future__ import annotations

from dataclasses import replace

from fastapi.testclient import TestClient

from app import main
from app.main import app
from app.services import bill_analysis
from tests.bill_fixtures import make_analysis, make_bill, make_extraction

client = TestClient(app)


def configure(monkeypatch, tmp_path):
    bill_db = tmp_path / "bills.sqlite3"
    monkeypatch.setattr(
        main,
        "settings",
        replace(main.settings, bill_db_path=str(bill_db)),
    )
    return bill_db


def parsed_analysis():
    return bill_analysis.analyze_extraction(make_extraction(
        "Electricity bill\n"
        "Consumption: 1000 kWh\n"
        "Billing Days: 31\n"
        "Period Start: 2026/01/01\n"
        "Period End: 2026/01/31\n"
        "Account ID: 12345\n"
        "Meter ID: 555\n"
        "Total Amount: 2000000 IRR"
    ))


def test_bill_status_and_ocr_status_are_read_only(monkeypatch, tmp_path):
    bill_db = configure(monkeypatch, tmp_path)
    response = client.get("/v1/bills/status")
    assert response.status_code == 200
    assert response.json()["state"] == "EMPTY_NOT_INITIALIZED"
    assert not bill_db.exists()
    ocr = client.get("/v1/bills/ocr/status")
    assert ocr.status_code == 200
    assert ocr.json()["status"] == "OCR_UNAVAILABLE"
    assert not bill_db.exists()


def test_parse_only_does_not_create_database(monkeypatch, tmp_path):
    bill_db = configure(monkeypatch, tmp_path)
    extraction = make_extraction("Electricity bill\nConsumption: 1234 kWh")
    response = client.post(
        "/v1/bills/parse", json=extraction.model_dump(mode="json")
    )
    assert response.status_code == 200
    assert response.json()["bill"]["consumption_kwh"] == 1234
    assert response.json()["persisted"] is False
    assert not bill_db.exists()


def test_analyze_rejects_unsupported_file_with_machine_code(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    response = client.post(
        "/v1/bills/analyze",
        files={"file": ("bill.txt", b"not a bill binary", "text/plain")},
    )
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "UNSUPPORTED_DOCUMENT_TYPE"


def test_validate_endpoint_returns_structured_issues(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    bill = make_bill().model_copy(update={"consumption_kwh": None})
    response = client.post(
        "/v1/bills/validate", json=bill.model_dump(mode="json")
    )
    assert response.status_code == 200
    codes = {issue["code"] for issue in response.json()["issues"]}
    assert "BILL_CONSUMPTION_MISSING" in codes


def test_persist_get_fields_and_tariff_round_trip(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    analysis = parsed_analysis()
    persisted = client.post(
        "/v1/bills/persist", json=analysis.model_dump(mode="json")
    )
    assert persisted.status_code == 200
    bill_id = analysis.bill.bill_id
    loaded = client.get(f"/v1/bills/{bill_id}")
    assert loaded.status_code == 200
    assert loaded.json()["consumption_kwh"] == 1000
    fields = client.get(f"/v1/bills/{bill_id}/fields")
    assert fields.status_code == 200
    assert any(
        item["field_name"] == "consumption_kwh"
        for item in fields.json()["fields"]
    )
    tariff = client.get(f"/v1/bills/{bill_id}/tariff")
    assert tariff.status_code == 200
    assert tariff.json()["tariff_unknown"] is True
    assert tariff.json()["effective_blended_cost_per_kwh"] == 2000.0
    assert tariff.json()["currency"] == "IRR"


def test_duplicate_persist_returns_conflict(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    analysis = make_analysis()
    payload = analysis.model_dump(mode="json")
    assert client.post("/v1/bills/persist", json=payload).status_code == 200
    duplicate = client.post("/v1/bills/persist", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "DUPLICATE_BILL"


def test_history_and_persisted_summary_endpoints(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)
    bills = [
        make_bill(month=1, kwh=1000, bill_id="bill.jan"),
        make_bill(month=2, kwh=1100, bill_id="bill.feb"),
    ]
    history = client.post(
        "/v1/consumption/history",
        json={"bills": [bill.model_dump(mode="json") for bill in bills]},
    )
    assert history.status_code == 200
    assert len(history.json()["entries"]) == 2
    for index, bill in enumerate(bills):
        analysis = make_analysis(
            bill=bill,
            extraction=make_extraction(f"document {index}"),
        )
        response = client.post(
            "/v1/bills/persist",
            json=analysis.model_dump(mode="json"),
        )
        assert response.status_code == 200
    summary = client.get(
        "/v1/consumption/summary",
        params={"account_key": "acct.fixture"},
    )
    assert summary.status_code == 200
    assert summary.json()["bill_count"] == 2
    assert summary.json()["total_kwh"] == 2100
