"""Multi-format master-catalog import helpers.

No missing value is synthesized. Column-to-field mapping is explicit and source
provenance must be supplied by the caller.
"""
from __future__ import annotations

import csv
import json
from configparser import ConfigParser
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

SUPPORTED_EXTENSIONS = {".csv", ".json", ".xlsx", ".xlsm", ".pan", ".ond"}


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if value == "" or value.casefold() in {"null", "none", "n/a", "na", "nan", "unknown"}:
            return None
    return value


def read_csv_rows(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as f:
        return [{k: _clean(v) for k, v in row.items()} for row in csv.DictReader(f)]

def read_json_rows(path: str | Path) -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(payload, dict):
        if isinstance(payload.get("records"), list):
            payload = payload["records"]
        else:
            payload = [payload]
    if not isinstance(payload, list) or any(not isinstance(x, dict) for x in payload):
        raise ValueError("JSON catalog import requires an object or a list of objects")
    return [{k: _clean(v) for k, v in row.items()} for row in payload]


def read_excel_rows(path: str | Path, sheet_name: str | None = None) -> list[dict[str, Any]]:
    wb = load_workbook(filename=path, read_only=True, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    try:
        headers = [str(x).strip() if x is not None else "" for x in next(rows)]
    except StopIteration:
        return []
    if any(not h for h in headers):
        raise ValueError("Excel import requires a non-empty header row")
    return [
        {headers[i]: _clean(v) for i, v in enumerate(row)}
        for row in rows
        if any(v is not None for v in row)
    ]

def read_pan_ond_rows(path: str | Path) -> list[dict[str, Any]]:
    """Read PVsyst-style INI-like PAN/OND files without interpreting units.

    PAN/OND dialects vary by version. We retain raw keys/values and require an
    explicit mapping step rather than silently guessing engineering semantics.
    """
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    parser = ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    if not any(line.strip().startswith("[") for line in text.splitlines()):
        text = "[MAIN]\n" + text
    parser.read_string(text)
    merged: dict[str, Any] = {}
    for section in parser.sections():
        for key, value in parser.items(section):
            merged[f"{section}.{key}"] = _clean(value)
            merged.setdefault(key, _clean(value))
    return [merged]


def read_source_rows(path: str | Path, *, sheet_name: str | None = None) -> list[dict[str, Any]]:
    path = Path(path)
    suffix = path.suffix.casefold()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported catalog import format: {suffix}")
    if suffix == ".csv":
        return read_csv_rows(path)
    if suffix == ".json":
        return read_json_rows(path)
    if suffix in {".xlsx", ".xlsm"}:
        return read_excel_rows(path, sheet_name=sheet_name)
    return read_pan_ond_rows(path)

def map_row(
    row: dict[str, Any],
    field_map: dict[str, str],
    *,
    required_fields: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Map source-column names to Vida fields, preserving only supplied values."""
    out: dict[str, Any] = {}
    for source_column, target_field in field_map.items():
        if source_column in row:
            value = _clean(row[source_column])
            if value is not None:
                out[target_field] = value
    missing = [field for field in required_fields if field not in out]
    if missing:
        raise ValueError("Missing required mapped fields: " + ", ".join(missing))
    return out


def coerce_float_fields(payload: dict[str, Any], fields: set[str]) -> dict[str, Any]:
    result = dict(payload)
    for field in fields:
        value = result.get(field)
        if value is None:
            continue
        if isinstance(value, bool):
            raise ValueError(f"{field} cannot be boolean")
        try:
            result[field] = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{field} must be numeric") from None
    return result


def import_preview(
    path: str | Path,
    field_map: dict[str, str],
    *,
    required_fields: tuple[str, ...] = (),
    sheet_name: str | None = None,
) -> dict[str, Any]:
    rows = read_source_rows(path, sheet_name=sheet_name)
    mapped = [
        map_row(row, field_map, required_fields=required_fields)
        for row in rows
    ]
    return {
        "source_path": str(Path(path)),
        "record_count": len(mapped),
        "records": mapped,
        "note": "Preview only; no catalog/database mutation performed.",
    }
