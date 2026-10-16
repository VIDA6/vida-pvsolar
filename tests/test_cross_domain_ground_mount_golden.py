from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.cross_domain import GroundMountCrossDomainRequest
from app.platform.foundations import Connection, Topology, TopologyComponent
from app.platform.meteorology import AirDensityRequest
from app.services.cross_domain import run_ground_mount_cross_domain_golden
from app.services.meteorology import create_weather_provenance


UTC = timezone.utc


def _weather_provenance():
    return create_weather_provenance(
        provenance_id="weather.cross.golden",
        provider="SYNTHETIC_PROVIDER",
        dataset="SYNTHETIC_DESIGN_WEATHER",
        dataset_version="1.0",
        latitude_deg=35.7,
        longitude_deg=51.4,
        timezone_name="UTC",
        period_start=datetime(2025, 1, 1, tzinfo=UTC),
        period_end=datetime(2026, 1, 1, tzinfo=UTC),
        resolution="1h",
        retrieved_at=datetime(2026, 10, 6, tzinfo=UTC),
        transformations=["selected explicit golden design condition"],
        raw_payload={"wind_speed_m_s": 20.0},
        normalized_payload={"wind_speed_m_s": 20.0},
    )


def _topology() -> Topology:
    return Topology(
        components=[
            TopologyComponent(
                instance_id="pv.modules",
                kind="MODULE",
                quantity=20,
                power_kw=0.55,
            ),
            TopologyComponent(
                instance_id="pv.inverter",
                kind="INVERTER",
                quantity=1,
                power_kw=10.0,
                voltage_v=400.0,
            ),
            TopologyComponent(
                instance_id="cable.dc",
                kind="CABLE",
                quantity=2,
                length_m=30.0,
            ),
            TopologyComponent(
                instance_id="cable.ac",
                kind="CABLE",
                quantity=1,
                length_m=15.0,
            ),
            TopologyComponent(
                instance_id="grid",
                kind="GRID",
                quantity=1,
                voltage_v=400.0,
            ),
        ],
        connections=[
            Connection(
                from_id="pv.modules",
                to_id="cable.dc",
                circuit="DC",
            ),
            Connection(
                from_id="cable.dc",
                to_id="pv.inverter",
                circuit="DC",
            ),
            Connection(
                from_id="pv.inverter",
                to_id="cable.ac",
                circuit="LV_AC",
            ),
            Connection(
                from_id="cable.ac",
                to_id="grid",
                circuit="LV_AC",
            ),
        ],
    )


def _request(
    *,
    allowable_bearing_pressure_pa: float | None = 100_000.0,
    dead_weight_per_support_n: float = 5000.0,
    uplift_pressure_coefficient: float = 0.8,
    revision: int = 1,
) -> GroundMountCrossDomainRequest:
    return GroundMountCrossDomainRequest(
        project_id="project.cross.groundmount",
        revision=revision,
        weather_provenance=_weather_provenance(),
        air_density_input=AirDensityRequest(
            temperature_c=25.0,
            pressure_pa=101325.0,
            relative_humidity_fraction=0.5,
        ),
        design_wind_speed_m_s=20.0,
        design_wind_speed_reference="wind.design.explicit",
        uplift_pressure_coefficient=uplift_pressure_coefficient,
        uplift_pressure_coefficient_reference="wind.cp.explicit",
        table_width_m=4.0,
        table_length_m=3.0,
        table_count=10,
        left_support_x_m=0.5,
        right_support_x_m=3.5,
        dead_weight_per_support_n=dead_weight_per_support_n,
        dead_weight_reference="structure.deadweight.explicit",
        footing_width_m=0.5,
        footing_length_m=0.5,
        allowable_bearing_pressure_pa=allowable_bearing_pressure_pa,
        foundation_design_basis="Synthetic golden allowable bearing basis",
        foundation_reference="geotech.allowable.explicit",
        topology=_topology(),
        topology_reference="topology.cross.explicit",
    )


def test_cross_domain_golden_closes_weather_to_foundation_boq_diagram_report():
    result = run_ground_mount_cross_domain_golden(_request())

    assert result.state == "GOLDEN_COMPLETE"
    assert result.blockers == []
    assert result.warnings == []
    assert result.construction_ready is False

    expected_q = (
        0.5
        * result.air_density.density_kg_m3
        * 20.0**2
    )
    assert result.velocity_pressure_pa == pytest.approx(expected_q)
    assert result.uplift_pressure_pa == pytest.approx(expected_q * 0.8)

    expected_total_uplift = result.uplift_pressure_pa * 4.0 * 3.0
    assert result.table_uplift.total_uplift_n == pytest.approx(
        expected_total_uplift
    )
    assert result.table_uplift.left_support_uplift_demand_n == pytest.approx(
        expected_total_uplift / 2.0
    )
    assert result.table_uplift.right_support_uplift_demand_n == pytest.approx(
        expected_total_uplift / 2.0
    )

    expected_net = (
        5000.0
        - result.table_uplift.left_support_uplift_demand_n
    )
    assert result.net_left_support_compression_n == pytest.approx(expected_net)
    assert result.net_right_support_compression_n == pytest.approx(expected_net)

    assert result.left_foundation is not None
    assert result.right_foundation is not None
    assert result.left_foundation.status == "PASS"
    assert result.right_foundation.status == "PASS"
    assert result.left_foundation.applied_bearing_pressure_pa == pytest.approx(
        expected_net / 0.25
    )
    assert result.left_foundation.source_reference_ids == [
        "geotech.allowable.explicit",
        "structure.deadweight.explicit",
        "project.cross.groundmount.cross.uplift",
    ]


def test_cross_domain_boq_is_only_explicit_projection_from_inputs_and_topology():
    result = run_ground_mount_cross_domain_golden(_request())
    rows = {row.instance_id: row for row in result.boq}

    assert rows["foundation.left"].quantity == pytest.approx(10.0)
    assert rows["foundation.left"].unit == "each"
    assert rows["foundation.right"].quantity == pytest.approx(10.0)
    assert rows["pv.table"].quantity == pytest.approx(10.0)

    assert rows["cable.dc"].quantity == pytest.approx(60.0)
    assert rows["cable.dc"].unit == "m"
    assert rows["cable.ac"].quantity == pytest.approx(15.0)
    assert rows["cable.ac"].unit == "m"

    assert set(rows) == {
        "foundation.left",
        "foundation.right",
        "pv.table",
        "cable.dc",
        "cable.ac",
    }


def test_cross_domain_diagram_and_report_are_deterministic_and_source_linked():
    first = run_ground_mount_cross_domain_golden(_request())
    second = run_ground_mount_cross_domain_golden(_request())

    assert (
        first.engineering_flow_diagram.model_dump(mode="json")
        == second.engineering_flow_diagram.model_dump(mode="json")
    )
    assert first.report_markdown == second.report_markdown

    diagram = first.engineering_flow_diagram
    assert diagram.type == "GENERIC_ENGINEERING_FLOW"
    assert len(diagram.nodes) == 7
    assert len(diagram.edges) == 6
    assert diagram.metadata.source_reference == f"input-sha256:{first.input_hash}"

    assert "Weather / Wind" in first.report_markdown
    assert "Foundation screening" in first.report_markdown
    assert "Construction ready: **false**" in first.report_markdown
    assert "No structural-code coefficient" in first.report_markdown

    assert first.source_references == sorted([
        "geotech.allowable.explicit",
        "structure.deadweight.explicit",
        "topology.cross.explicit",
        "weather.cross.golden",
        "wind.cp.explicit",
        "wind.design.explicit",
    ])


def test_cross_domain_missing_bearing_limit_remains_partial_not_checked():
    result = run_ground_mount_cross_domain_golden(
        _request(allowable_bearing_pressure_pa=None)
    )

    assert result.state == "PARTIAL"
    assert result.blockers == []
    assert "FOUNDATION_BEARING_NOT_CHECKED" in result.warnings
    assert result.left_foundation is not None
    assert result.right_foundation is not None
    assert result.left_foundation.status == "NOT_CHECKED"
    assert result.right_foundation.status == "NOT_CHECKED"
    assert "Left footing status: **NOT_CHECKED**" in result.report_markdown


def test_cross_domain_uplift_exceeding_dead_weight_blocks_bearing_screen():
    result = run_ground_mount_cross_domain_golden(
        _request(dead_weight_per_support_n=500.0)
    )

    assert result.state == "BLOCKED"
    assert any(
        item.startswith("FOUNDATION_UPLIFT_MODEL_REQUIRED")
        for item in result.blockers
    )
    assert result.net_left_support_compression_n < 0
    assert result.net_right_support_compression_n < 0
    assert result.left_foundation is None
    assert result.right_foundation is None
    assert "Left footing status: **NOT_CHECKED**" in result.report_markdown


def test_cross_domain_upstream_revision_changes_hash_and_downstream_result():
    baseline = run_ground_mount_cross_domain_golden(_request())
    changed = run_ground_mount_cross_domain_golden(
        _request(
            uplift_pressure_coefficient=1.0,
            revision=2,
        )
    )

    assert baseline.input_hash != changed.input_hash
    assert baseline.uplift_pressure_pa != changed.uplift_pressure_pa
    assert (
        baseline.table_uplift.total_uplift_n
        != changed.table_uplift.total_uplift_n
    )
    assert (
        baseline.left_foundation.applied_bearing_pressure_pa
        != changed.left_foundation.applied_bearing_pressure_pa
    )


def test_cross_domain_does_not_invent_protection_code_or_construction_approval():
    result = run_ground_mount_cross_domain_golden(_request())

    text = (
        result.report_markdown
        + " "
        + " ".join(result.engineering_flow_diagram.metadata.limitations)
    ).lower()

    assert "not a construction approval" in text
    assert "protection setting" in text
    assert "structural-code coefficient" in text
    assert result.construction_ready is False
