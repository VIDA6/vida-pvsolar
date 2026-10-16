from __future__ import annotations

from datetime import datetime, timezone

from app.platform.compatibility import (
    CatalogSelector,
    DesignConditions,
    InverterSelector,
    ModuleInverterCompatibilityRequest,
    ModuleSelector,
)
from app.platform.datasheets import ImportBatchSpec
from app.platform.equipment import EquipmentProvenance, PVModuleCatalogRecord
from app.platform.catalog_search import InverterSearchRequest, ModuleSearchRequest
from app.services import (
    catalog_search,
    compatibility_service,
    equipment_catalog,
    equipment_ingestion,
    pvsyst_catalog,
)


def write_pan(path, pmax=620):
    path.write_text(
        "\n".join([
            "Manufacturer=Vida Test Solar",
            "Model=PAN-620",
            f"PNom={pmax}",
            "Voc=50",
            "Vmp=42",
            "Isc=15",
            "Imp=14",
            "Width=1.13",
            "Height=2.28",
            "Depth=0.035",
            "Weight=32",
            "VMaxIEC=1500",
        ]),
        encoding="utf-8",
    )


def write_ond(path):
    path.write_text(
        "\n".join([
            "Manufacturer=Vida Test Inverter",
            "Model=OND-50",
            "PNomConv=50",
            "PMaxOUT=55",
            "PNomDC=60",
            "PMaxDC=75",
            "VMppMin=200",
            "VMPPMax=1000",
            "VAbsMax=1100",
            "INomAC=72",
            "NbInputs=4",
            "NbMPPT=2",
            "MonoTri=Tri",
        ]),
        encoding="utf-8",
    )
def ingest_plan(db, plan, batch_id):
    equipment_ingestion.register_dataset_source(
        db, plan["dataset_source"]
    )
    equipment_ingestion.start_import_batch(
        db,
        ImportBatchSpec(
            import_batch_id=batch_id,
            dataset_source_id=plan["dataset_source"].dataset_source_id,
        ),
    )
    result = equipment_ingestion.ingest_record(
        db,
        import_batch_id=batch_id,
        record=plan["record"],
        source_item_reference=plan["record"].sources[0].source_reference,
        warnings=plan["warnings"],
    )
    batch = equipment_ingestion.finalize_import_batch(db, batch_id)
    assert batch["status"] == "SUCCEEDED"
    return result


def test_pan_ond_catalog_selector_compatibility_roundtrip(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    load_db = tmp_path / "loads.sqlite3"
    pan = tmp_path / "module.PAN"
    ond = tmp_path / "inverter.OND"
    write_pan(pan)
    write_ond(ond)

    pan_plan = pvsyst_catalog.prepare_pvsyst_catalog_import(pan)
    ond_plan = pvsyst_catalog.prepare_pvsyst_catalog_import(ond)
    ingest_plan(db, pan_plan, "batch.pvsyst.pan")
    ingest_plan(db, ond_plan, "batch.pvsyst.ond")

    modules = catalog_search.search_modules(
        db, ModuleSearchRequest(query="Vida Test Solar PAN-620")
    )
    inverters = catalog_search.search_inverters(
        db, InverterSearchRequest(query="Vida Test Inverter OND-50")
    )
    assert modules.total == 1
    assert inverters.total == 1
    assert modules.items[0].source_type == "PVSYST_PAN"
    assert inverters.items[0].source_type == "PVSYST_OND"

    module_pin = catalog_search.pin_selection(
        db, load_db, kind="PV_MODULE",
        catalog_id=modules.items[0].catalog_id,
        revision=modules.items[0].revision,
    )
    inverter_pin = catalog_search.pin_selection(
        db, load_db, kind="INVERTER",
        catalog_id=inverters.items[0].catalog_id,
        revision=inverters.items[0].revision,
    )
    assert module_pin.revision == 1
    assert inverter_pin.revision == 1
    result = compatibility_service.module_inverter_compatibility(
        db,
        ModuleInverterCompatibilityRequest(
            module=ModuleSelector(catalog=CatalogSelector(
                catalog_id=module_pin.catalog_id, revision=module_pin.revision
            )),
            inverter=InverterSelector(catalog=CatalogSelector(
                catalog_id=inverter_pin.catalog_id, revision=inverter_pin.revision
            )),
            design_conditions=DesignConditions(
                design_cell_temperature_min_c=25,
                design_cell_temperature_max_c=25,
                source_type="USER_INPUT",
                source_reference="pytest fixed 25C conditions",
                confidence="HIGH",
            ),
            modules_per_string=10,
            strings_per_mppt=[1, 1],
        ),
    )
    assert result.equipment_a.catalog_id == module_pin.catalog_id
    assert result.equipment_b.catalog_id == inverter_pin.catalog_id
    assert result.overall_status == "UNVERIFIED"
    assert "MISSING_CRITICAL_SPEC" in result.warnings

    module_record = equipment_catalog.get_equipment(
        db, module_pin.catalog_id, module_pin.revision
    )
    inverter_record = equipment_catalog.get_equipment(
        db, inverter_pin.catalog_id, inverter_pin.revision
    )
    assert module_record["sources"][0]["document_hash"] == pan_plan["file_sha256"]
    assert inverter_record["sources"][0]["document_hash"] == ond_plan["file_sha256"]
    assert module_record["pmax_w"] == 620
    assert inverter_record["rated_ac_power_kw"] == 50
    assert inverter_record["ac_phase"] == "THREE_PHASE"
def test_pan_conflict_with_official_record_is_not_silent(tmp_path):
    db = tmp_path / "equipment.sqlite3"
    pan = tmp_path / "module.PAN"
    write_pan(pan, 620)
    base_plan = pvsyst_catalog.prepare_pvsyst_catalog_import(pan, revision=1)
    base = base_plan["record"]

    verified_source = EquipmentProvenance(
        source_id="source.official.pytest",
        source_type="OFFICIAL_MANUFACTURER",
        source_reference="pytest official manufacturer fixture",
        verification_status="VERIFIED",
        last_verified=datetime(2026, 10, 3, tzinfo=timezone.utc),
        confidence="HIGH",
    )
    official = PVModuleCatalogRecord.model_validate({
        **base.model_dump(mode="python"),
        "catalog_status": "VERIFIED",
        "verification_status": "VERIFIED",
        "last_verified": datetime(2026, 10, 3, tzinfo=timezone.utc),
        "confidence": "HIGH",
        "sources": [verified_source.model_dump(mode="python")],
        "parameter_provenance": [],
    })
    equipment_catalog.insert_revision(db, official)

    write_pan(pan, 625)
    incoming = pvsyst_catalog.prepare_pvsyst_catalog_import(pan, revision=2)
    ingest_plan(db, incoming, "batch.pvsyst.conflict")

    latest = equipment_catalog.get_equipment(db, official.catalog_id, 2)
    assert latest["pmax_w"] == 625
    assert latest["conflict_status"] == "OPEN"
    assert latest["verification_status"] == "CONFLICTING"

    conflicts = equipment_ingestion.list_open_conflicts(
        db, official.catalog_id
    )
    pmax = [x for x in conflicts if x["parameter_name"] == "pmax_w"]
    assert len(pmax) == 1
    assert float(pmax[0]["value_a"]) == 620
    assert float(pmax[0]["value_b"]) == 625
