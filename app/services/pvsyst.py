from __future__ import annotations
import base64
import math
from pathlib import Path
from typing import Any


def decode_request(content_text: str | None, content_base64: str | None) -> str:
    if content_text is not None:
        if len(content_text.encode('utf-8')) > 2 * 1024 * 1024:
            raise ValueError('PVsyst text input exceeds 2 MiB')
        return content_text
    if content_base64:
        if len(content_base64) > 2800000:
            raise ValueError('PVsyst encoded input exceeds supported size')
        raw = base64.b64decode(content_base64, validate=True)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError('PVsyst decoded input exceeds 2 MiB')
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                return raw.decode(enc)
            except UnicodeDecodeError:
                pass
    raise ValueError("Provide content_text or content_base64")


def parse_key_values(text: str) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    """Parse PVsyst-style key=value files without pretending to execute PVsyst.

    Repeated keys are preserved. Indentation and block markers are retained in a
    lightweight section trace so callers can inspect provenance.
    """
    kv: dict[str, list[str]] = {}
    trace: list[dict[str, Any]] = []
    stack: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        lower = line.lower()
        if lower.startswith("end of "):
            trace.append({"line": lineno, "type": "end", "value": line, "path": list(stack)})
            if stack:
                stack.pop()
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            kv.setdefault(key, []).append(value)
            trace.append({"line": lineno, "type": "kv", "key": key, "value": value, "path": list(stack)})
            if key.startswith("PVObject_") or key in {"Converter", "IAMProfile", "ProfilPIOV1", "ProfilPIOV2", "ProfilPIOV3", "BaseNode"}:
                stack.append(f"{key}:{value}")
        else:
            trace.append({"line": lineno, "type": "text", "value": line, "path": list(stack)})
    return kv, trace


def _first(kv: dict[str, list[str]], *keys: str) -> str | None:
    for key in keys:
        if key in kv and kv[key]:
            return kv[key][0]
    return None


def _float(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value.replace(",", "."))
        return number if math.isfinite(number) else None
    except ValueError:
        return None


def _int(value: str | None) -> int | None:
    x = _float(value)
    return int(x) if x is not None and x.is_integer() else None


def normalize(filename: str, kv: dict[str, list[str]]) -> dict[str, Any]:
    ext = Path(filename).suffix.lower()
    common = {
        "format": ext.lstrip(".") or "unknown",
        "version": _first(kv, "Version", "VersionSimul"),
        "comment": _first(kv, "Comment"),
    }
    if ext == ".pan":
        common["kind"] = "module"
        common["module"] = {
            "manufacturer": _first(kv, "Manufacturer"),
            "model": _first(kv, "Model"),
            "width_m": _float(_first(kv, "Width")),
            "height_m": _float(_first(kv, "Height")),
            "depth_m": _float(_first(kv, "Depth")),
            "weight_kg": _float(_first(kv, "Weight")),
            "p_nom_w": _float(_first(kv, "PNom")),
            "isc_a": _float(_first(kv, "Isc")),
            "voc_v": _float(_first(kv, "Voc")),
            "imp_a": _float(_first(kv, "Imp")),
            "vmp_v": _float(_first(kv, "Vmp")),
            "cells_series": _int(_first(kv, "NCelS")),
            "cells_parallel": _int(_first(kv, "NCelP")),
            "temp_coeff_isc": _float(_first(kv, "muISC")),
            "temp_coeff_voc_spec": _float(_first(kv, "muVocSpec")),
            "temp_coeff_pmp_pct_per_c": _float(_first(kv, "muPmpReq")),
            "max_system_voltage_iec_v": _float(_first(kv, "VMaxIEC")),
        }
    elif ext == ".ond":
        common["kind"] = "inverter"
        common["inverter"] = {
            "manufacturer": _first(kv, "Manufacturer"),
            "model": _first(kv, "Model"),
            "p_nom_ac_kw": _float(_first(kv, "PNomConv")),
            "p_max_ac_kw": _float(_first(kv, "PMaxOUT")),
            "p_nom_dc_kw": _float(_first(kv, "PNomDC")),
            "p_max_dc_kw": _float(_first(kv, "PMaxDC")),
            "v_mppt_min_v": _float(_first(kv, "VMppMin")),
            "v_mppt_max_v": _float(_first(kv, "VMPPMax")),
            "v_abs_max_v": _float(_first(kv, "VAbsMax")),
            "i_max_dc_a": _float(_first(kv, "IMaxDC")),
            "i_nom_ac_a": _float(_first(kv, "INomAC")),
            "i_max_ac_a": _float(_first(kv, "IMaxAC")),
            "inputs": _int(_first(kv, "NbInputs")),
            "mppt": _int(_first(kv, "NbMPPT")),
            "phase": _first(kv, "MonoTri"),
        }
    elif ext in {".sit", ".prj", ".vc0", ".vc1", ".vc2", ".vc3", ".vc4", ".vc5", ".vc6", ".vc7", ".vc8", ".vc9"} or ext.startswith(".vc"):
        common["kind"] = "project_or_site"
        common["site"] = {
            "name": _first(kv, "Site"),
            "country": _first(kv, "Country"),
            "region": _first(kv, "Region"),
            "source": _first(kv, "Source", "SourceM"),
            "source_type": _first(kv, "SourceType"),
            "latitude": _float(_first(kv, "Latitude")),
            "longitude": _float(_first(kv, "Longitude")),
            "altitude_m": _float(_first(kv, "Altitude")),
            "timezone": _float(_first(kv, "TimeZone")),
            "albedo": _float(_first(kv, "Albedo")),
        }
        common["system"] = {
            "tilt_deg": _float(_first(kv, "InclPlR")),
            "azimuth_deg": _float(_first(kv, "AzimPlR", "Azimuth")),
            "module_file": _first(kv, "PVModule"),
            "modules_in_series": _int(_first(kv, "NModSerie")),
            "inverter_file": _first(kv, "GInverter"),
            "inverter_count": _int(_first(kv, "NInverter")),
            "inverter_mppt_used": _int(_first(kv, "NInvMPPT")),
            "soiling_loss": _float(_first(kv, "SoilingLoss")),
        }
    elif ext == ".met":
        common["kind"] = "meteo"
        common["meteo"] = {
            "site": _first(kv, "Site", "SiteM"),
            "source": _first(kv, "Source", "SourceM"),
            "time_step_minutes": _int(_first(kv, "PasAccum")),
            "date_begin": _first(kv, "DateDebF", "DateBeg"),
            "date_end": _first(kv, "DateFinF", "DateEnd"),
        }
    else:
        common["kind"] = "generic"
    return common


def parse(filename: str, text: str) -> dict[str, Any]:
    if not filename or len(filename) > 255 or '/' in filename or '\\' in filename or ':' in filename or filename in {'.', '..'} or '\x00' in filename:
        raise ValueError('Supply a safe basename, not a filesystem path')
    if len(text.encode('utf-8')) > 2 * 1024 * 1024 or '\x00' in text:
        raise ValueError('PVsyst text is oversized or contains NUL bytes')
    kv, trace = parse_key_values(text)
    return {
        "normalized": normalize(filename, kv),
        "key_values": kv,
        "trace": trace,
        "warnings": [
            "This is a text parser. It does not execute PVsyst or certify simulation equivalence.",
            "Repeated keys are preserved in key_values arrays."
        ] + [f'Conflicting repeated key {key}; normalized first value is unverified, inspect raw values.'
             for key, values in kv.items() if len(set(values)) > 1],
    }
