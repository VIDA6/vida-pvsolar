"""Read the supplied SolarSanj catalog as unverified, source-tracked data.

This does not create approved equipment revisions or run website JavaScript.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from .equipment_web import SPEC_UNITS

ROOT = Path(__file__).resolve().parents[2] / "integrations/solarsanj/website"
FILES = {"PV_MODULE": "panels.json", "INVERTER": "inverters.json", "BATTERY": "batteries.json"}
# target field -> source field, explicit unit multiplier
FIELDS = {
    "PV_MODULE": {"pmax_w": ("power_w", 1), "voc_v": ("voc_v", 1), "vmp_v": ("vmp_v", 1),
                  "isc_a": ("isc_a", 1), "imp_a": ("imp_a", 1), "width_m": ("dimensions_width_mm", .001),
                  "height_m": ("dimensions_length_mm", .001), "weight_kg": ("weight_kg", 1)},
    "INVERTER": {"rated_ac_power_kw": ("Power_W", .001), "max_dc_voltage_v": ("Max_Dc_V", 1),
                 "mppt_min_voltage_v": ("MPPT_Vmin", 1), "mppt_max_voltage_v": ("MPPT_Vmax", 1),
                 "max_current_per_mppt_a": ("Max_MPPT_Current_A", 1), "mppt_count": ("Num_MPPT", 1)},
    "BATTERY": {"nominal_energy_kwh": ("capacity_kWh", 1), "usable_energy_kwh": ("usableCapacity_kWh", 1),
                "vnom_v": ("nominalVoltage_V", 1), "capacity_ah": ("capacity_Ah", 1)},
}


def _read(path: Path):
    raw = path.read_bytes()
    # batteries.json in the supplied archive has Windows-1256 bytes.
    for encoding in ("utf-8-sig", "cp1256"):
        try:
            return json.loads(raw.decode(encoding)), hashlib.sha256(raw).hexdigest()[:12]
        except (UnicodeError, ValueError):
            continue
    return [], ""


def _tokens(value: str) -> list[str]:
    folded = value.casefold().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    for fa, en in (("جینکو", "jinko"), ("لانگی", "longi"), ("ترینا", "trina"), ("هواوی", "huawei")):
        folded = folded.replace(fa, en)
    return re.findall(r"[^\W_]+", folded)


def search(query: str | None, equipment_type: str | None = None, limit: int = 5) -> list[dict]:
    kinds = [equipment_type] if equipment_type in FILES else list(FILES)
    wanted = _tokens(query or "")
    rows = []
    for kind in kinds:
        path = ROOT / "data" / FILES[kind]
        if not path.is_file():
            continue
        records, version = _read(path)
        if not isinstance(records, list):
            continue
        for index, raw in enumerate(records):
            if not isinstance(raw, dict):
                continue
            manufacturer = raw.get({"PV_MODULE": "Panelbrand", "INVERTER": "Brand", "BATTERY": "BatteryBrand"}[kind])
            model = raw.get("Model" if kind == "INVERTER" else "model")
            if not isinstance(manufacturer, str) or not manufacturer.strip() or not isinstance(model, str) or not model.strip():
                continue
            haystack = " ".join(_tokens(manufacturer + " " + model + " " + str(raw.get("series") or raw.get("Series") or "")))
            if wanted and not all(token in haystack for token in wanted):
                continue
            source = f"integrations/solarsanj/website/data/{FILES[kind]}"
            specifications = {}
            for target, unit in SPEC_UNITS[kind].items():
                mapping = FIELDS[kind].get(target)
                value = raw.get(mapping[0]) if mapping else None
                valid = (isinstance(value, (int, float)) and not isinstance(value, bool)
                         and math.isfinite(value) and value > 0)
                specifications[target] = ({"value": round(value * mapping[1], 10), "unit": unit, "source": source,
                    "source_version": version, "source_field": mapping[0], "raw_value": value,
                    "record_index": index, "verification_status": "UNVERIFIED"} if valid else None)
            rows.append({"equipment_type": kind, "manufacturer": manufacturer, "model": model,
                         "series": raw.get("series") or raw.get("Series"), "source": source,
                         "source_version": version, "record_index": index, "origin": "SOLARSANJ_UPLOAD",
                         "verification_status": "UNVERIFIED", "review_label": "نیازمند بررسی",
                         "design_eligible": False, "specifications": specifications, "offers": [],
                         "datasheet_url": None})
    return rows[:max(1, min(5, limit))]

