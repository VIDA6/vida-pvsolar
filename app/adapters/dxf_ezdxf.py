"""Optional ezdxf adapter boundary for Vida canonical CAD.

Application/domain logic never depends on ezdxf entity objects.
Native DWG read/write is explicitly unsupported here.
"""
from __future__ import annotations

import importlib.util
from io import StringIO
from typing import Any

from ..platform.cad import (
    CADBlockReference,
    CADCircle,
    CADDocument,
    CADLine,
    CADPolygon,
    CADPolyline,
    CADText,
)


APPID = "VIDA"
DXF_VERSION = "R2018"


def dxf_adapter_status() -> dict:
    return {
        "adapter": "ezdxf",
        "dependency_installed": importlib.util.find_spec("ezdxf") is not None,
        "native_dwg_support": False,
        "autocad_desktop_required_for_native_dwg": True,
    }


def _load_ezdxf():
    try:
        import ezdxf
    except ImportError as exc:
        raise RuntimeError("DXF_ADAPTER_DEPENDENCY_NOT_INSTALLED") from exc
    return ezdxf


def _tag(
    entity_id: str,
    engineering_reference_id: str | None,
) -> list[tuple[int, str]]:
    return [
        (1000, entity_id),
        (1000, engineering_reference_id or ""),
    ]


def export_dxf(document: CADDocument) -> bytes:
    ezdxf = _load_ezdxf()
    drawing = ezdxf.new(DXF_VERSION)

    if APPID not in drawing.appids:
        drawing.appids.add(APPID)

    drawing.header["$INSUNITS"] = {
        "MM": 4,
        "CM": 5,
        "M": 6,
        "IN": 1,
        "FT": 2,
    }[document.coordinate_system.drawing_unit]

    for layer in sorted(document.layers, key=lambda row: row.name):
        if layer.name not in drawing.layers:
            drawing.layers.add(layer.name)

    modelspace = drawing.modelspace()

    for block in sorted(document.blocks, key=lambda row: row.block_name):
        if block.block_name not in drawing.blocks:
            drawing.blocks.new(
                block.block_name,
                base_point=(
                    block.base_point.x,
                    block.base_point.y,
                    block.base_point.z,
                ),
            )

    for entity in sorted(document.entities, key=lambda row: row.entity_id):
        attrs = {"layer": entity.layer}

        if isinstance(entity, CADLine):
            out = modelspace.add_line(
                (entity.start.x, entity.start.y, entity.start.z),
                (entity.end.x, entity.end.y, entity.end.z),
                dxfattribs=attrs,
            )
        elif isinstance(entity, CADPolyline):
            out = modelspace.add_lwpolyline(
                [(point.x, point.y) for point in entity.points],
                close=entity.closed,
                dxfattribs=attrs,
            )
        elif isinstance(entity, CADPolygon):
            out = modelspace.add_lwpolyline(
                [(point.x, point.y) for point in entity.points],
                close=True,
                dxfattribs=attrs,
            )
        elif isinstance(entity, CADCircle):
            out = modelspace.add_circle(
                (
                    entity.center.x,
                    entity.center.y,
                    entity.center.z,
                ),
                entity.radius,
                dxfattribs=attrs,
            )
        elif isinstance(entity, CADText):
            out = modelspace.add_text(
                entity.text,
                dxfattribs={
                    **attrs,
                    "height": entity.height,
                    "rotation": entity.rotation_deg,
                },
            )
            out.dxf.insert = (
                entity.insert.x,
                entity.insert.y,
                entity.insert.z,
            )
        elif isinstance(entity, CADBlockReference):
            out = modelspace.add_blockref(
                entity.block_name,
                (
                    entity.insert.x,
                    entity.insert.y,
                    entity.insert.z,
                ),
                dxfattribs={
                    **attrs,
                    "rotation": entity.rotation_deg,
                    "xscale": entity.scale_x,
                    "yscale": entity.scale_y,
                },
            )
        else:
            raise ValueError(
                f"UNSUPPORTED_DXF_EXPORT_ENTITY:{entity.kind}"
            )

        out.set_xdata(
            APPID,
            _tag(
                entity.entity_id,
                entity.engineering_reference_id,
            ),
        )

    stream = StringIO()
    drawing.write(stream, fmt="asc")
    return stream.getvalue().encode("utf-8")


def import_dxf(
    payload: bytes,
    *,
    max_entities: int = 200000,
) -> dict[str, Any]:
    ezdxf = _load_ezdxf()

    if not payload or len(payload) > 100 * 1024 * 1024:
        raise ValueError("DXF_SIZE_OUT_OF_RANGE")

    try:
        drawing = ezdxf.read(
            StringIO(payload.decode("utf-8", errors="strict"))
        )
    except Exception as exc:
        raise ValueError("INVALID_DXF") from exc

    rows = []
    count = 0
    for entity in drawing.modelspace():
        count += 1
        if count > max_entities:
            raise ValueError("DXF_ENTITY_LIMIT_EXCEEDED")

        entity_id = None
        engineering_reference_id = None
        try:
            xdata = entity.get_xdata(APPID)
            values = [
                value
                for code, value in xdata
                if code == 1000
            ]
            if values:
                entity_id = values[0] or None
            if len(values) > 1:
                engineering_reference_id = values[1] or None
        except Exception:
            pass

        rows.append(
            {
                "dxf_type": entity.dxftype(),
                "layer": str(entity.dxf.layer),
                "classification": (
                    "KNOWN_VIDA_ENTITY"
                    if entity_id
                    else "GENERIC_CAD_ENTITY"
                ),
                "entity_id": entity_id,
                "engineering_reference_id": engineering_reference_id,
            }
        )

    return {
        "entity_count": count,
        "layers": sorted(
            item.dxf.name
            for item in drawing.layers
        ),
        "entities": rows,
        "external_references_resolved": False,
        "native_dwg_support": False,
    }


def roundtrip_identity(document: CADDocument) -> dict[str, Any]:
    parsed = import_dxf(export_dxf(document))
    exported_ids = sorted(
        item.entity_id
        for item in document.entities
    )
    imported_ids = sorted(
        item["entity_id"]
        for item in parsed["entities"]
        if item["entity_id"]
    )
    return {
        "entity_count_match": (
            parsed["entity_count"] == len(document.entities)
        ),
        "entity_ids_match": exported_ids == imported_ids,
        "native_dwg_support": False,
    }
