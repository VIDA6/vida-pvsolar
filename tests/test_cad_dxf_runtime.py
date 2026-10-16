from __future__ import annotations

from datetime import datetime, timezone
from io import StringIO

import pytest

from app.adapters import dxf_ezdxf
from app.platform.cad import (
    CADCoordinateSystem,
    CADLine,
    CADPoint,
    CADText,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.lifecycle_records import ControlledDocument
from app.services import cad


NOW = datetime(2026, 10, 5, 23, 0, tzinfo=timezone.utc)


def _controlled_document():
    return ControlledDocument(
        document_id="drawing.runtime.001",
        document_type="DRAWING",
        title="DXF Runtime Validation",
        discipline="PV",
        revision="A",
        status="DRAFT",
        source="runtime-test",
    )


def _references():
    return CanonicalCADReferenceIndex(
        tenant_id="tenant.runtime",
        project_id="project.runtime",
        site_id="site.runtime",
        references=[
            CanonicalCADReference(
                reference_id="drawing.runtime.001",
                kind="DOCUMENT",
                tenant_id="tenant.runtime",
                project_id="project.runtime",
                site_id="site.runtime",
            ),
            CanonicalCADReference(
                reference_id="asset.runtime.1",
                kind="ASSET",
                tenant_id="tenant.runtime",
                project_id="project.runtime",
                site_id="site.runtime",
            ),
        ],
    )


def _document():
    return cad.create_cad_document(
        controlled_document=_controlled_document(),
        references=_references(),
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
        ),
        layers=default_layer_registry(),
        entities=[
            CADLine(
                entity_id="line.runtime.1",
                layer="VIDA-ELEC-DC-CABLE",
                engineering_role="DC_CABLE",
                engineering_reference_id="asset.runtime.1",
                start=CADPoint(x=0, y=0),
                end=CADPoint(x=10, y=0),
            ),
            CADText(
                entity_id="text.runtime.1",
                layer="VIDA-ANNOTATION",
                engineering_role="ANNOTATION",
                insert=CADPoint(x=1, y=1),
                text="Runtime DXF",
                height=0.25,
            ),
        ],
        source_reference_ids=["asset.runtime.1"],
        now=NOW,
    )


def test_ezdxf_runtime_dependency_is_installed():
    status = dxf_ezdxf.dxf_adapter_status()
    assert status["dependency_installed"] is True, (
        "ezdxf runtime dependency is missing; install requirements-cad.txt"
    )
    assert status["native_dwg_support"] is False


def test_real_dxf_roundtrip_preserves_stable_ids_and_engineering_reference():
    pytest.importorskip("ezdxf")
    document = _document()

    payload = dxf_ezdxf.export_dxf(document)
    assert payload

    parsed = dxf_ezdxf.import_dxf(payload)
    assert parsed["entity_count"] == len(document.entities)
    assert parsed["native_dwg_support"] is False

    by_id = {
        row["entity_id"]: row
        for row in parsed["entities"]
        if row["entity_id"] is not None
    }
    assert set(by_id) == {"line.runtime.1", "text.runtime.1"}
    assert by_id["line.runtime.1"]["engineering_reference_id"] == "asset.runtime.1"
    assert by_id["text.runtime.1"]["engineering_reference_id"] is None

    roundtrip = dxf_ezdxf.roundtrip_identity(document)
    assert roundtrip["entity_count_match"] is True
    assert roundtrip["entity_ids_match"] is True
    assert roundtrip["native_dwg_support"] is False


def test_generic_imported_dxf_remains_noncanonical_cad_content():
    ezdxf = pytest.importorskip("ezdxf")

    drawing = ezdxf.new("R2018")
    drawing.modelspace().add_line((0, 0), (1, 1))

    stream = StringIO()
    drawing.write(stream, fmt="asc")

    parsed = dxf_ezdxf.import_dxf(
        stream.getvalue().encode("utf-8")
    )
    assert parsed["entity_count"] == 1
    row = parsed["entities"][0]
    assert row["classification"] == "GENERIC_CAD_ENTITY"
    assert row["entity_id"] is None
    assert row["engineering_reference_id"] is None
    assert parsed["external_references_resolved"] is False
