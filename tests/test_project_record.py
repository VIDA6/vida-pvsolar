"""Versioned project facts, conversation ownership, and file access.

These cases use the local panel database. They do not call a live model or a
live web search.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.panel.db import reset_ready_cache

HEADER = {"X-VIDA-Panel": "1"}


def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDA_PANEL_DB_PATH", str(tmp_path / "panel.sqlite3"))
    monkeypatch.setenv("VIDA_PANEL_SECRET", "test-secret-value")
    monkeypatch.setenv("VIDA_PANEL_DEV_OUTBOX", "true")
    monkeypatch.setenv("VIDA_PANEL_OUTBOX_DIR", str(tmp_path / "outbox"))
    monkeypatch.setenv("VIDA_ENVIRONMENT", "development")
    monkeypatch.setenv("VIDA_PANEL_ADMIN_EMAILS", "engineer@example.com")
    monkeypatch.delenv("VIDA_AI_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    reset_ready_cache()


def _login(client: TestClient, tmp_path: Path, email: str) -> dict:
    assert client.post("/panel/api/auth/email/request", json={"email": email}, headers=HEADER).status_code == 202
    code = (tmp_path / "outbox" / f"{email}.txt").read_text(encoding="utf-8").strip()
    verified = client.post(
        "/panel/api/auth/email/verify",
        json={"email": email, "code": code},
        headers=HEADER,
    )
    assert verified.status_code == 200, verified.text
    return {**HEADER, "X-CSRF-Token": verified.json()["csrf_token"]}


def _fact(record: dict, section: str, key: str) -> dict:
    found = [item for item in record["facts"] if item["section"] == section and item["key"] == key]
    assert len(found) == 1
    return found[0]


def test_roof_and_ground_records_keep_history_and_ownership(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    client = TestClient(app)
    headers = _login(client, tmp_path, "engineer@example.com")

    roof_chat = client.post("/panel/api/conversations", json={"title": "بام خانه"}, headers=headers)
    assert roof_chat.status_code == 200, roof_chat.text
    imported = client.post(
        "/panel/api/solarsanj/stage3",
        json={
            "conversation_id": roof_chat.json()["id"],
            "data_version": "2025-STEP3-V2",
            "summary": {"totalWh": 80000, "peakW": 5000, "hourlyProfile": [0] * 96},
            "items": [{"device": "پمپ", "watts": 1500, "count": 1}],
        },
        headers=headers,
    )
    assert imported.status_code == 200, imported.text
    project_id = imported.json()["project_id"]
    record = client.get(f"/panel/api/projects/{project_id}/record", headers=headers)
    assert record.status_code == 200, record.text
    energy = _fact(record.json(), "loads", "required_daily_energy_kwh")
    peak = _fact(record.json(), "loads", "peak_load_kw")
    assert energy["value"] == 80
    assert energy["unit"] == "kWh/day"
    assert energy["source"] == "solarsanj"
    assert peak["unit"] == "kW"
    assert peak["value"] == 5
    solarsanj_revision = record.json()["revision"]

    mount = client.put(
        f"/panel/api/projects/{project_id}/record",
        json={"facts": [{"section": "system", "key": "mount", "value": "roof"}]},
        headers=headers,
    )
    assert mount.status_code == 200, mount.text
    assert _fact(mount.json(), "system", "mount")["value"] == "roof"

    locked = client.put(
        f"/panel/api/projects/{project_id}/record",
        json={"facts": [{"section": "loads", "key": "peak_load_kw", "value": 9}]},
        headers=headers,
    )
    assert locked.status_code == 409
    assert locked.json()["code"] == "RECORD_SOLARSANJ_LOCKED"
    stored = client.get(f"/panel/api/projects/{project_id}", headers=headers).json()
    assert stored["external_snapshot"]["mapped_inputs"]["system_sizing"]["peak_load_kw"] == 5

    asked = client.post(
        "/panel/api/chat",
        json={
            "content": "همین پروژه را حساب کن",
            "conversation_id": roof_chat.json()["id"],
            "language": "fa",
            "client_turn_id": "record-roof-calc1",
        },
        headers=headers,
    )
    assert asked.status_code == 200, asked.text
    body = asked.json()["orchestration"]
    assert body["mode"] == "engineering_result"
    assert body["collected_inputs"]["required_daily_energy_kwh"] == 80
    assert body["collected_inputs"]["peak_load_kw"] == 5
    analysis_id = body["analysis"]["id"]
    saved = client.get(f"/panel/api/analyses/{analysis_id}", headers=headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["needs_recalculation"] is False

    replaced = client.put(
        f"/panel/api/projects/{project_id}/record",
        json={
            "replace_solarsanj": True,
            "facts": [{"section": "loads", "key": "peak_load_kw", "value": 9}],
        },
        headers=headers,
    )
    assert replaced.status_code == 200, replaced.text
    assert _fact(replaced.json(), "loads", "peak_load_kw")["source"] == "user"
    after = client.get(f"/panel/api/analyses/{analysis_id}", headers=headers).json()
    assert after["needs_recalculation"] is True
    assert after["inputs"]["peak_load_kw"] == 5
    assert "نیازمند محاسبهٔ مجدد" in after["report_markdown"]
    assert client.get(f"/panel/api/projects/{project_id}", headers=headers).json()["external_snapshot"]["mapped_inputs"]["system_sizing"]["peak_load_kw"] == 5

    restored = client.post(
        f"/panel/api/projects/{project_id}/record/restore",
        json={"revision": solarsanj_revision},
        headers=headers,
    )
    assert restored.status_code == 200, restored.text
    assert restored.json()["history_count"] >= 4
    assert _fact(restored.json(), "loads", "peak_load_kw")["value"] == 5
    assert client.get(f"/panel/api/analyses/{analysis_id}", headers=headers).json()["needs_recalculation"] is False
    connection = sqlite3.connect(tmp_path / "panel.sqlite3")
    try:
        versions = connection.execute(
            "SELECT COUNT(*) FROM project_record_revisions WHERE project_id = ?",
            (project_id,),
        ).fetchone()[0]
    finally:
        connection.close()
    assert versions == restored.json()["history_count"]

    ground = client.post("/panel/api/projects", json={"name": "زمین"}, headers=headers)
    assert ground.status_code == 200, ground.text
    ground_id = ground.json()["id"]
    written = client.put(
        f"/panel/api/projects/{ground_id}/record",
        json={
            "facts": [
                {"section": "system", "key": "mount", "value": "ground"},
                {"section": "loads", "key": "peak_load_kw", "value": 4},
                {"section": "loads", "key": "required_daily_energy_kwh", "value": 30},
            ]
        },
        headers=headers,
    )
    assert written.status_code == 200, written.text
    ground_chat = client.post(
        "/panel/api/conversations",
        json={"title": "زمین", "project_id": ground_id},
        headers=headers,
    )
    calculated = client.post(
        "/panel/api/chat",
        json={
            "content": "همین پروژه را حساب کن",
            "conversation_id": ground_chat.json()["id"],
            "language": "fa",
            "client_turn_id": "record-ground-calc",
        },
        headers=headers,
    )
    assert calculated.status_code == 200, calculated.text
    assert calculated.json()["orchestration"]["collected_inputs"]["peak_load_kw"] == 4
    assert calculated.json()["orchestration"]["collected_inputs"]["required_daily_energy_kwh"] == 30

    cable = client.post(
        "/panel/api/engineering/run",
        json={
            "tool": "cable_calculation",
            "project_id": ground_id,
            "conversation_id": ground_chat.json()["id"],
            "inputs": {
                "cable_id": "dc-home",
                "one_way_length_m": 25,
                "section_mm2": 6,
                "resistivity_ohm_mm2_per_m": 0.0172,
                "resistance_temperature_coefficient_per_c": 0.00393,
                "conductor_temperature_c": 30,
                "reference_temperature_c": 20,
                "current_a": 10,
                "voltage_v": 400,
                "circuit": "DC_TWO_WIRE",
                "source": "caller-supplied",
            },
        },
        headers=headers,
    )
    assert cable.status_code == 200, cable.text
    checks = {item["category"]: item["status"] for item in cable.json()["result"]["checks"]}
    assert checks["ampacity"] == "NOT_CHECKED"
    assert checks["construction_approval"] == "NOT_CHECKED"
    assert "protection are not verified" in " ".join(cable.json()["result"]["limitations"])

    stranger = TestClient(app)
    other = _login(stranger, tmp_path, "other@example.com")
    hidden = stranger.get(f"/panel/api/projects/{project_id}/record", headers=other)
    assert hidden.status_code == 404

    renamed = client.patch(
        f"/panel/api/conversations/{roof_chat.json()['id']}",
        json={"title": "گفتگوی بام"},
        headers=headers,
    )
    assert renamed.status_code == 200, renamed.text
    found = client.get("/panel/api/conversations", params={"q": "بام"}, headers=headers)
    assert roof_chat.json()["id"] in {item["id"] for item in found.json()["conversations"]}
    missing = client.get("/panel/api/conversations", params={"q": "وجود ندارد"}, headers=headers)
    assert roof_chat.json()["id"] not in {item["id"] for item in missing.json()["conversations"]}

    removed = client.delete(f"/panel/api/conversations/{roof_chat.json()['id']}", headers=headers)
    assert removed.status_code == 200, removed.text
    assert removed.json()["project_retained"] == project_id
    assert removed.json()["analyses_retained"] >= 1
    assert client.get(f"/panel/api/projects/{project_id}", headers=headers).status_code == 200
    assert client.get(f"/panel/api/analyses/{analysis_id}", headers=headers).status_code == 200
    assert client.get(f"/panel/api/conversations/{roof_chat.json()['id']}", headers=headers).status_code == 404


def test_file_download_is_owner_only(tmp_path, monkeypatch):
    _env(tmp_path, monkeypatch)
    client = TestClient(app)
    headers = _login(client, tmp_path, "engineer@example.com")
    uploaded = client.post(
        "/panel/api/files",
        headers=headers,
        files={"file": ("loads.csv", "name,power_kW\npump,1.5\n".encode(), "text/csv")},
    )
    assert uploaded.status_code == 200, uploaded.text
    file_id = uploaded.json()["id"]
    downloaded = client.get(f"/panel/api/files/{file_id}", headers=headers)
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"name,power_kW")
    stranger = TestClient(app)
    other = _login(stranger, tmp_path, "other@example.com")
    assert stranger.get(f"/panel/api/files/{file_id}", headers=other).status_code == 404
    assert client.delete(f"/panel/api/files/{file_id}", headers=headers).status_code == 200
    assert client.get(f"/panel/api/files/{file_id}", headers=headers).status_code == 404
