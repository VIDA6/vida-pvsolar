from __future__ import annotations

from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from app.platform.models import DesignRequirements
from app.services.diagram import diagram_from_topology
from app.services.engineering_pipeline import run_engineering_pipeline
from app.services.engineering_report import engineering_package_markdown
from app.platform.package import EngineeringPackage
from test_platform_workflow import rooftop_requirements


def _stage(result, name: str):
    return next(stage for stage in result.stages if stage.stage == name)


def test_pipeline_without_location_or_geometry_fails_closed():
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.missing",
            project_id="project.missing",
        )
    )
    assert result.state == "BLOCKED"
    assert "REQUEST_LOCATION" in result.blockers
    assert _stage(result, "LOCATION").status == "BLOCKED"
    assert _stage(result, "SIMULATION").status == "SKIPPED"
    assert _stage(result, "FINANCE").status == "SKIPPED"
    assert result.engineering_package is None
    assert result.report_reference is None
    assert result.diagram_references == []
    assert result.study_manifest.validation_status == "BLOCKED"


def test_real_design_compiler_flows_to_package_diagram_report_and_manifest():
    design = DesignRequirements(**rooftop_requirements())
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.real",
            project_id=design.project_id,
            site_reference="site:roof-project",
            design=design,
        )
    )

    assert result.state == "REPORT_READY"
    assert result.engineering_package is not None
    assert result.engineering_package_reference is not None
    assert result.report_reference is not None
    assert result.report_reference.media_type == "text/markdown"
    assert result.diagram_references
    assert any(
        ref.artifact_id.startswith("diagram.topology.")
        for ref in result.diagram_references
    )

    assert _stage(result, "ELECTRICAL_DESIGN").status in {"SUCCESS", "PARTIAL"}
    assert _stage(result, "SIMULATION").status == "NOT_CHECKED"
    assert _stage(result, "FINANCE").status == "SUCCESS"
    assert _stage(result, "BOM_BOQ").status == "SUCCESS"
    assert _stage(result, "DIAGRAMS").status == "SUCCESS"
    assert _stage(result, "ENGINEERING_REPORT").status == "PARTIAL"

    artifact_ids = {
        item.artifact.artifact_id for item in result.study_manifest.results
    }
    assert result.engineering_package_reference.artifact_id in artifact_ids
    assert result.report_reference.artifact_id in artifact_ids
    assert result.diagram_references[0].artifact_id in artifact_ids

    # The compiler used a specific-yield basis, not an hourly simulation.
    assert result.simulation_summary is None
    assert result.financial_summary is not None
    assert "npv" in result.financial_summary


def test_pipeline_report_is_deterministic_presentation_not_new_calculation():
    design = DesignRequirements(**rooftop_requirements())
    first = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.det.1",
            project_id=design.project_id,
            site_reference="site:roof-project",
            design=design,
        )
    )
    second = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.det.2",
            project_id=design.project_id,
            site_reference="site:roof-project",
            design=design,
        )
    )
    assert first.report_reference.sha256 == second.report_reference.sha256

    package = EngineeringPackage.model_validate(first.engineering_package)
    report = engineering_package_markdown(package)
    assert "# Engineering Report" in report
    assert "21_financial_analysis" in report
    assert "Construction ready: **false**" in report


def test_missing_finance_does_not_invent_npv_but_report_can_present_partial_package():
    raw = rooftop_requirements()
    raw.pop("finance")
    design = DesignRequirements(**raw)
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.no-finance",
            project_id=design.project_id,
            site_reference="site:roof-project",
            design=design,
        )
    )
    assert result.state == "REPORT_READY"
    assert _stage(result, "FINANCE").status == "NOT_CHECKED"
    assert result.financial_summary is None
    assert result.report_reference is not None
    assert "21_financial_analysis" not in result.engineering_package["sections"]


def test_topology_diagram_uses_only_canonical_components_and_connections():
    design = DesignRequirements(**rooftop_requirements())
    result = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id="study.pipeline.diagram",
            project_id=design.project_id,
            site_reference="site:roof-project",
            design=design,
        )
    )
    package = EngineeringPackage.model_validate(result.engineering_package)
    diagram = diagram_from_topology(
        package.topology,
        diagram_id="diagram.fixture.pipeline",
        source_reference=result.engineering_package_reference.artifact_id,
        title="Pipeline topology",
    )

    source_ids = {component.instance_id for component in package.topology.components}
    diagram_source_ids = {
        node.engineering_reference.split(":", 1)[1]
        for node in diagram.nodes
    }
    assert diagram_source_ids == source_ids
    assert not {"BREAKER", "SWITCH", "METER"} & {node.type for node in diagram.nodes}
    assert len(diagram.edges) == len(package.topology.connections)
