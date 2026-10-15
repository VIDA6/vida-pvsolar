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
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
)
from app.platform.lifecycle_records import ControlledDocument
from app.services import cad, cad_preview
from app.services.diagram import (
    diagram_from_grid_network,
    diagram_json,
    diagram_mermaid,
)
from app.services.report_diagrams import render_diagram_svg


NOW = datetime(2026, 10, 6, 7, 0, tzinfo=timezone.utc)


def _network(reverse_order: bool = False) -> GridNetwork:
    buses = [
        GridBus(bus_id="mv", nominal_voltage_kv=20.0),
        GridBus(bus_id="lv", nominal_voltage_kv=0.4),
    ]
    loads = [
        GridLoad(load_id="load.1", bus_id="lv", p_mw=0.08, q_mvar=0.01),
        GridLoad(load_id="load.2", bus_id="lv", p_mw=0.02, q_mvar=0.005),
    ]
    generators = [
        GridGenerator(
            generator_id="pv.1",
            bus_id="lv",
            kind="STATIC_GENERATOR",
            p_mw=0.05,
            q_mvar=0.0,
        )
    ]
    storage = [
        GridStorage(
            storage_id="bess.1",
            bus_id="lv",
            p_mw=0.01,
            q_mvar=0.0,
            energy_capacity_mwh=0.2,
            soc_fraction=0.5,
        )
    ]

    if reverse_order:
        buses = list(reversed(buses))
        loads = list(reversed(loads))
        generators = list(reversed(generators))
        storage = list(reversed(storage))

    return GridNetwork(
        network_id="grid.eg7",
        frequency_hz=50.0,
        buses=buses,
        lines=[
            GridLine(
                line_id="line.1",
                from_bus="mv",
                to_bus="lv",
                length_km=0.2,
                r_ohm_per_km=0.2,
                x_ohm_per_km=0.08,
                c_nf_per_km=0.0,
                max_current_ka=0.3,
            )
        ],
        loads=loads,
        generators=generators,
        storage=storage,
        external_grids=[
            GridExternalGrid(
                external_grid_id="utility",
                bus_id="mv",
                voltage_pu=1.0,
            )
        ],
        source="E-G7 GOLDEN FIXTURE",
    )


def test_e_g7_same_canonical_model_produces_same_stable_outputs():
    first = diagram_from_grid_network(_network(False))
    second = diagram_from_grid_network(_network(True))

    assert diagram_json(first) == diagram_json(second)
    assert diagram_mermaid(first) == diagram_mermaid(second)
    assert render_diagram_svg(first) == render_diagram_svg(second)

    assert [node.node_id for node in sorted(first.nodes, key=lambda x: x.node_id)] == [
        node.node_id for node in sorted(second.nodes, key=lambda x: x.node_id)
    ]
    assert [edge.edge_id for edge in sorted(first.edges, key=lambda x: x.edge_id)] == [
        edge.edge_id for edge in sorted(second.edges, key=lambda x: x.edge_id)
    ]


def test_e_g7_svg_contains_stable_ids_and_no_script():
    diagram = diagram_from_grid_network(_network())
    svg = render_diagram_svg(diagram)

    for node in diagram.nodes:
        assert f'data-node-id="{node.node_id}"' in svg
    assert "<script" not in svg.lower()
    assert "javascript:" not in svg.lower()


def test_e_g7_sld_does_not_invent_protection_or_pv_device_types():
    diagram = diagram_from_grid_network(_network())
    node_types = {node.type for node in diagram.nodes}

    assert "BREAKER" not in node_types
    assert "SWITCH" not in node_types
    assert "METER" not in node_types
    assert "INVERTER" not in node_types
    assert "PV_ARRAY" not in node_types
    assert "GENERATOR" in node_types


def _controlled_document() -> ControlledDocument:
    return ControlledDocument(
        document_id="drawing.eg9.001",
        document_type="DRAWING",
        title="Electrical Golden DXF",
        discipline="ELECTRICAL",
        revision="A",
        status="DRAFT",
        source="E-G9 GOLDEN FIXTURE",
    )


def _references() -> CanonicalCADReferenceIndex:
    return CanonicalCADReferenceIndex(
        tenant_id="tenant.eg9",
        project_id="project.eg9",
        site_id="site.eg9",
        references=[
            CanonicalCADReference(
                reference_id="drawing.eg9.001",
                kind="DOCUMENT",
                tenant_id="tenant.eg9",
                project_id="project.eg9",
                site_id="site.eg9",
            ),
            CanonicalCADReference(
                reference_id="asset.eg9.cable.1",
                kind="ASSET",
                tenant_id="tenant.eg9",
                project_id="project.eg9",
                site_id="site.eg9",
            ),
        ],
    )


def _cad_document():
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
                entity_id="cable.eg9.1",
                layer="VIDA-ELEC-DC-CABLE",
                engineering_role="DC_CABLE",
                engineering_reference_id="asset.eg9.cable.1",
                start=CADPoint(x=0.0, y=0.0),
                end=CADPoint(x=12.0, y=0.0),
            ),
            CADText(
                entity_id="label.eg9.1",
                layer="VIDA-ANNOTATION",
                engineering_role="ANNOTATION",
                insert=CADPoint(x=1.0, y=1.0),
                text="EG9-CABLE",
                height=0.25,
            ),
        ],
        source_reference_ids=["asset.eg9.cable.1"],
        now=NOW,
    )


def test_e_g9_dxf_export_preserves_ids_layers_and_engineering_reference():
    pytest.importorskip("ezdxf")
    document = _cad_document()

    payload = dxf_ezdxf.export_dxf(document)
    parsed = dxf_ezdxf.import_dxf(payload)

    assert parsed["native_dwg_support"] is False
    assert parsed["external_references_resolved"] is False

    ezdxf = pytest.importorskip("ezdxf")
    drawing = ezdxf.read(StringIO(payload.decode("utf-8")))
    assert int(drawing.header["$INSUNITS"]) == 6  # metres

    by_id = {
        row["entity_id"]: row
        for row in parsed["entities"]
        if row["entity_id"] is not None
    }
    assert set(by_id) == {"cable.eg9.1", "label.eg9.1"}
    assert by_id["cable.eg9.1"]["layer"] == "VIDA-ELEC-DC-CABLE"
    assert by_id["cable.eg9.1"]["engineering_reference_id"] == "asset.eg9.cable.1"
    assert by_id["label.eg9.1"]["layer"] == "VIDA-ANNOTATION"


def test_e_g9_cad_model_keeps_explicit_units_and_safe_preview():
    document = _cad_document()
    assert document.coordinate_system.kind == "LOCAL_METRIC"
    assert document.coordinate_system.drawing_unit == "M"

    svg = cad_preview.render_svg_preview(document)
    assert 'data-entity-id="cable.eg9.1"' in svg
    assert 'data-layer="VIDA-ELEC-DC-CABLE"' in svg
    assert "<script" not in svg.lower()
    assert "javascript:" not in svg.lower()


def test_e_g9_export_does_not_claim_dwg_or_corporate_cad_compliance():
    status = dxf_ezdxf.dxf_adapter_status()

    assert status["native_dwg_support"] is False
    assert status["autocad_desktop_required_for_native_dwg"] is True

    document = _cad_document()
    payload = document.model_dump(mode="json")
    assert "corporate_cad_standard_compliant" not in payload
    assert "approved" not in payload
    assert "ifc" not in payload
