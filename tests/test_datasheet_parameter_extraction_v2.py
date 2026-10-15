from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.datasheets import DatasheetDocument, DocumentTextBundle
from app.platform.equipment import EquipmentProvenance, PVModuleCatalogRecord
from app.services.datasheet_parameters import RegexDatasheetParameterExtractor
from app.services.datasheet_pipeline import build_structured_extraction


def _doc(
    equipment_type: str,
    *,
    manufacturer: str = "Demo",
    model: str = "X-1",
) -> DatasheetDocument:
    return DatasheetDocument(
        document_id=f"doc.{equipment_type.lower()}",
        equipment_type=equipment_type,
        manufacturer=manufacturer,
        model=model,
        source_type="MANUFACTURER_DATASHEET",
        source_reference="https://manufacturer.example/datasheet.pdf",
        sha256="a" * 64,
        downloaded_at=datetime(2026, 10, 5, tzinfo=timezone.utc),
        page_count=1,
        pages=["placeholder"],
    )


def _bundle(text: str, *, ocr: bool = False) -> DocumentTextBundle:
    return DocumentTextBundle(
        pages=[text],
        tables=[],
        native_text_used=not ocr,
        table_parser_used=False,
        ocr_used=ocr,
        text_method="OCR_FALLBACK" if ocr else "NATIVE_TEXT",
    )


def _params(result):
    return {parameter.parameter_name: parameter for parameter in result.parameters}


def test_pv_module_supported_parameter_extraction_with_raw_provenance():
    text = """
    Demo X-1
    Maximum Power at STC: 620 W
    Open Circuit Voltage: 50.2 V
    Maximum Power Voltage: 42.1 V
    Short Circuit Current: 15.4 A
    Maximum Power Current: 14.73 A
    Module Efficiency: 22.4 %
    Temperature Coefficient of Pmax: -0.29 %/C
    Temperature Coefficient of Voc: -0.24 %/C
    Temperature Coefficient of Vmp: -0.31 %/C
    Temperature Coefficient of Isc: 0.045 %/C
    Maximum System Voltage: 1500 V
    Maximum Series Fuse Rating: 30 A
    Module Dimensions (L x W x H): 2384 x 1303 x 35 mm
    Module Weight: 33.5 kg
    """
    result = build_structured_extraction(
        _doc("PV_MODULE"),
        _bundle(text),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    params = _params(result)
    assert result.status == "EXTRACTED"
    assert result.conflicts == {}
    assert params["pmax_w"].value == pytest.approx(620)
    assert params["voc_v"].value == pytest.approx(50.2)
    assert params["vmp_v"].value == pytest.approx(42.1)
    assert params["isc_a"].value == pytest.approx(15.4)
    assert params["imp_a"].value == pytest.approx(14.73)
    assert params["efficiency_fraction"].value == pytest.approx(0.224)
    assert params["pmax_temp_coeff_per_c"].value == pytest.approx(-0.0029)
    assert params["voc_temp_coeff_per_c"].value == pytest.approx(-0.0024)
    assert params["vmp_temp_coeff_per_c"].value == pytest.approx(-0.0031)
    assert params["isc_temp_coeff_per_c"].value == pytest.approx(0.00045)
    assert params["max_system_voltage_v"].value == pytest.approx(1500)
    assert params["max_fuse_a"].value == pytest.approx(30)
    assert params["height_m"].value == pytest.approx(2.384)
    assert params["width_m"].value == pytest.approx(1.303)
    assert params["thickness_m"].value == pytest.approx(0.035)
    assert params["weight_kg"].value == pytest.approx(33.5)
    assert params["pmax_w"].page == 1
    assert params["pmax_w"].raw_label.lower().startswith("maximum power")
    assert params["pmax_w"].raw_value == "620 W"
    assert params["pmax_w"].extraction_method == "NATIVE_TEXT_REGEX_V1"
    assert params["pmax_w"].confidence == "MEDIUM"


def test_inverter_supported_parameter_extraction_and_mppt_range():
    text = """
    Demo X-1
    Rated AC Output Power: 100 kW
    Maximum DC Input Voltage: 1100 V
    Startup Voltage: 200 V
    MPPT Voltage Range: 200 - 1000 V
    Number of MPPT Trackers: 10
    Maximum Input Current per MPPT: 30 A
    Maximum Short-Circuit Current per MPPT: 40 A
    Rated AC Output Voltage: 400 V
    Grid Frequency: 50 Hz
    Maximum Efficiency: 98.5 %
    Euro Efficiency: 97.8 %
    Dimensions (W x H x D): 720 x 950 x 360 mm
    Inverter Weight: 82 kg
    """
    result = build_structured_extraction(
        _doc("INVERTER"),
        _bundle(text),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    params = _params(result)
    assert result.status == "EXTRACTED"
    assert params["rated_ac_power_kw"].value == pytest.approx(100)
    assert params["max_dc_voltage_v"].value == pytest.approx(1100)
    assert params["startup_voltage_v"].value == pytest.approx(200)
    assert params["mppt_min_voltage_v"].value == pytest.approx(200)
    assert params["mppt_max_voltage_v"].value == pytest.approx(1000)
    assert params["mppt_count"].value == 10
    assert params["max_current_per_mppt_a"].value == pytest.approx(30)
    assert params["max_isc_per_mppt_a"].value == pytest.approx(40)
    assert params["ac_voltage_v"].value == pytest.approx(400)
    assert params["frequency_hz"].value == pytest.approx(50)
    assert params["efficiency_fraction"].value == pytest.approx(0.985)
    assert params["euro_efficiency_fraction"].value == pytest.approx(0.978)
    assert params["width_m"].value == pytest.approx(0.720)
    assert params["height_m"].value == pytest.approx(0.950)
    assert params["depth_m"].value == pytest.approx(0.360)
    assert params["weight_kg"].value == pytest.approx(82)


def test_battery_supported_parameter_extraction_preserves_unknowns_by_absence():
    text = """
    Demo X-1
    Minimum Battery Voltage: 44 V
    Nominal Battery Voltage: 51.2 V
    Maximum Battery Voltage: 58.4 V
    Nominal Capacity: 100 Ah
    Nominal Energy: 5120 Wh
    Usable Energy: 4.61 kWh
    Continuous Discharge Power: 5 kW
    Peak Discharge Power: 7 kW
    Maximum Charge Current: 80 A
    Maximum Discharge Current: 100 A
    Maximum Charge Power: 4 kW
    Depth of Discharge: 90 %
    SOC Range: 10 - 100 %
    Round-Trip Efficiency: 95 %
    Cycle Life: 6000 cycles
    Maximum Modules in Series: 4
    Maximum Parallel Strings: 8
    Dimensions (W x H x D): 440 x 420 x 160 mm
    Battery Weight: 48 kg
    """
    result = build_structured_extraction(
        _doc("BATTERY"),
        _bundle(text),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    params = _params(result)
    assert result.status == "EXTRACTED"
    assert params["vmin_v"].value == pytest.approx(44)
    assert params["vnom_v"].value == pytest.approx(51.2)
    assert params["vmax_v"].value == pytest.approx(58.4)
    assert params["capacity_ah"].value == pytest.approx(100)
    assert params["nominal_energy_kwh"].value == pytest.approx(5.12)
    assert params["usable_energy_kwh"].value == pytest.approx(4.61)
    assert params["continuous_power_kw"].value == pytest.approx(5)
    assert params["peak_power_kw"].value == pytest.approx(7)
    assert params["charge_current_max_a"].value == pytest.approx(80)
    assert params["discharge_current_max_a"].value == pytest.approx(100)
    assert params["charge_power_max_kw"].value == pytest.approx(4)
    assert params["dod_fraction"].value == pytest.approx(0.90)
    assert params["soc_min_fraction"].value == pytest.approx(0.10)
    assert params["soc_max_fraction"].value == pytest.approx(1.00)
    assert params["round_trip_efficiency"].value == pytest.approx(0.95)
    assert params["cycle_life"].value == 6000
    assert params["series_limit"].value == 4
    assert params["parallel_limit"].value == 8
    assert params["width_m"].value == pytest.approx(0.44)
    assert params["height_m"].value == pytest.approx(0.42)
    assert params["depth_m"].value == pytest.approx(0.16)
    assert params["weight_kg"].value == pytest.approx(48)
    assert "bms" not in params


def test_ocr_parameter_extraction_is_lower_confidence_and_explicit_method():
    result = build_structured_extraction(
        _doc("PV_MODULE"),
        _bundle("Demo X-1 Pmax: 620 W Voc: 50 V Vmp: 42 V Isc: 15 A Imp: 14 A", ocr=True),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    params = _params(result)
    assert params["pmax_w"].extraction_method == "OCR_V1"
    assert params["pmax_w"].confidence == "LOW"
    assert any("OCR-derived" in warning for warning in result.warnings)


def test_multiple_extracted_values_create_conflict_without_overwrite():
    result = build_structured_extraction(
        _doc("PV_MODULE"),
        _bundle(
            "Demo X-1 Maximum Power at STC: 620 W\n"
            "Maximum Power at STC: 625 W\n"
            "Voc: 50 V Vmp: 42 V Isc: 15 A Imp: 14 A"
        ),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    pmax = [p for p in result.parameters if p.parameter_name == "pmax_w"]
    assert [p.value for p in pmax] == [620.0, 625.0]
    assert all(p.verification_status == "CONFLICTING" for p in pmax)
    assert "pmax_w" in result.conflicts
    assert "MULTIPLE_EXTRACTED_VALUES" in result.conflicts["pmax_w"][0]
    assert result.status == "UNVERIFIED_MODEL_SPEC"


def test_schema_bound_violation_is_preserved_as_conflicting_observation():
    result = build_structured_extraction(
        _doc("PV_MODULE"),
        _bundle(
            "Demo X-1 Pmax: 620 W Voc: 50 V Vmp: 42 V Isc: 15 A Imp: 14 A "
            "Module Efficiency: 120 %"
        ),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
    )
    efficiency = _params(result)["efficiency_fraction"]
    assert efficiency.value == pytest.approx(1.2)
    assert efficiency.verification_status == "CONFLICTING"
    assert "SCHEMA_BOUND_VIOLATION" in result.conflicts["efficiency_fraction"][0]


def test_catalog_conflict_is_recorded_and_neither_value_is_overwritten():
    source = EquipmentProvenance(
        source_id="catalog.src",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="catalog.pdf",
    )
    catalog = PVModuleCatalogRecord(
        catalog_id="pv.demo.x1",
        revision=1,
        manufacturer="Demo",
        model="X-1",
        sources=[source],
        pmax_w=615,
        voc_v=50,
        vmp_v=42,
        isc_a=15,
        imp_a=14,
    )
    result = build_structured_extraction(
        _doc("PV_MODULE"),
        _bundle("Demo X-1 Pmax: 620 W Voc: 50 V Vmp: 42 V Isc: 15 A Imp: 14 A"),
        RegexDatasheetParameterExtractor(),
        parser_version="regex-v2",
        catalog_record=catalog,
    )
    pmax = _params(result)["pmax_w"]
    assert pmax.value == pytest.approx(620)
    assert catalog.pmax_w == pytest.approx(615)
    assert pmax.verification_status == "CONFLICTING"
    assert "CATALOG_VALUE_CONFLICT" in result.conflicts["pmax_w"][0]
    assert result.status == "UNVERIFIED_MODEL_SPEC"


def test_catalog_identity_mismatch_is_rejected_before_value_comparison():
    source = EquipmentProvenance(
        source_id="catalog.src",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="catalog.pdf",
    )
    catalog = PVModuleCatalogRecord(
        catalog_id="pv.other",
        revision=1,
        manufacturer="Other",
        model="X-1",
        sources=[source],
    )
    with pytest.raises(ValueError, match="manufacturer"):
        build_structured_extraction(
            _doc("PV_MODULE"),
            _bundle("Demo X-1 Pmax: 620 W"),
            RegexDatasheetParameterExtractor(),
            parser_version="regex-v2",
            catalog_record=catalog,
        )
