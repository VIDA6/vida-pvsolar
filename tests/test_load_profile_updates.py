from copy import deepcopy
import pytest
from app.panel import project_loads, project_record, load_profile
from app.panel.db import read, transaction
from app.panel.stage3_import import project_inputs_for
from app.panel.errors import PanelError
from test_vida_panel import env, client
from test_project_loads_views import imported


def edit(
    client,
    headers,
    project,
    text="ردیف ۱ را ۲ ساعت روز و ۲ ساعت شب در نظر بگیر",
    turn="load-edit-0001",
):
    return client.post(
        "/panel/api/chat",
        headers=headers,
        json={
            "content": text,
            "conversation_id": project["conversation_id"],
            "language": "fa",
            "client_turn_id": turn,
        },
    )


def test_chat_revision_updates_energy_context_and_invalidates_peak_without_rewriting_source(
    client, env
):
    uid, h, p = imported(client, env)
    before = client.get("/panel/api/projects/" + p["project_id"], headers=h).json()[
        "external_snapshot"
    ]
    r = edit(client, h, p)
    assert r.status_code == 200, r.text
    assert r.json()["orchestration"]["mode"] == "project_update"
    loads = project_loads.page(uid, p["project_id"])
    pump = loads["rows"][0]
    assert (pump["day_hours"], pump["night_hours"], pump["hours"]) == (2, 2, 4)
    assert (
        pump["day_energy_kwh"],
        pump["night_energy_kwh"],
        pump["daily_energy_kwh"],
    ) == (2, 2, 4)
    assert pump["start"] is None and pump["end"] is None
    assert loads["totals"]["daily_energy_kwh"] == 10
    mapped = project_inputs_for(uid, {"project_id": p["project_id"]})
    assert mapped["system_sizing"]["required_daily_energy_kwh"] == 10
    assert "peak_load_kw" not in mapped["system_sizing"]
    assert "peak_power_kw" not in mapped["bess_sizing"]
    assert "required_energy_kwh" not in mapped["bess_sizing"]
    context = project_record.context_for_chat(uid, p["project_id"])
    assert not any(f["key"] == "peak_load_kw" for f in context["facts"])
    assert context["loads"]["rows"][0]["hours"] == 4
    after = client.get("/panel/api/projects/" + p["project_id"], headers=h).json()[
        "external_snapshot"
    ]
    assert before == after
    revision = loads["revision"]
    replay = edit(client, h, p)
    assert replay.status_code == 200
    assert project_loads.page(uid, p["project_id"])["revision"] == revision


def test_revision_history_restores_original_profile_and_prior_analysis_is_stale(
    client, env
):
    uid, h, p = imported(client, env)
    old = project_record.get_record(uid, p["project_id"])["revision"]
    calculation = client.post(
        "/panel/api/chat",
        headers=h,
        json={
            "content": "باتری را محاسبه کن",
            "tool": "bess_sizing",
            "inputs": {"peak_power_kw": 1.25},
            "conversation_id": p["conversation_id"],
            "client_turn_id": "before-load-edit",
        },
    )
    assert calculation.status_code == 200, calculation.text
    aid = calculation.json()["orchestration"]["analysis"]["id"]
    assert edit(client, h, p).status_code == 200
    with read() as c:
        assert (
            c.execute("SELECT stale FROM analyses WHERE id=?", (aid,)).fetchone()[0]
            == 1
        )
    project_record.restore(uid, p["project_id"], old)
    assert project_loads.page(uid, p["project_id"])["rows"][0]["daily_energy_kwh"] == 6


@pytest.mark.parametrize("day,night", [(20, 10), (-1, 2), (float("nan"), 2), (True, 2)])
def test_invalid_hours_never_write_revision(client, env, day, night):
    uid, h, p = imported(client, env)
    loads = project_loads.page(uid, p["project_id"])
    change = {
        "row": 1,
        "day_hours": day,
        "night_hours": night,
        "revision": loads["revision"],
        "source_hash": loads["source_hash"],
    }
    with pytest.raises(PanelError):
        with transaction() as c:
            load_profile.save(c, uid, p["project_id"], change)
    assert (
        project_record.get_record(uid, p["project_id"])["revision"] == loads["revision"]
    )


def test_edits_are_explicit_and_not_extracted_from_quotes_or_questions():
    loads = {
        "rows": [{"row": 1, "device": "پمپ"}],
        "total": 1,
        "revision": 1,
        "source_hash": "a",
    }
    assert (
        load_profile.request(
            "اگر پمپ ۲ ساعت روز و ۲ ساعت شب کار کند چقدر می‌شود؟", loads
        )
        is None
    )
    assert load_profile.request("«پمپ ۲ ساعت روز و ۲ ساعت شب ثبت کن»", loads) is None
    assert load_profile.request("پمپ ۲ ساعت روز و ۲ ساعت شب ثبت کن", loads)["row"] == 1


def test_stale_revision_and_other_owner_cannot_edit(client, env):
    uid, h, p = imported(client, env)
    loads = project_loads.page(uid, p["project_id"])
    change = {
        "row": 1,
        "day_hours": 2,
        "night_hours": 2,
        "revision": loads["revision"] - 1,
        "source_hash": loads["source_hash"],
    }
    with pytest.raises(PanelError) as e:
        with transaction() as c:
            load_profile.save(c, uid, p["project_id"], change)
    assert e.value.status == 409
    with pytest.raises(PanelError) as e:
        with transaction() as c:
            load_profile.save(c, "other-user", p["project_id"], change)
    assert e.value.status == 404


def test_incomplete_bess_does_not_add_a_second_model_essay(client, env, monkeypatch):
    uid, h, p = imported(client, env)
    from app.panel import chat_service

    def unexpected(**kwargs):
        raise AssertionError(
            "Incomplete BESS must keep its authoritative short response"
        )

    monkeypatch.setattr(chat_service, "_hybrid_interpretation", unexpected)
    response = client.post(
        "/panel/api/chat",
        headers=h,
        json={
            "content": "اندازه‌گذاری باتری را انجام بده",
            "tool": "bess_sizing",
            "conversation_id": p["conversation_id"],
            "client_turn_id": "incomplete-bess-short",
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()["orchestration"]
    assert result["mode"] == "engineering_result"
    assert result["analysis"]["result"]["status"] == "NOT_CHECKED"
    assert result["assistant_message"].count("ظرفیت و تعداد باتری قابل تعیین نیست") == 1


def test_source_clock_duration_conflict_is_flagged_not_silently_recomputed(client, env):
    from test_solarsanj_project_transfer import payload, signed, send

    uid, h = signed(client, env)
    data = payload(uid)
    data["step3"]["items"] = [
        {
            "device": "ظرفشویی",
            "watts": 1200,
            "count": 1,
            "start": "23:00",
            "end": "01:00",
        }
    ]
    data["step3"]["summary"].update(
        totalWh=1200, devices=[{"index": 0, "totalHours": 1, "totalWh": 1200}]
    )
    response = send(client, h, data)
    assert response.status_code == 200, response.text
    p = response.json()
    loads = project_loads.page(uid, p["project_id"])
    assert loads["energy_needs_review"] and loads["inconsistent_schedule_rows"] == [1]
    assert loads["rows"][0]["daily_energy_kwh"] == 1.2
    inputs = project_inputs_for(uid, {"project_id": p["project_id"]})
    assert "required_daily_energy_kwh" not in inputs["system_sizing"]
