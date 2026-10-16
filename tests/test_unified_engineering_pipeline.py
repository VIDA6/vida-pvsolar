from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from app.platform.grid import GridBus, GridExternalGrid, GridNetwork
from app.platform.models import DesignRequirements
from app.services.engineering_pipeline import run_engineering_pipeline
from test_platform_workflow import rooftop_requirements


def _request_from_raw(raw: dict, *, study_id: str = "study.pipeline.1"):
    design = DesignRequirements(**raw)
    return UnifiedEngineeringPipelineRequest(
        study_id=study_id,
        project_id=design.project_id,
        design=design,
    )


def test_empty_pipeline_fails_closed_requesting_location():
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.empty",
            project_id="project.empty",
        )
    )
    assert result.state == "BLOCKED"
    assert "REQUEST_LOCATION" in result.blockers
    assert result.report_reference is None
    assert result.engineering_package is None
    assert result.study_manifest.validation_status == "BLOCKED"
    assert result.study_manifest_reference.sha256


def test_existing_design_compiler_finance_and_bom_flow_into_pipeline():
    result = run_engineering_pipeline(_request_from_raw(rooftop_requirements()))

    assert result.state == "REPORT_READY"
    assert result.engineering_package is not None
    assert result.engineering_package_reference is not None
    assert result.electrical_summary is not None
    assert result.financial_summary is not None
    assert "npv" in result.financial_summary
    assert result.bom_summary
    assert result.boq_summary is None
    assert result.report_reference is not None
    assert result.report_reference.media_type == "text/markdown"

    result_refs = {
        item.artifact.artifact_id
        for item in result.study_manifest.results
    }
    assert result.engineering_package_reference.artifact_id in result_refs
    assert (
        result.study_manifest.input_hashes["design_requirements"]
        == result.engineering_package["input_hash"]
    )


def test_no_finance_assumptions_never_invent_financial_result():
    raw = rooftop_requirements()
    raw.pop("finance")
    result = run_engineering_pipeline(
        _request_from_raw(raw, study_id="study.no-finance")
    )

    assert result.state == "REPORT_READY"
    assert result.financial_summary is None
    assert not any(
        "npv" in str(value).lower()
        for value in [result.financial_summary]
        if value is not None
    )
    finance_stage = next(stage for stage in result.stages if stage.stage == "FINANCE")
    assert finance_stage.status == "NOT_CHECKED"
    assert finance_stage.reason_code == "FINANCE_NOT_EXECUTED"


def test_partial_hourly_simulation_reaches_simulation_ready_but_not_finance():
    raw = rooftop_requirements()
    raw.pop("specific_yield_kwh_per_kwp")
    raw.pop("finance")
    timestamps = [
        datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        for i in range(24)
    ]
    raw["simulation"] = {
        "timestamps": timestamps,
        "pv_ac_kw": [8.0 if 8 <= t.hour < 16 else 0.0 for t in timestamps],
        "load_kw": [2.0] * 24,
        "grid_connected": True,
        "strategy": "SELF_CONSUMPTION",
        "time_basis": "PARTIAL",
        "timezone": "UTC",
        "input_source": "synthetic pipeline test",
    }
    raw["simulation_reference_dc_kwp"] = 19.8

    result = run_engineering_pipeline(
        _request_from_raw(raw, study_id="study.simulation")
    )
    assert result.state == "REPORT_READY"
    assert result.simulation_summary is not None
    assert result.financial_summary is None
    sim_stage = next(stage for stage in result.stages if stage.stage == "SIMULATION")
    assert sim_stage.status == "SUCCESS"


def test_grid_network_generates_hash_only_diagram_reference_without_fake_report():
    network = GridNetwork(
        network_id="grid.pipeline",
        buses=[GridBus(bus_id="b1", nominal_voltage_kv=20)],
        external_grids=[
            GridExternalGrid(external_grid_id="utility", bus_id="b1")
        ],
        source="synthetic fixture",
    )
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.grid",
            project_id="project.grid",
            site_reference="site:grid-fixture",
            grid_network=network,
        )
    )

    assert result.state == "READY_FOR_GEOMETRY"
    assert len(result.diagram_references) == 1
    assert result.diagram_references[0].storage_mode == "HASH_ONLY"
    assert result.report_reference is None
    manifest_ids = {
        item.artifact.artifact_id
        for item in result.study_manifest.results
    }
    assert result.diagram_references[0].artifact_id in manifest_ids


def test_project_id_mismatch_is_rejected_before_execution():
    design = DesignRequirements(**rooftop_requirements())
    with pytest.raises(ValueError, match="design.project_id"):
        UnifiedEngineeringPipelineRequest(
            study_id="study.bad",
            project_id="other-project",
            design=design,
        )


def test_manifest_snapshots_exact_engines_declared_by_package():
    result = run_engineering_pipeline(
        _request_from_raw(rooftop_requirements(), study_id="study.engine-provenance")
    )

    assert result.engineering_package is not None
    calculations = result.engineering_package["calculation_register"]
    declared = sorted({item["engine_id"] for item in calculations})
    snapshotted = sorted(item.engine_id for item in result.study_manifest.engines)

    assert declared
    assert snapshotted == declared
    assert all(item.version for item in result.study_manifest.engines)
    assert all(item.distribution for item in result.study_manifest.engines)
    assert all(item.role == "SOLVER" for item in result.study_manifest.engines)


def test_blocked_pipeline_without_engineering_package_does_not_claim_solver_engines():
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.engine-provenance.blocked",
            project_id="project.engine-provenance.blocked",
        )
    )

    assert result.engineering_package is None
    assert result.study_manifest.engines == []
