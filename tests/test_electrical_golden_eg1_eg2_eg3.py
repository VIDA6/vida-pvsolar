from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.adapters.pandapower import run_pandapower_power_flow
from app.platform.cad import (
    CADCoordinateSystem,
    CADLine,
    CADPoint,
    CADPolygon,
    CADTitleBlock,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.foundations import Connection, Topology, TopologyComponent
from app.platform.grid import (
    GridBus,
    GridExternalGrid,
    GridGenerator,
    GridLine,
    GridLoad,
    GridNetwork,
    GridStorage,
    GridTransformer2W,
    PowerFlowRequest,
)
from app.platform.lifecycle_records import ControlledDocument
from app.platform.package import boq
from app.services import cad
from app.services.diagram import diagram_from_topology, diagram_json
from app.services.electrical_analysis import build_electrical_schedule


NOW = datetime(2026, 10, 6, 7, 30, tzinfo=timezone.utc)


def _eg1_topology() -> Topology:
    return Topology(
        components=[
            TopologyComponent(
                instance_id="asset.eg1.modules",
                kind="MODULE",
                catalog_id="module.fixture.550",
                catalog_revision=1,
                quantity=24,
                power_kw=0.55,
            ),
            TopologyComponent(
                instance_id="string.eg1.1",
                kind="STRING",
                quantity=1,
                voltage_v=480.0,
            ),
            TopologyComponent(
                instance_id="string.eg1.2",
                kind="STRING",
                quantity=1,
                voltage_v=480.0,
            ),
            TopologyComponent(
                instance_id="asset.eg1.inverter",
                kind="INVERTER",
                catalog_id="inverter.fixture.10",
                catalog_revision=1,
                quantity=1,
                voltage_v=400.0,
                power_kw=10.0,
            ),
            TopologyComponent(
                instance_id="board.eg1.acdb",
                kind="LV_BOARD",
                quantity=1,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="board.eg1.mdb",
                kind="LV_BOARD",
                quantity=1,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="grid.eg1",
                kind="GRID",
                quantity=1,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="asset.eg1.dc_cable",
                kind="CABLE",
                quantity=2,
                length_m=35.0,
            ),
            TopologyComponent(
                instance_id="asset.eg1.ac_cable",
                kind="CABLE",
                quantity=1,
                length_m=18.0,
            ),
        ],
        connections=[
            Connection(
                from_id="asset.eg1.modules",
                to_id="string.eg1.1",
                circuit="DC",
            ),
            Connection(
                from_id="asset.eg1.modules",
                to_id="string.eg1.2",
                circuit="DC",
            ),
            Connection(
                from_id="string.eg1.1",
                to_id="asset.eg1.inverter",
                circuit="DC",
            ),
            Connection(
                from_id="string.eg1.2",
                to_id="asset.eg1.inverter",
                circuit="DC",
            ),
            Connection(
                from_id="asset.eg1.inverter",
                to_id="board.eg1.acdb",
                circuit="LV_AC",
            ),
            Connection(
                from_id="board.eg1.acdb",
                to_id="board.eg1.mdb",
                circuit="LV_AC",
            ),
            Connection(
                from_id="board.eg1.mdb",
                to_id="grid.eg1",
                circuit="LV_AC",
            ),
        ],
    )


def _eg1_cad_references() -> CanonicalCADReferenceIndex:
    refs = [
        CanonicalCADReference(
            reference_id="drawing.eg1.layout",
            kind="DOCUMENT",
            tenant_id="tenant.eg",
            project_id="project.eg1",
            site_id="site.eg1",
        )
    ]
    for asset_id in (
        "asset.eg1.modules",
        "asset.eg1.inverter",
        "asset.eg1.dc_cable",
        "asset.eg1.ac_cable",
    ):
        refs.append(
            CanonicalCADReference(
                reference_id=asset_id,
                kind="ASSET",
                tenant_id="tenant.eg",
                project_id="project.eg1",
                site_id="site.eg1",
            )
        )
    return CanonicalCADReferenceIndex(
        tenant_id="tenant.eg",
        project_id="project.eg1",
        site_id="site.eg1",
        references=refs,
    )


def _eg1_cad_document():
    controlled = ControlledDocument(
        document_id="drawing.eg1.layout",
        document_type="DRAWING",
        title="E-G1 Rooftop Layout",
        discipline="PV",
        revision="A",
        status="DRAFT",
        source="E-G1 GOLDEN FIXTURE",
    )
    refs = _eg1_cad_references()
    document = cad.create_cad_document(
        controlled_document=controlled,
        references=refs,
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
        ),
        layers=default_layer_registry(),
        entities=[
            CADPolygon(
                entity_id="layout.eg1.pv_array",
                layer="VIDA-PV-MODULE",
                engineering_role="PV_MODULE",
                engineering_reference_id="asset.eg1.modules",
                points=[
                    CADPoint(x=0, y=0),
                    CADPoint(x=12, y=0),
                    CADPoint(x=12, y=6),
                    CADPoint(x=0, y=6),
                ],
            ),
            CADLine(
                entity_id="layout.eg1.dc_cable",
                layer="VIDA-ELEC-DC-CABLE",
                engineering_role="DC_CABLE",
                engineering_reference_id="asset.eg1.dc_cable",
                start=CADPoint(x=6, y=3),
                end=CADPoint(x=14, y=3),
            ),
            CADLine(
                entity_id="layout.eg1.ac_cable",
                layer="VIDA-ELEC-AC-CABLE",
                engineering_role="AC_CABLE",
                engineering_reference_id="asset.eg1.ac_cable",
                start=CADPoint(x=14, y=3),
                end=CADPoint(x=20, y=3),
            ),
        ],
        title_block=CADTitleBlock(
            drawing_number="EG1-001",
            drawing_title="Small Rooftop PV Layout",
            units="M",
            scale="1:100",
        ),
        source_reference_ids=[
            "asset.eg1.modules",
            "asset.eg1.inverter",
            "asset.eg1.dc_cable",
            "asset.eg1.ac_cable",
        ],
        now=NOW,
    )
    return document


def test_e_g1_rooftop_topology_stringing_schedule_boq_and_layout_traceability():
    topology = _eg1_topology()

    by_id = {item.instance_id: item for item in topology.components}
    assert by_id["asset.eg1.modules"].quantity == 24
    assert by_id["asset.eg1.modules"].power_kw == pytest.approx(0.55)
    assert by_id["string.eg1.1"].voltage_v == pytest.approx(480.0)
    assert by_id["string.eg1.2"].voltage_v == pytest.approx(480.0)
    assert by_id["asset.eg1.inverter"].power_kw == pytest.approx(10.0)

    schedule = build_electrical_schedule(topology)
    schedule_by_id = {row.instance_id: row for row in schedule.rows}
    assert schedule_by_id["asset.eg1.inverter"].catalog_id == "inverter.fixture.10"
    assert schedule_by_id["asset.eg1.dc_cable"].length_m == pytest.approx(35.0)

    quantities = {row["instance_id"]: row for row in boq(topology)}
    assert quantities["asset.eg1.dc_cable"]["quantity"] == pytest.approx(70.0)
    assert quantities["asset.eg1.ac_cable"]["quantity"] == pytest.approx(18.0)

    diagram = diagram_from_topology(
        topology,
        diagram_id="diagram.eg1.sld",
        source_reference="Topology:eg1",
        title="E-G1 Small Rooftop PV SLD",
    )
    encoded = diagram_json(diagram)
    assert "asset.eg1.inverter" in encoded
    assert "asset.eg1.dc_cable" in encoded
    assert "BREAKER" not in encoded

    layout = _eg1_cad_document()
    refs = {
        entity.engineering_reference_id
        for entity in layout.entities
        if entity.engineering_reference_id is not None
    }
    assert {
        "asset.eg1.modules",
        "asset.eg1.dc_cable",
        "asset.eg1.ac_cable",
    } <= refs

    # One stable canonical identifier crosses schedule/BOQ/layout.
    assert "asset.eg1.dc_cable" in schedule_by_id
    assert "asset.eg1.dc_cable" in quantities
    assert "asset.eg1.dc_cable" in refs


def test_e_g1_schedule_does_not_invent_missing_engineering_fields():
    schedule = build_electrical_schedule(_eg1_topology())
    by_id = {row.instance_id: row for row in schedule.rows}

    cable = by_id["asset.eg1.dc_cable"]
    assert cable.catalog_id is None
    assert cable.status == "NOT_CHECKED"
    assert any("catalog_id" in item for item in cable.limitations)

    payload = schedule.model_dump(mode="json")

    # Honest limitation text may mention unsupported concepts such as
    # ampacity/fault duty. What must never appear are fabricated structured
    # engineering fields/results.
    forbidden_fields = {
        "breaker_rating",
        "ampacity_a",
        "fault_duty_ka",
        "protection_pass",
    }
    assert forbidden_fields.isdisjoint(payload.keys())
    for row in payload["rows"]:
        assert forbidden_fields.isdisjoint(row.keys())


def _eg2_topology() -> Topology:
    return Topology(
        components=[
            TopologyComponent(
                instance_id="pv.eg2",
                kind="MODULE",
                quantity=20,
                power_kw=0.55,
            ),
            TopologyComponent(
                instance_id="inverter.eg2",
                kind="INVERTER",
                quantity=1,
                voltage_v=400.0,
                power_kw=10.0,
            ),
            TopologyComponent(
                instance_id="battery.eg2",
                kind="BATTERY",
                quantity=1,
                voltage_v=512.0,
                power_kw=10.0,
            ),
            TopologyComponent(
                instance_id="bms.eg2",
                kind="BMS",
                quantity=1,
            ),
            TopologyComponent(
                instance_id="pcs.eg2",
                kind="PCS",
                quantity=1,
                voltage_v=400.0,
                power_kw=10.0,
            ),
            TopologyComponent(
                instance_id="load.eg2.critical",
                kind="LOAD",
                quantity=1,
                power_kw=5.0,
            ),
            TopologyComponent(
                instance_id="grid.eg2",
                kind="GRID",
                quantity=1,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="bus.eg2.ac",
                kind="BUS",
                quantity=1,
                voltage_v=400.0,
            ),
        ],
        connections=[
            Connection(from_id="pv.eg2", to_id="inverter.eg2", circuit="DC"),
            Connection(from_id="inverter.eg2", to_id="bus.eg2.ac", circuit="LV_AC"),
            Connection(from_id="battery.eg2", to_id="bms.eg2", circuit="DC"),
            Connection(from_id="bms.eg2", to_id="pcs.eg2", circuit="DC"),
            Connection(from_id="pcs.eg2", to_id="bus.eg2.ac", circuit="LV_AC"),
            Connection(from_id="bus.eg2.ac", to_id="load.eg2.critical", circuit="LV_AC"),
            Connection(from_id="bus.eg2.ac", to_id="grid.eg2", circuit="LV_AC"),
        ],
    )


def test_e_g2_pv_bess_topology_is_explicit_and_deterministic():
    topology = _eg2_topology()
    diagram = diagram_from_topology(
        topology,
        diagram_id="diagram.eg2.sld",
        source_reference="Topology:eg2",
        title="E-G2 PV + BESS SLD",
    )

    kinds = {component.kind for component in topology.components}
    assert {"MODULE", "INVERTER", "BATTERY", "BMS", "PCS", "LOAD", "GRID", "BUS"} <= kinds

    node_types = {node.type for node in diagram.nodes}
    assert "PV_ARRAY" in node_types
    assert "INVERTER" in node_types
    assert "BESS" in node_types
    assert "LOAD" in node_types
    assert "GRID_SOURCE" in node_types
    assert "BREAKER" not in node_types

    first = diagram_json(diagram)
    second = diagram_json(
        diagram_from_topology(
            Topology(
                components=list(reversed(topology.components)),
                connections=list(reversed(topology.connections)),
            ),
            diagram_id="diagram.eg2.sld",
            source_reference="Topology:eg2",
            title="E-G2 PV + BESS SLD",
        )
    )
    assert first == second


def test_e_g2_schedule_preserves_voltage_and_power_basis_without_inference():
    schedule = build_electrical_schedule(_eg2_topology())
    by_id = {row.instance_id: row for row in schedule.rows}

    assert by_id["battery.eg2"].voltage_v == pytest.approx(512.0)
    assert by_id["pcs.eg2"].power_kw == pytest.approx(10.0)
    assert by_id["load.eg2.critical"].power_kw == pytest.approx(5.0)
    assert by_id["bms.eg2"].status == "NOT_CHECKED"


def _eg3_request() -> PowerFlowRequest:
    network = GridNetwork(
        network_id="grid.eg3.industrial",
        frequency_hz=50.0,
        buses=[
            GridBus(bus_id="mv", nominal_voltage_kv=20.0),
            GridBus(bus_id="lv", nominal_voltage_kv=0.4, min_vm_pu=0.95, max_vm_pu=1.05),
        ],
        transformers=[
            GridTransformer2W(
                transformer_id="trafo.eg3",
                hv_bus="mv",
                lv_bus="lv",
                rated_power_mva=0.63,
                hv_voltage_kv=20.0,
                lv_voltage_kv=0.4,
                short_circuit_voltage_percent=6.0,
                copper_loss_voltage_percent=1.2,
                iron_loss_kw=1.0,
                no_load_current_percent=0.3,
                max_loading_percent=100.0,
            )
        ],
        loads=[
            GridLoad(load_id="motor.eg3.1", bus_id="lv", p_mw=0.18, q_mvar=0.09),
            GridLoad(load_id="motor.eg3.2", bus_id="lv", p_mw=0.12, q_mvar=0.06),
            GridLoad(load_id="aux.eg3", bus_id="lv", p_mw=0.05, q_mvar=0.015),
        ],
        generators=[
            GridGenerator(
                generator_id="pv.eg3",
                bus_id="lv",
                kind="STATIC_GENERATOR",
                p_mw=0.10,
                q_mvar=0.0,
            )
        ],
        storage=[
            GridStorage(
                storage_id="bess.eg3",
                bus_id="lv",
                p_mw=-0.05,
                q_mvar=0.0,
                energy_capacity_mwh=0.2,
                soc_fraction=0.6,
            )
        ],
        external_grids=[
            GridExternalGrid(
                external_grid_id="utility.eg3",
                bus_id="mv",
                voltage_pu=1.0,
            )
        ],
        source="E-G3 INDUSTRIAL GOLDEN FIXTURE",
    )
    return PowerFlowRequest(
        study_id="study.eg3",
        network=network,
        method="AC_NR",
    )


def test_e_g3_industrial_transformer_voltage_loading_and_balance():
    result = run_pandapower_power_flow(_eg3_request())

    assert result.status == "CONVERGED"
    assert result.converged is True
    assert result.active_power_balance_residual_mw is not None
    assert abs(result.active_power_balance_residual_mw) < 1e-9
    assert result.reactive_power_balance_residual_mvar is not None
    assert abs(result.reactive_power_balance_residual_mvar) < 1e-9

    lv = next(bus for bus in result.buses if bus.bus_id == "lv")
    assert lv.within_voltage_limits is True
    assert 0.95 <= lv.voltage_pu <= 1.05

    trafo = next(
        branch
        for branch in result.branches
        if branch.element_id == "trafo.eg3"
    )
    assert trafo.element_type == "TRANSFORMER"
    assert trafo.loading_percent is not None
    assert 0 < trafo.loading_percent < 100
    assert trafo.within_loading_limit is True
    assert trafo.active_loss_mw is not None
    assert trafo.active_loss_mw > 0


def test_e_g3_storage_sign_convention_reduces_grid_import_when_discharging():
    with_bess = run_pandapower_power_flow(_eg3_request())

    request = _eg3_request()
    without_bess_network = request.network.model_copy(update={"storage": []})
    without_bess = run_pandapower_power_flow(
        PowerFlowRequest(
            study_id="study.eg3.no_bess",
            network=without_bess_network,
            method="AC_NR",
        )
    )

    supply_with = -next(bus for bus in with_bess.buses if bus.bus_id == "mv").p_mw
    supply_without = -next(bus for bus in without_bess.buses if bus.bus_id == "mv").p_mw

    assert supply_with < supply_without
