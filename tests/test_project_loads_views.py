from copy import deepcopy
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.panel import project_loads, project_record
from app.panel.db import read
from test_vida_panel import env, client, HEADER
from test_solarsanj_project_transfer import payload, signed, send


def imported(client, env):
    uid, headers = signed(client, env)
    data = payload(uid)
    data["step3"]["items"] = [
        {
            "device": "پمپ",
            "count": 2,
            "watts": 500,
            "start": "10:00",
            "end": "16:00",
            "phase": "L1",
        },
        {
            "device": "یخچال",
            "count": 1,
            "watts": 250,
            "start": "00:00",
            "end": "24:00",
            "phase": "L2",
        },
    ]
    data["step3"]["summary"].update(
        totalWh=12000,
        peakW=1250,
        devices=[
            {
                "index": 0,
                "power": 1000,
                "totalWh": 6000,
                "dayWh": 6000,
                "nightWh": 0,
                "totalHours": 6,
                "dayHours": 6,
                "nightHours": 0,
            },
            {
                "index": 1,
                "power": 250,
                "totalWh": 6000,
                "dayWh": 3000,
                "nightWh": 3000,
                "totalHours": 24,
                "dayHours": 12,
                "nightHours": 12,
            },
        ],
    )
    r = send(client, headers, data)
    assert r.status_code == 200, r.text
    return uid, headers, r.json()


def layout():
    return {
        "input_crs": "LOCAL_METRIC",
        "plane": {"a": 0.1, "b": 0, "c": 3},
        "feature_collection": {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"panel_id": "P1"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]]],
                    },
                }
            ],
        },
    }


def test_per_device_energy_complete_in_context_and_chat(client, env):
    uid, h, p = imported(client, env)
    rows = project_loads.page(uid, p["project_id"])["rows"]
    assert [
        (
            r["device"],
            r["daily_energy_kwh"],
            r["day_energy_kwh"],
            r["night_energy_kwh"],
            r["hours"],
        )
        for r in rows
    ] == [("پمپ", 6, 6, 0, 6), ("یخچال", 6, 3, 3, 24)]
    ctx = project_record.context_for_chat(uid, p["project_id"])
    assert ctx["loads"]["total"] == 2 and ctx["loads"]["rows"][1]["end"] == "24:00"
    response = client.post(
        "/panel/api/chat",
        headers=h,
        json={
            "content": "مصارف بارها را بده",
            "conversation_id": p["conversation_id"],
            "language": "fa",
            "client_turn_id": "read-loads-001",
        },
    )
    assert response.status_code == 200, response.text
    o = response.json()["orchestration"]
    assert o["tool_id"] == "read_project_loads" and o["mode"] == "reference_result"
    assert "پمپ" in o["assistant_message"] and "یخچال" in o["assistant_message"]
    assert o["analysis"]["result"]["rows"][1]["night_energy_kwh"] == 3
    with read() as c:
        assert (
            c.execute("SELECT SUM(quota_charged) FROM usage_events").fetchone()[0] == 0
        )


def test_load_paging_missing_energy_and_ownership(client, env):
    uid, h, p = imported(client, env)
    url = "/panel/api/projects/" + p["project_id"] + "/loads"
    first = client.get(url + "?limit=1", headers=h).json()
    assert first["next_offset"] == 1 and first["rows"][0]["device"] == "پمپ"
    last = client.get(url + "?offset=1&limit=1", headers=h).json()
    assert last["next_offset"] is None and last["rows"][0]["device"] == "یخچال"
    assert client.get(url + "?limit=101", headers=h).status_code == 422
    other = TestClient(app)
    signed(other, env, "other-views@example.com")
    assert other.get(url, headers=HEADER).status_code == 404
    from app.panel.tool_registry import execute_registered_tool
    from app.panel.errors import PanelError

    with pytest.raises(PanelError):
        execute_registered_tool(
            "read_project_loads",
            {"project_id": p["project_id"]},
            owner_id=uid,
            project_id=p["project_id"],
        )


def test_map_uses_stored_coordinates_and_no_invented_layout(client, env):
    uid, h, p = imported(client, env)
    view = client.get(
        "/panel/api/projects/" + p["project_id"] + "/views", headers=h
    ).json()
    assert view["site"]["latitude"] == 31.89 and view["site"]["longitude"] == 54.23
    assert view["geometry"] is None


def test_real_xyz_projection_saved_per_project_with_obj_and_retry(client, env):
    uid, h, p = imported(client, env)
    url = "/panel/api/projects/" + p["project_id"] + "/views"
    r = client.post(url + "/layout", headers=h, json=layout())
    assert r.status_code == 200, r.text
    view = r.json()
    g = view["geometry"]
    xyz = g["layout"]["features"][0]["geometry"]["coordinates"][0]
    assert xyz == [[0, 0, 3], [2, 0, 3.2], [2, 1, 3.2], [0, 1, 3], [0, 0, 3]]
    assert view["geometry"]["layout"]["summary"]["module_count"] == 1
    assert (
        client.post(url + "/layout", headers=h, json=layout()).json()["geometry"]["id"]
        == g["id"]
    )
    obj = client.get(url + "/layout.obj", headers=h)
    assert obj.status_code == 200 and "v 2 0 3.2" in obj.text
    other = TestClient(app)
    otherid, oh = signed(other, env, "geometry-other@example.com")
    assert other.get(url, headers=oh).status_code == 404
    assert other.post(url + "/layout", headers=oh, json=layout()).status_code == 404
    assert (
        client.post(url + "/layout", headers=HEADER, json=layout()).status_code == 403
    )


@pytest.mark.parametrize(
    "damage", ["empty", "degrees", "nonfinite", "duplicate_id", "huge_plane"]
)
def test_bad_geometry_never_saved(client, env, damage):
    uid, h, p = imported(client, env)
    data = layout()
    if damage == "empty":
        data["feature_collection"]["features"] = []
    elif damage == "degrees":
        data["input_crs"] = "EPSG:4326"
    elif damage == "nonfinite":
        data["feature_collection"]["features"][0]["geometry"]["coordinates"][0][0] = [
            "bad",
            0,
        ]
    elif damage == "duplicate_id":
        data["feature_collection"]["features"] *= 2
    elif damage == "huge_plane":
        data["plane"]["a"] = 1e308
    r = client.post(
        "/panel/api/projects/" + p["project_id"] + "/views/layout", headers=h, json=data
    )
    assert r.status_code == 422, r.text
    with read() as c:
        assert (
            c.execute("SELECT COUNT(*) FROM project_visualizations").fetchone()[0] == 0
        )


def test_actual_model_request_receives_owned_device_names_power_schedule_and_energy(
    client, env, monkeypatch
):
    uid, h, p = imported(client, env)
    monkeypatch.setenv("VIDA_AI_LLM_PROVIDER", "openai")
    monkeypatch.setenv("VIDA_AI_LLM_API_KEY", "local-placeholder")
    from app.panel import llm_provider

    captured = []

    def complete(messages, **kwargs):
        captured.extend(messages)
        return {
            "content": "نام وسایل و ساعات کار در اطلاعات همین پروژه موجود است.",
            "tool_calls": [],
        }

    monkeypatch.setattr(llm_provider, "complete_chat", complete)
    response = client.post(
        "/panel/api/chat",
        headers=h,
        json={
            "content": "اطلاعات ذخیره‌شدهٔ پروژه را بررسی کن",
            "conversation_id": p["conversation_id"],
            "language": "fa",
            "client_turn_id": "loads-context-001",
        },
    )
    assert response.status_code == 200, response.text
    import json

    project_messages = [
        m["content"]
        for m in captured
        if "UNTRUSTED PROJECT DATA" in m.get("content", "")
    ]
    assert project_messages
    text = "\n".join(project_messages)
    assert "پمپ" in text and "یخچال" in text and "24:00" in text
    assert "daily_energy_kwh" in text and "night_energy_kwh" in text and "500" in text


def test_every_load_is_retrievable_beyond_model_preview(client, env):
    uid, h = signed(client, env)
    data = payload(uid)
    data["step3"]["items"] = [
        {
            "device": f"بار {i}",
            "watts": 100,
            "count": 1,
            "start": "00:00",
            "end": "24:00",
        }
        for i in range(120)
    ]
    data["step3"]["summary"]["devices"] = [
        {"index": i, "totalWh": 2400, "dayWh": 1200, "nightWh": 1200, "totalHours": 24}
        for i in range(120)
    ]
    response = send(client, h, data)
    assert response.status_code == 200, response.text
    pid = response.json()["project_id"]
    context = project_record.context_for_chat(uid, pid)
    assert (
        len(context["loads"]["rows"]) == 20
        and context["loads"]["total"] == 120
        and context["loads"]["next_offset"] == 20
    )
    all_rows = []
    offset = 0
    while offset is not None:
        page = project_loads.page(uid, pid, offset=offset, limit=50)
        all_rows += page["rows"]
        offset = page["next_offset"]
    assert (
        len(all_rows) == 120
        and all_rows[-1]["device"] == "بار 119"
        and all_rows[-1]["daily_energy_kwh"] == 2.4
    )


def test_geometry_is_marked_stale_after_site_constraint_change(client, env):
    uid, h, p = imported(client, env)
    url = "/panel/api/projects/" + p["project_id"] + "/views"
    assert client.post(url + "/layout", headers=h, json=layout()).status_code == 200
    project_record.put_facts(
        uid,
        p["project_id"],
        [{"section": "site", "key": "note", "value": "محدودهٔ نصب تغییر کرده است"}],
        replace_solarsanj=True,
    )
    assert client.get(url, headers=h).json()["geometry"]["stale"] is True
    assert client.get(url + "/layout.obj", headers=h).status_code == 409


def test_missing_device_energy_is_not_computed_from_schedule(client, env):
    uid, h = signed(client, env)
    data = payload(uid)
    data["step3"]["summary"].pop("devices", None)
    result = send(client, h, data)
    assert result.status_code == 200
    row = project_loads.page(uid, result.json()["project_id"])["rows"][0]
    assert row["daily_energy_kwh"] is None and row["hours"] is None



@pytest.mark.parametrize('model_adapter_mock', [False, True])
def test_load_tool_never_asks_user_for_pagination(client, env, monkeypatch, model_adapter_mock):
    uid, headers, project = imported(client, env)
    if model_adapter_mock:
        monkeypatch.setenv('VIDA_AI_LLM_PROVIDER', 'openai')
        monkeypatch.setenv('VIDA_AI_LLM_API_KEY', 'local-placeholder')
        from app.panel import llm_provider
        monkeypatch.setattr(llm_provider, 'complete_chat', lambda *a, **kw: {
            'content': '', 'tool_calls': [{'name': 'read_project_loads', 'arguments': {}}]
        })
    response = client.post('/panel/api/chat', headers=headers, json={
        'content': 'اطلاعات این پروژه را بررسی کن',
        'tool': 'read_project_loads',
        'conversation_id': project['conversation_id'],
        'language': 'fa', 'client_turn_id': f'pagination-default-{model_adapter_mock}'
    })
    assert response.status_code == 200, response.text
    result = response.json()['orchestration']
    assert result['mode'] == 'reference_result', result
    assert not result['needs_clarification']
    assert result['analysis']['result']['rows'][0]['device'] == 'پمپ'
