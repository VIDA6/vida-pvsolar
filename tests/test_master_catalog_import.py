from __future__ import annotations

import json

from openpyxl import Workbook

from app.services.master_catalog_import import (
    import_preview,
    map_row,
    read_source_rows,
)


def test_csv_json_and_mapping(tmp_path):
    csv_path = tmp_path / "modules.csv"
    csv_path.write_text(
        "manufacturer,model,pmax\nJinkoSolar,JKM620,620\n",
        encoding="utf-8",
    )
    rows = read_source_rows(csv_path)
    assert rows[0]["manufacturer"] == "JinkoSolar"

    payload = map_row(
        rows[0],
        {
            "manufacturer": "manufacturer",
            "model": "model",
            "pmax": "pmax_w",
        },
        required_fields=("manufacturer", "model"),
    )
    assert payload == {
        "manufacturer": "JinkoSolar",
        "model": "JKM620",
        "pmax_w": "620",
    }

    json_path = tmp_path / "battery.json"
    json_path.write_text(
        json.dumps({"records": [{"manufacturer": "BYD", "model": "HVM 11.0"}]}),
        encoding="utf-8",
    )
    json_rows = read_source_rows(json_path)
    assert json_rows == [{"manufacturer": "BYD", "model": "HVM 11.0"}]
def test_excel_import(tmp_path):
    path = tmp_path / "catalog.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["manufacturer", "model", "power_kw"])
    ws.append(["Sungrow", "SG50CX-P2", 50])
    wb.save(path)

    rows = read_source_rows(path, sheet_name="Data")
    assert rows[0]["manufacturer"] == "Sungrow"
    assert rows[0]["model"] == "SG50CX-P2"
    assert rows[0]["power_kw"] == 50


def test_pan_and_ond_are_read_without_guessing_units(tmp_path):
    pan = tmp_path / "module.PAN"
    pan.write_text(
        "[PVObject]\nManufacturer=LONGi\nModel=LR7-Test\nPnom=620\n",
        encoding="utf-8",
    )
    rows = read_source_rows(pan)
    assert len(rows) == 1
    assert rows[0]["Manufacturer"] == "LONGi"
    assert rows[0]["Model"] == "LR7-Test"
    assert rows[0]["Pnom"] == "620"

    ond = tmp_path / "inverter.OND"
    ond.write_text(
        "Manufacturer=Sungrow\nModel=SG50CX-P2\nPnom=50\n",
        encoding="utf-8",
    )
    rows = read_source_rows(ond)
    assert rows[0]["Manufacturer"] == "Sungrow"
    assert rows[0]["Model"] == "SG50CX-P2"
def test_unknown_values_stay_missing(tmp_path):
    path = tmp_path / "loads.csv"
    path.write_text(
        "device,rated_power,voltage\nPump,N/A,\n",
        encoding="utf-8",
    )
    rows = read_source_rows(path)
    assert rows[0]["rated_power"] is None
    assert rows[0]["voltage"] is None

    mapped = map_row(
        rows[0],
        {
            "device": "device_name",
            "rated_power": "rated_power_w",
            "voltage": "voltage_v",
        },
        required_fields=("device_name",),
    )
    assert mapped == {"device_name": "Pump"}


def test_import_preview_is_read_only(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text(
        "manufacturer,model\nDeye,SUN-12K\n",
        encoding="utf-8",
    )
    result = import_preview(
        path,
        {"manufacturer": "manufacturer", "model": "model"},
        required_fields=("manufacturer", "model"),
    )
    assert result["record_count"] == 1
    assert result["records"][0]["manufacturer"] == "Deye"
    assert "no catalog/database mutation" in result["note"].lower()
