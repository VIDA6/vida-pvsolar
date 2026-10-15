"""Unified Engineering Pipeline orchestration over existing Vida services."""
from __future__ import annotations

from datetime import datetime, timezone

from .. import __version__
from ..platform.engineering_pipeline import (
    PipelineStageResult,
    UnifiedEngineeringPipelineRequest,
    UnifiedEngineeringPipelineResult,
)
from ..platform.evidence import canonical_from_evidence
from ..platform.package import EngineeringPackage
from ..platform.reproducibility import (
    ArtifactReference,
    EngineSnapshot,
    ResultReference,
    StudyManifest,
    sha256_bytes,
    sha256_structured,
)
from ..platform.workflow import compile_design
from .diagram import diagram_from_grid_network, diagram_from_topology, diagram_json
from .engineering_report import engineering_package_markdown
from .rooftop_intelligence import analyze_rooftop


def _stage(
    stage: str,
    status: str,
    *,
    reason_code: str | None = None,
    reason: str | None = None,
    reference: str | None = None,
) -> PipelineStageResult:
    return PipelineStageResult(
        stage=stage,
        status=status,
        reason_code=reason_code,
        reason=reason,
        reference=reference,
    )


def _has_geometry(req: UnifiedEngineeringPipelineRequest) -> bool:
    return (
        req.rooftop is not None
        or (req.design is not None and req.design.layout is not None)
    )


def _location_known(req: UnifiedEngineeringPipelineRequest) -> bool:
    return (
        req.latitude is not None
        or bool(req.site_reference)
        or _has_geometry(req)
    )


def _package_summaries(package: dict | None):
    if not package:
        return None, None, None, None, None, None
    sections = package.get("sections") or {}
    layout = sections.get("06_geometry_layout")
    electrical = {
        key: sections[key]
        for key in (
            "01_executive_summary",
            "07_module_selection",
            "08_inverter_selection",
            "09_string_design",
            "10_mppt_assignment",
            "13_loss_analysis",
            "14_pv_physics",
            "18_yield",
        )
        if key in sections
    } or None
    hourly_simulation = sections.get("15_hourly_simulation")
    if hourly_simulation is not None:
        # Preserve both public summary shapes:
        # - flat access for current callers, e.g. simulation_summary["interval_count"]
        # - sectioned access for backward-compatible callers, e.g.
        #   simulation_summary["15_hourly_simulation"]["interval_count"]
        simulation = dict(hourly_simulation)
        simulation["15_hourly_simulation"] = dict(hourly_simulation)
        for key in ("16_energy_flow", "19_reliability", "20_resilience"):
            if key in sections:
                simulation[key] = sections[key]
    else:
        simulation = {
            key: sections[key]
            for key in ("16_energy_flow", "19_reliability", "20_resilience")
            if key in sections
        } or None
    finance = sections.get("21_financial_analysis")
    bom = sections.get("30_bom")
    boq = sections.get("31_boq")
    return layout, electrical, simulation, finance, bom, boq


def run_engineering_pipeline(
    req: UnifiedEngineeringPipelineRequest,
) -> UnifiedEngineeringPipelineResult:
    now = datetime.now(timezone.utc)
    stages: list[PipelineStageResult] = []
    blockers: list[str] = []
    warnings: list[str] = []
    evidence = []
    input_hashes = {"pipeline_request": sha256_structured(req)}
    source_references: list[str] = []
    if req.site_reference:
        source_references.append(req.site_reference)

    layout_summary = None
    electrical_summary = None
    simulation_summary = None
    financial_summary = None
    bom_summary = None
    boq_summary = None
    package = None
    package_model: EngineeringPackage | None = None
    package_ref = None
    report_ref = None
    diagram_refs: list[ArtifactReference] = []
    manifest_results: list[ResultReference] = []
    manifest_engines: list[EngineSnapshot] = []

    if not _location_known(req):
        blockers.append("REQUEST_LOCATION")
        stages.append(_stage(
            "LOCATION",
            "BLOCKED",
            reason_code="REQUEST_LOCATION",
            reason="No coordinates, site reference, or explicit site/roof geometry were supplied.",
        ))
    elif req.latitude is not None:
        stages.append(_stage(
            "LOCATION",
            "SUCCESS",
            reference=f"coordinate:{req.latitude:.8f},{req.longitude:.8f}",
        ))
        source_references.append(
            f"coordinate:{req.latitude:.8f},{req.longitude:.8f}"
        )
    elif req.site_reference:
        stages.append(_stage("LOCATION", "SUCCESS", reference=req.site_reference))
    else:
        stages.append(_stage(
            "LOCATION",
            "PARTIAL",
            reason_code="EXPLICIT_GEOMETRY_WITHOUT_GEOGRAPHIC_LOCATION",
            reason=(
                "Explicit geometry is sufficient for local geometric/electrical work, "
                "but provider/weather geolocation is unavailable."
            ),
        ))
        warnings.append("GEOGRAPHIC_LOCATION_NOT_PROVIDED")

    if req.rooftop is not None:
        rooftop = analyze_rooftop(req.rooftop)
        input_hashes["rooftop_request"] = sha256_structured(req.rooftop)
        evidence.extend(rooftop.canonical_evidence)
        layout_summary = {
            "state": rooftop.state,
            "gross_area_m2": rooftop.gross_area_m2,
            "usable_area_m2": rooftop.usable_area_m2,
            "selected_orientation": rooftop.selected_orientation,
            "selected_module_count": rooftop.selected_module_count,
            "selected_dc_capacity_kw": rooftop.selected_dc_capacity_kw,
            "dc_capacity_status": rooftop.dc_capacity_status,
            "selection_reason": rooftop.selection_reason,
        }
        if rooftop.state == "BLOCKED":
            stages.append(_stage(
                "ROOFTOP_LAYOUT",
                "BLOCKED",
                reason_code="ROOFTOP_BLOCKED",
                reason="; ".join(rooftop.blockers) or "Rooftop analysis blocked.",
            ))
            blockers.extend(rooftop.blockers)
        elif rooftop.state == "PARTIAL":
            stages.append(_stage(
                "ROOFTOP_LAYOUT",
                "PARTIAL",
                reason_code="ROOFTOP_PARTIAL",
                reason="Rooftop analysis completed with unresolved evidence/inputs.",
            ))
        else:
            stages.append(_stage("ROOFTOP_LAYOUT", "SUCCESS"))
        warnings.extend(rooftop.warnings)
    elif _has_geometry(req):
        stages.append(_stage(
            "ROOFTOP_LAYOUT",
            "SKIPPED",
            reason_code="DESIGN_COMPILER_GEOMETRY",
            reason="Geometry is supplied through DesignRequirements rather than Rooftop Intelligence v2.",
        ))
    else:
        stages.append(_stage(
            "ROOFTOP_LAYOUT",
            "SKIPPED",
            reason_code="NO_ROOFTOP_GEOMETRY",
            reason="No rooftop geometry was supplied.",
        ))

    design_output = None
    if req.design is not None:
        input_hashes["design_requirements"] = sha256_structured(req.design)
        for record in req.design.evidence:
            evidence.append(canonical_from_evidence(record))
            if record.source_reference:
                source_references.append(record.source_reference)
        design_output = compile_design(req.design)
        package = design_output.get("engineering_package")
        if package is not None:
            package_model = EngineeringPackage.model_validate(package)
            declared_engine_ids = sorted(
                {
                    str(item["engine_id"])
                    for item in package_model.calculation_register
                    if item.get("engine_id")
                }
            )
            manifest_engines = [
                EngineSnapshot(
                    engine_id=engine_id,
                    distribution="vida-pvsolar",
                    version=__version__,
                    role="SOLVER",
                    source="Vida native engineering pipeline",
                )
                for engine_id in declared_engine_ids
            ]
            package_ref = ArtifactReference(
                artifact_id=f"engineering-package.{req.project_id}.r{req.design.revision}",
                storage_mode="HASH_ONLY",
                sha256=sha256_structured(package),
                media_type="application/json",
            )
            manifest_results.append(ResultReference(
                artifact=package_ref,
                result_state=str(package.get("status") or design_output.get("status")),
            ))
            (
                compiler_layout,
                electrical_summary,
                simulation_summary,
                financial_summary,
                bom_summary,
                boq_summary,
            ) = _package_summaries(package)
            if layout_summary is None:
                layout_summary = compiler_layout

            if package_model.topology.components:
                topology_diagram = diagram_from_topology(
                    package_model.topology,
                    diagram_id=(
                        f"diagram.topology.{req.project_id}."
                        f"r{req.design.revision}"
                    ),
                    source_reference=package_ref.artifact_id,
                    title=f"Engineering Topology — {req.project_id}",
                )
                topology_bytes = diagram_json(topology_diagram).encode("utf-8")
                topology_ref = ArtifactReference(
                    artifact_id=topology_diagram.diagram_id,
                    storage_mode="HASH_ONLY",
                    sha256=sha256_bytes(topology_bytes),
                    media_type="application/json",
                )
                diagram_refs.append(topology_ref)
                manifest_results.append(ResultReference(
                    artifact=topology_ref,
                    result_state="GENERATED",
                ))

        design_status = design_output.get("status")
        if design_status == "BLOCKED":
            stages.append(_stage(
                "ELECTRICAL_DESIGN",
                "BLOCKED",
                reason_code="DESIGN_COMPILER_BLOCKED",
                reason="Design compiler returned BLOCKED.",
                reference=package_ref.artifact_id if package_ref else None,
            ))
            blockers.append("DESIGN_COMPILER_BLOCKED")
        elif electrical_summary is not None:
            stages.append(_stage(
                "ELECTRICAL_DESIGN",
                "SUCCESS" if design_status == "SUCCESS" else "PARTIAL",
                reason_code=None if design_status == "SUCCESS" else "PACKAGE_PARTIAL",
                reason=None if design_status == "SUCCESS" else (
                    "Electrical design exists but the EngineeringPackage retains NOT_CHECKED domains."
                ),
                reference=package_ref.artifact_id if package_ref else None,
            ))
        else:
            stages.append(_stage(
                "ELECTRICAL_DESIGN",
                "NOT_CHECKED",
                reason_code="NO_ELECTRICAL_SUMMARY",
                reason="Design execution did not produce a usable electrical summary.",
            ))

        if simulation_summary is not None:
            stages.append(_stage("SIMULATION", "SUCCESS"))
        else:
            stages.append(_stage(
                "SIMULATION",
                "NOT_CHECKED",
                reason_code="SIMULATION_NOT_EXECUTED",
                reason="No hourly simulation result exists; no 8760 result is claimed.",
            ))
        if financial_summary is not None:
            stages.append(_stage("FINANCE", "SUCCESS"))
        else:
            stages.append(_stage(
                "FINANCE",
                "NOT_CHECKED",
                reason_code="FINANCE_NOT_EXECUTED",
                reason="No finance result exists; NPV/LCOE/IRR are not invented.",
            ))
        if bom_summary is not None or boq_summary is not None:
            stages.append(_stage(
                "BOM_BOQ",
                "SUCCESS",
                reference=package_ref.artifact_id if package_ref else None,
            ))
        else:
            stages.append(_stage(
                "BOM_BOQ",
                "NOT_CHECKED",
                reason_code="NO_TOPOLOGY_QUANTITIES",
                reason="No BOM/BOQ quantities were generated from the selected topology.",
            ))
    else:
        stages.extend([
            _stage(
                "ELECTRICAL_DESIGN",
                "SKIPPED",
                reason_code="NO_DESIGN_REQUIREMENTS",
                reason="DesignRequirements were not supplied.",
            ),
            _stage(
                "SIMULATION",
                "SKIPPED",
                reason_code="NO_DESIGN_REQUIREMENTS",
                reason="No design/simulation request was supplied.",
            ),
            _stage(
                "FINANCE",
                "SKIPPED",
                reason_code="NO_FINANCE_ASSUMPTIONS",
                reason="No finance assumptions were supplied.",
            ),
            _stage(
                "BOM_BOQ",
                "SKIPPED",
                reason_code="NO_SELECTED_TOPOLOGY",
                reason="No selected engineering topology exists.",
            ),
        ])

    if req.grid_network is not None:
        input_hashes["grid_network"] = sha256_structured(req.grid_network)
        diagram = diagram_from_grid_network(req.grid_network)
        rendered = diagram_json(diagram).encode("utf-8")
        ref = ArtifactReference(
            artifact_id=diagram.diagram_id,
            storage_mode="HASH_ONLY",
            sha256=sha256_bytes(rendered),
            media_type="application/json",
        )
        diagram_refs.append(ref)
        manifest_results.append(ResultReference(
            artifact=ref,
            result_state="GENERATED",
        ))

    if diagram_refs:
        stages.append(_stage(
            "DIAGRAMS",
            "SUCCESS",
            reference=diagram_refs[0].artifact_id,
        ))
    else:
        stages.append(_stage(
            "DIAGRAMS",
            "SKIPPED",
            reason_code="NO_DIAGRAM_SOURCE_MODEL",
            reason=(
                "No canonical package topology or GridNetwork was available; "
                "no diagram is invented."
            ),
        ))

    if package_model is not None:
        report_markdown = engineering_package_markdown(package_model)
        report_ref = ArtifactReference(
            artifact_id=(
                f"engineering-report.{req.project_id}."
                f"r{package_model.revision}"
            ),
            storage_mode="HASH_ONLY",
            sha256=sha256_bytes(report_markdown.encode("utf-8")),
            media_type="text/markdown",
        )
        manifest_results.append(ResultReference(
            artifact=report_ref,
            result_state=package_model.status,
        ))
        stages.append(_stage(
            "ENGINEERING_REPORT",
            "SUCCESS" if package_model.status == "SUCCESS" else "PARTIAL",
            reason_code=(
                None
                if package_model.status == "SUCCESS"
                else "REPORT_REFLECTS_PACKAGE_LIMITATIONS"
            ),
            reason=(
                None
                if package_model.status == "SUCCESS"
                else "Report is generated from a PARTIAL/BLOCKED package and preserves its limitations."
            ),
            reference=report_ref.artifact_id,
        ))
    else:
        stages.append(_stage(
            "ENGINEERING_REPORT",
            "NOT_CHECKED",
            reason_code="NO_ENGINEERING_PACKAGE",
            reason="No canonical EngineeringPackage exists; no report is generated.",
        ))

    if blockers:
        state = "BLOCKED"
    elif report_ref is not None:
        state = "REPORT_READY"
    elif financial_summary is not None:
        state = "FINANCE_READY"
    elif simulation_summary is not None:
        state = "SIMULATION_READY"
    elif electrical_summary is not None:
        state = "ELECTRICAL_READY"
    elif layout_summary is not None:
        state = "LAYOUT_READY"
    elif _has_geometry(req):
        state = "GEOMETRY_READY"
    elif _location_known(req):
        state = "READY_FOR_GEOMETRY"
    else:
        state = "INPUT_REQUIRED"

    # There is intentionally no composite confidence formula in Phase 15.
    if any(item.confidence is not None for item in evidence):
        warnings.append("NO_COMPOSITE_CONFIDENCE_SCORE")
    validation_status = (
        "BLOCKED"
        if state == "BLOCKED"
        else "EXECUTED_WITH_LIMITATIONS"
        if warnings
        else "EXECUTED"
    )

    manifest = StudyManifest(
        study_id=req.study_id,
        project_id=req.project_id,
        revision=1,
        lifecycle_state="DRAFT",
        study_type="UNIFIED_ENGINEERING_PIPELINE",
        study_fidelity="ORCHESTRATED_EXISTING_ENGINES",
        created_at=now,
        executed_at=now,
        input_hashes=input_hashes,
        assumptions=list(req.design.assumptions) if req.design is not None else [],
        engines=manifest_engines,
        results=manifest_results,
        validation_status=validation_status,
        maturity_status=state,
        source_references=sorted(set(source_references)),
    )
    manifest_ref = ArtifactReference(
        artifact_id=f"study-manifest.{req.study_id}.r1",
        storage_mode="HASH_ONLY",
        sha256=sha256_structured(manifest),
        media_type="application/json",
    )

    return UnifiedEngineeringPipelineResult(
        study_id=req.study_id,
        project_id=req.project_id,
        site_reference=req.site_reference,
        state=state,
        stages=stages,
        blockers=list(dict.fromkeys(blockers)),
        warnings=list(dict.fromkeys(warnings)),
        evidence=evidence,
        confidence=None,
        layout_summary=layout_summary,
        electrical_summary=electrical_summary,
        simulation_summary=simulation_summary,
        financial_summary=financial_summary,
        bom_summary=bom_summary,
        boq_summary=boq_summary,
        engineering_package=package,
        engineering_package_reference=package_ref,
        diagram_references=diagram_refs,
        report_reference=report_ref,
        study_manifest=manifest,
        study_manifest_reference=manifest_ref,
    )
