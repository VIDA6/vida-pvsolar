"""Populate Vida master catalogs from traceable reference/official data."""
from __future__ import annotations

import csv
import hashlib
import math
from datetime import date, datetime, timezone
from pathlib import Path

import pvlib

from ..platform.equipment import (
    BatteryCatalogRecord, EquipmentProvenance, InverterCatalogRecord,
    PVModuleCatalogRecord,
)
from ..platform.loads import (
    LoadCatalogRecord, LoadSource, SECTOR_CATEGORY_FOUNDATION, SUPPORTED_SECTORS,
)
from .equipment_catalog import insert_revisions_bulk, stable_catalog_id
from .load_catalog import insert_revision as insert_load_revision


def _float(value):
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text.casefold() in {"n/a", "nan", "none"}:
        return None
    try:
        out = float(text)
    except ValueError:
        return None
    return out if math.isfinite(out) else None


def _int(value):
    number = _float(value)
    return int(number) if number is not None and float(number).is_integer() else None


def _positive(value):
    number = _float(value)
    return number if number is not None and number > 0 else None

def _parse_date(value) -> date | None:
    if not value or str(value).strip().casefold() in {"n/a", "nan"}:
        return None
    text = str(value).strip()
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _src_id(prefix: str, raw: str) -> str:
    return f"{prefix}.{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]}"


def _module_identity(raw_name: str) -> tuple[str, str]:
    parts = raw_name.strip().split()
    if len(parts) < 2:
        return "CEC/SAM Legacy", raw_name.strip()
    return " ".join(parts[:-1]), parts[-1]


def _inverter_identity(raw_name: str) -> tuple[str, str]:
    if ":" in raw_name:
        manufacturer, model = raw_name.split(":", 1)
        return manufacturer.strip(), model.strip()
    parts = raw_name.strip().split()
    return (parts[0], " ".join(parts[1:])) if len(parts) > 1 else ("CEC/SAM Legacy", raw_name)

def sam_cec_records(
    *, module_limit: int | None = None, inverter_limit: int | None = None
) -> list[PVModuleCatalogRecord | InverterCatalogRecord]:
    data_dir = Path(pvlib.__file__).resolve().parent / "data"
    module_file = data_dir / "sam-library-cec-modules-2019-03-05.csv"
    inverter_file = data_dir / "sam-library-cec-inverters-2019-03-05.csv"
    now = datetime.now(timezone.utc)
    records = []

    with module_file.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        for idx, row in enumerate(rows):
            if idx < 2:
                continue
            if module_limit is not None and len([r for r in records if r.equipment_type == "PV_MODULE"]) >= module_limit:
                break
            raw_name = (row.get("Name") or "").strip()
            if not raw_name:
                continue
            manufacturer, model = _module_identity(raw_name)
            pmax, area = _positive(row.get("STC")), _positive(row.get("A_c"))
            voc, isc = _positive(row.get("V_oc_ref")), _positive(row.get("I_sc_ref"))
            alpha_sc, beta_oc = _float(row.get("alpha_sc")), _float(row.get("beta_oc"))
            source_date = _parse_date(row.get("Date"))
            source_id = _src_id("src.cec.module", raw_name)
            source_ref = (
                f"pvlib {pvlib.__version__} bundled SAM/CEC module dataset "
                f"{module_file.name}; exact source Name={raw_name}"
            )
            records.append(PVModuleCatalogRecord(
                catalog_id=stable_catalog_id("PV_MODULE", manufacturer, model),
                revision=1, manufacturer=manufacturer, model=model,
                lifecycle_status="UNKNOWN",
                catalog_status="LEGACY_VERIFIED_SOURCE",
                verification_status="VERIFIED", last_verified=now,
                confidence="HIGH", effective_date=source_date,
                technology=row.get("Technology") or None,
                pmax_w=pmax, voc_v=voc, vmp_v=_positive(row.get("V_mp_ref")),
                isc_a=isc, imp_a=_positive(row.get("I_mp_ref")),
                efficiency_fraction=(pmax / (area * 1000.0) if pmax and area else None),
                pmax_temp_coeff_per_c=(
                    _float(row.get("gamma_r")) / 100.0
                    if _float(row.get("gamma_r")) is not None else None
                ),
                voc_temp_coeff_per_c=(beta_oc / voc if beta_oc is not None and voc else None),
                isc_temp_coeff_per_c=(alpha_sc / isc if alpha_sc is not None and isc else None),
                noct_c=_float(row.get("T_NOCT")),
                width_m=_positive(row.get("Width")), height_m=_positive(row.get("Length")),
                cell_count=_int(row.get("N_s")),
                bifacial=bool(_int(row.get("Bifacial"))) if _int(row.get("Bifacial")) is not None else None,
                sources=[EquipmentProvenance(
                    source_id=source_id, source_type="CEC",
                    source_reference=source_ref, source_date=source_date,
                    document_revision=row.get("Version") or module_file.name,
                    verification_status="VERIFIED", last_verified=now,
                    confidence="HIGH",
                    notes="Legacy reference dataset; source authenticity verified, current product status not inferred.",
                )],
            ))
    module_count = sum(r.equipment_type == "PV_MODULE" for r in records)
    with inverter_file.open("r", encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        added = 0
        for idx, row in enumerate(rows):
            if idx < 2:
                continue
            if inverter_limit is not None and added >= inverter_limit:
                break
            raw_name = (row.get("Name") or "").strip()
            if not raw_name:
                continue
            manufacturer, model = _inverter_identity(raw_name)
            source_date = _parse_date(row.get("CEC_Date"))
            source_id = _src_id("src.cec.inverter", raw_name)
            source_ref = (
                f"pvlib {pvlib.__version__} bundled SAM/CEC inverter dataset "
                f"{inverter_file.name}; exact source Name={raw_name}"
            )
            records.append(InverterCatalogRecord(
                catalog_id=stable_catalog_id("INVERTER", manufacturer, model),
                revision=1, manufacturer=manufacturer, model=model,
                lifecycle_status="UNKNOWN",
                catalog_status="LEGACY_VERIFIED_SOURCE",
                verification_status="VERIFIED", last_verified=now,
                confidence="HIGH", effective_date=source_date,
                inverter_type="MICRO" if "micro" in model.casefold() else "OTHER",
                operating_mode="GRID_TIED",
                rated_ac_power_kw=(
                    _positive(row.get("Paco")) / 1000.0 if _positive(row.get("Paco")) else None
                ),
                rated_dc_power_kw=(
                    _positive(row.get("Pdco")) / 1000.0 if _positive(row.get("Pdco")) else None
                ),
                ac_voltage_v=_positive(row.get("Vac")),
                nominal_dc_voltage_v=_positive(row.get("Vdco")),
                max_dc_voltage_v=_positive(row.get("Vdcmax")),
                mppt_min_voltage_v=_positive(row.get("Mppt_low")),
                mppt_max_voltage_v=_positive(row.get("Mppt_high")),
                sources=[EquipmentProvenance(
                    source_id=source_id, source_type="CEC",
                    source_reference=source_ref, source_date=source_date,
                    document_revision=inverter_file.name,
                    verification_status="VERIFIED", last_verified=now,
                    confidence="HIGH",
                    notes="Legacy reference dataset; unsupported fields remain NULL.",
                )],
            ))
            added += 1
    return records


def official_seed_records():
    now = datetime.now(timezone.utc)
    records = []
    jinko_url = "https://www.jinkosolar.com/uploads/JKM600-625N-66HL4M-BDV-F1-EN.pdf"
    records.append(PVModuleCatalogRecord(
        catalog_id=stable_catalog_id("PV_MODULE", "JinkoSolar", "JKM620N-66HL4M-BDV"),
        revision=1, manufacturer="JinkoSolar", series="Tiger Neo",
        model="JKM620N-66HL4M-BDV", lifecycle_status="UNKNOWN",
        catalog_status="LEGACY_VERIFIED_SOURCE", verification_status="VERIFIED",
        last_verified=now, confidence="HIGH", technology="N-type Mono-crystalline",
        pmax_w=620, vmp_v=40.74, imp_a=15.22, voc_v=49.08, isc_a=16.08,
        efficiency_fraction=0.2295, pmax_temp_coeff_per_c=-0.0029,
        voc_temp_coeff_per_c=-0.0025, isc_temp_coeff_per_c=0.00045,
        noct_c=45, max_system_voltage_v=1500, max_fuse_a=35,
        width_m=1.134, height_m=2.382, thickness_m=0.030, weight_kg=32.4,
        cell_count=132, bifacial=True, bifaciality_fraction=0.80,
        operating_temperature_min_c=-40, operating_temperature_max_c=85,
        sources=[EquipmentProvenance(
            source_id="src.jinko.jkm620n66hl4mbdv", source_type="MANUFACTURER_DATASHEET",
            source_reference=jinko_url, document_revision="F1-EN",
            verification_status="VERIFIED", last_verified=now, confidence="HIGH",
            notes="Official manufacturer datasheet; current lifecycle not inferred from datasheet age.",
        )],
    ))
    sungrow_url = "https://support.sungrowpower.com/Document?materialId=material-03cabfbe-6f7d-468a-bfe5-ec2e640ac30b&source=PRODUCT"
    records.append(InverterCatalogRecord(
        catalog_id=stable_catalog_id("INVERTER", "Sungrow", "SG50CX-P2"),
        revision=1, manufacturer="Sungrow", series="CX-P2", model="SG50CX-P2",
        lifecycle_status="ACTIVE", catalog_status="VERIFIED",
        verification_status="VERIFIED", last_verified=now, confidence="HIGH",
        inverter_type="STRING", operating_mode="GRID_TIED",
        rated_ac_power_kw=50, max_apparent_power_kva=55,
        max_dc_power_kw=70, max_dc_voltage_v=1100, startup_voltage_v=200,
        nominal_dc_voltage_v=600, mppt_min_voltage_v=160, mppt_max_voltage_v=1000,
        mppt_count=4, inputs_per_mppt=2, max_current_per_mppt_a=30,
        max_isc_per_mppt_a=40, ac_voltage_v=400, ac_phase="THREE_PHASE",
        frequency_hz=50, rated_ac_current_a=72.5,
        efficiency_fraction=0.985, euro_efficiency_fraction=0.983,
        power_factor_min=-0.8, power_factor_max=0.8, thd_fraction=0.03,
        rs485_supported=True, ip_rating="IP66",
        operating_temperature_min_c=-30, operating_temperature_max_c=60,
        sources=[EquipmentProvenance(
            source_id="src.sungrow.sg50cxp2", source_type="OFFICIAL_MANUFACTURER",
            source_reference=sungrow_url, document_revision="Ver11 2026-09-16",
            verification_status="VERIFIED", last_verified=now, confidence="HIGH",
            notes="Official current product/resource page plus official datasheet evidence.",
        )],
    ))
    deye_url = "https://www.deyeinverter.com/product/three-phase-hybrid-inverter-1/sun3-4-5-6-8-10-12ksg05lp3eusm2-312kw-three-phase-2-mppt-hybrid-inverter-lv-battery-supported.html"
    records.append(InverterCatalogRecord(
        catalog_id=stable_catalog_id("INVERTER", "Deye", "SUN-12K-SG05LP3-EU-SM2"),
        revision=1, manufacturer="Deye", series="SG05LP3-EU-SM2",
        model="SUN-12K-SG05LP3-EU-SM2", lifecycle_status="ACTIVE",
        catalog_status="VERIFIED", verification_status="VERIFIED",
        last_verified=now, confidence="HIGH", inverter_type="HYBRID",
        operating_mode="HYBRID", rated_ac_power_kw=12, mppt_count=2,
        ac_phase="THREE_PHASE", battery_voltage_min_v=48,
        charge_current_max_a=240, discharge_current_max_a=240,
        sources=[EquipmentProvenance(
            source_id="src.deye.sun12ksg05lp3", source_type="OFFICIAL_MANUFACTURER",
            source_reference=deye_url, document_revision="2026 product page/datasheet family",
            verification_status="VERIFIED", last_verified=now, confidence="HIGH",
            notes="Only values explicit on the official product page are populated; other fields remain NULL.",
        )],
    ))
    byd_url = "https://bydbatterybox.com/uploads/downloads/BBOX_HVM_Datasheet_EN_V1.0_240703_L-668f8e06c4476.pdf"
    hvm = [
        ("HVM 8.3", 8.28, 153.6, 120, 177, 0.995, 119),
        ("HVM 11.0", 11.04, 204.8, 160, 236, 1.228, 153),
        ("HVM 13.8", 13.80, 256.0, 200, 295, 1.461, 188),
        ("HVM 16.6", 16.56, 307.2, 240, 354, 1.694, 222),
        ("HVM 19.3", 19.32, 358.4, 280, 413, 1.927, 257),
        ("HVM 22.1", 22.08, 409.6, 320, 472, 2.160, 291),
    ]
    for model, usable, vnom, vmin, vmax, height, weight_min in hvm:
        records.append(BatteryCatalogRecord(
            catalog_id=stable_catalog_id("BATTERY", "BYD", model),
            revision=1, manufacturer="BYD", series="Battery-Box Premium HVM",
            model=model, lifecycle_status="UNKNOWN",
            catalog_status="LEGACY_VERIFIED_SOURCE", verification_status="VERIFIED",
            last_verified=now, confidence="HIGH", battery_architecture="HV_BATTERY",
            chemistry="LiFePO4", vmin_v=vmin, vnom_v=vnom, vmax_v=vmax,
            nominal_energy_kwh=usable, usable_energy_kwh=usable,
            continuous_current_a=50, peak_current_a=75, peak_duration_s=3,
            round_trip_efficiency=0.96, can_supported=True, rs485_supported=True,
            ip_rating="IP55", operating_temperature_min_c=-10,
            operating_temperature_max_c=50, width_m=0.585, height_m=height,
            depth_m=0.298, weight_kg=weight_min, warranty_years=10,
            sources=[EquipmentProvenance(
                source_id=_src_id("src.byd.hvm", model),
                source_type="MANUFACTURER_DATASHEET", source_reference=byd_url,
                document_revision="V1.0 2024-07-03",
                verification_status="VERIFIED", last_verified=now,
                confidence="HIGH",
                notes="Official datasheet. Weight uses the lower bound of published two-version range; exact tower variant should be confirmed for procurement.",
            )],
        ))
    return records
def _load_id(sector: str, device: str) -> str:
    raw = f"{sector}|{device}".casefold()
    return "load." + hashlib.sha256(raw.encode()).hexdigest()[:20]


def generic_load_records() -> list[LoadCatalogRecord]:
    records: list[LoadCatalogRecord] = []
    for sector in SUPPORTED_SECTORS:
        categories = SECTOR_CATEGORY_FOUNDATION.get(
            sector, ("General Electrical Load", "Lighting", "HVAC", "Motor", "Controls")
        )
        for category in categories:
            source_id = _src_id("src.load.taxonomy", f"{sector}|{category}")
            records.append(LoadCatalogRecord(
                load_id=_load_id(sector, category), revision=1, sector=sector,
                category=category, subcategory=category, load_type="OTHER",
                device_name=category, generic_name=category,
                catalog_status="UNVERIFIED", verification_status="UNVERIFIED",
                confidence="LOW", sources=[LoadSource(
                    source_id=source_id, source_type="ENGINEERING_DEFAULT",
                    source_reference=(
                        "Vida Universal Load Catalog taxonomy template; technical "
                        "power/electrical fields intentionally NULL until project or reference evidence exists"
                    ),
                    confidence="LOW", verification_status="UNVERIFIED",
                )],
            ))
    explicit = [
        ("WATER_PUMPING", "Pump", "Centrifugal Pump 15 kW 3-Phase", "PUMP", 15000.0, True),
        ("RESIDENTIAL", "Air Conditioner", "Split Air Conditioner 24,000 BTU/h", "HVAC", None, False),
        ("EV_CHARGING", "AC Level 2", "AC EV Charger 7.4 kW", "EV", 7400.0, False),
        ("EV_CHARGING", "DC Fast Charging", "DC Fast Charger 50 kW", "EV", 50000.0, False),
        ("DATA_CENTER", "Server", "Rack Server Generic Template", "IT", None, False),
        ("TELECOM", "Telecom BTS", "Telecom BTS Generic Template", "IT", None, False),
        ("COLD_STORAGE", "Refrigeration", "Cold Storage Compressor Generic Template", "COMPRESSOR", None, True),
        ("INDUSTRIAL", "Motor", "Three-Phase Motor 15 kW", "MOTOR", 15000.0, True),
    ]
    for sector, category, name, load_type, rated, motor in explicit:
        source_id = _src_id("src.load.engineering", f"{sector}|{name}")
        records.append(LoadCatalogRecord(
            load_id=_load_id(sector, name), revision=1, sector=sector,
            category=category, subcategory=category, load_type=load_type,
            device_name=name, generic_name=name, rated_power_w=rated,
            typical_power_w=rated, motor_load=motor,
            catalog_status="UNVERIFIED", verification_status="UNVERIFIED",
            confidence="LOW", sources=[LoadSource(
                source_id=source_id, source_type="ENGINEERING_DEFAULT",
                source_reference=(
                    "Explicit generic engineering template; rated value is part "
                    "of the template name where supplied, not a manufacturer specification"
                ),
                confidence="LOW", verification_status="UNVERIFIED",
            )],
        ))
    return records


def generic_battery_chemistry_records() -> list[BatteryCatalogRecord]:
    now = datetime.now(timezone.utc)
    chemistries = ["NMC", "Lead-Acid", "AGM", "GEL", "Sodium-Ion"]
    return [
        BatteryCatalogRecord(
            catalog_id=stable_catalog_id("BATTERY", "GENERIC", f"{chem} Template"),
            revision=1, manufacturer="GENERIC", series="Engineering Template",
            model=f"{chem} Template", lifecycle_status="UNKNOWN",
            catalog_status="UNVERIFIED", verification_status="UNVERIFIED",
            confidence="LOW", battery_architecture="UNKNOWN", chemistry=chem,
            sources=[EquipmentProvenance(
                source_id=_src_id("src.battery.generic", chem),
                source_type="ENGINEERING_DEFAULT",
                source_reference=(
                    "Generic chemistry selector template. No electrical or lifetime "
                    "specifications are assumed; project/user evidence is required."
                ),
                verification_status="UNVERIFIED", last_verified=None, confidence="LOW",
            )],
        ) for chem in chemistries
    ]
def populate_master_catalogs(
    equipment_db: str | Path, load_db: str | Path,
    *, include_legacy_sam_cec: bool = True,
) -> dict:
    equipment_records = official_seed_records() + generic_battery_chemistry_records()
    if include_legacy_sam_cec:
        equipment_records.extend(sam_cec_records())
    equipment_result = insert_revisions_bulk(equipment_db, equipment_records)

    inserted_loads = 0
    for record in generic_load_records():
        try:
            insert_load_revision(load_db, record)
            inserted_loads += 1
        except ValueError as exc:
            if "already exists" not in str(exc):
                raise
    from .load_catalog import catalog_status as load_status
    return {
        "equipment": equipment_result,
        "loads_inserted": inserted_loads,
        "load_catalog": load_status(load_db),
    }
