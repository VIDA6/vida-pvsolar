from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.platform.asset_registry import AssetHierarchyReference, CanonicalAssetIndex
from app.platform.cad import (
    CADCircle,
    CADCoordinateSystem,
    CADPoint,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.commercial_lifecycle import ProjectActivation
from app.platform.digital_twin import CanonicalTwinReference, TwinLayerReference
from app.platform.evidence import Project
from app.platform.engineering_verification import (
    EngineeringVerificationRequest,
    EngineeringVerificationRule,
    VerificationTarget,
)
from app.platform.foundations import Topology
from app.platform.integrations import (
    IncomingRequest,
    IntegrationCustomer,
    IntegrationSite,
    ProjectIntakeDraft,
)
from app.platform.lifecycle_records import AssetRegisterItem, ControlledDocument
from app.platform.models import DesignRequirements
from app.platform.package import EngineeringPackage
from app.platform.reporting import ReportArtifactReference
from app.platform.reproducibility import StudyManifest, sha256_structured
from app.platform.visual_assets import (
    CanonicalVisualReference,
    CanonicalVisualReferenceIndex,
)
from app.services import (
    asset_registry,
    cad,
    crm_service,
    digital_twin,
    visual_assets,
)
from app.services.diagram import diagram_from_topology
from app.services.engineering_pipeline import run_engineering_pipeline
from app.services.engineering_verification import (
    integrate_verification_with_knowledge_graph,
    to_professional_verification_records,
    verification_validation_evidence,
    verify_engineering_result,
)
from app.services.report_studio import build_engineering_report
from app.platform.engineering_pipeline import UnifiedEngineeringPipelineRequest
from test_platform_workflow import BATTERY, rooftop_requirements


NOW = datetime(2026, 10, 6, 13, 15, tzinfo=timezone.utc)
TENANT = "tenant.enterprise"
PROJECT_ID = "project.enterprise.pv-bess"
SITE_ID = "site.enterprise.pv-bess"
STUDY_ID = "study.enterprise.pv-bess"
INV_ID = "INV-03"
BESS_ID = "BESS-01"


def _incoming_request() -> IncomingRequest:
    return IncomingRequest(
        request_id="intake.enterprise.pv-bess",
        source="PARS_ENERGY",
        source_request_id="enterprise-pv-bess-001",
        correlation_id="corr.enterprise.pv-bess",
        customer=IntegrationCustomer(
            full_name="Enterprise PV+BESS Customer",
            company="Enterprise Synthetic Co",
            email="enterprise-pv-bess@example.test",
        ),
        site=IntegrationSite(
            site_id=SITE_ID,
            latitude_deg=35.7,
            longitude_deg=51.4,
            site_type="ROOFTOP",
        ),
        loads=[],
        bill=None,
        requirements={"project_type": "ROOFTOP", "target_dc_kwp": 19.8},
        equipment_preferences=[],
        attachments=[],
        status="VALIDATED",
        engineering_readiness="READY_FOR_ENGINEERING",
        blockers=[],
        received_at=NOW,
        raw_payload_hash="a" * 64,
        payload_hash="b" * 64,
        project_id=PROJECT_ID,
    )


def _intake(request: IncomingRequest) -> ProjectIntakeDraft:
    return ProjectIntakeDraft(
        project_id=PROJECT_ID,
        request_id=request.request_id,
        source=request.source,
        source_request_id=request.source_request_id,
        correlation_id=request.correlation_id,
        revision=1,
        customer=request.customer,
        site=request.site,
        loads=[],
        bill_record=None,
        requirements=request.requirements,
        equipment_preferences=[],
        unresolved_equipment_preferences=[],
        blockers=[],
        engineering_readiness="READY_FOR_ENGINEERING",
        created_at=NOW,
    )


def _design() -> DesignRequirements:
    raw = rooftop_requirements()
    raw["project_id"] = PROJECT_ID
    raw["modules"][0]["component_id"] = "MOD-01"
    raw["inverters"][0]["component_id"] = INV_ID
    raw["evidence"][0]["evidence_id"] = "module-datasheet.enterprise"
    raw["modules"][0]["evidence_ids"] = ["module-datasheet.enterprise"]
    raw["evidence"][1]["evidence_id"] = "inverter-datasheet.enterprise"
    raw["inverters"][0]["evidence_ids"] = ["inverter-datasheet.enterprise"]
    raw["evidence"].append(
        {
            "evidence_id": "battery-datasheet.enterprise",
            "type": "USER_INPUT",
            "source": "synthetic enterprise battery fixture",
        }
    )
    raw.pop("specific_yield_kwh_per_kwp")

    battery = dict(BATTERY)
    battery["component_id"] = BESS_ID
    battery["evidence_ids"] = ["battery-datasheet.enterprise"]

    timestamps = [
        datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        for i in range(8760)
    ]
    raw["simulation"] = {
        "timestamps": timestamps,
        "pv_ac_kw": [10.0 if 8 <= t.hour < 16 else 0.0 for t in timestamps],
        "load_kw": [1.0] * 8760,
        "critical_load_kw": [0.5] * 8760,
        "grid_connected": False,
        "strategy": "OFF_GRID_LOAD_FOLLOWING",
        "battery": battery,
        "time_basis": "CALENDAR_YEAR",
        "timezone": "UTC",
        "input_source": "synthetic enterprise PV+BESS profile",
    }
    raw["simulation_reference_dc_kwp"] = 19.8
    return DesignRequirements(**raw)


def _assets() -> CanonicalAssetIndex:
    return CanonicalAssetIndex(
        tenant_id=TENANT,
        project_id=PROJECT_ID,
        site_id=SITE_ID,
        assets=[
            AssetRegisterItem(
                asset_id="SYS-ENERGY",
                tag="SYS-ENERGY",
                asset_type="ENERGY_SYSTEM",
                baseline_id="baseline.enterprise.pv-bess.r1",
                status="DESIGN",
            ),
            AssetRegisterItem(
                asset_id=INV_ID,
                tag=INV_ID,
                asset_type="INVERTER",
                equipment_model_id=INV_ID,
                datasheet_revision="1",
                baseline_id="baseline.enterprise.pv-bess.r1",
                status="DESIGN",
            ),
            AssetRegisterItem(
                asset_id=BESS_ID,
                tag=BESS_ID,
                asset_type="BATTERY",
                equipment_model_id=BESS_ID,
                datasheet_revision="1",
                baseline_id="baseline.enterprise.pv-bess.r1",
                status="DESIGN",
            ),
        ],
    )


def test_enterprise_pv_bess_golden_connects_business_engineering_assets_and_artifacts(tmp_path):
    # CRM creates the canonical project reference from external intake.
    request = _incoming_request()
    crm = crm_service.ingest_integration_request(tmp_path / "crm.sqlite3", request)
    assert crm.project is not None
    assert crm.project.project_id == PROJECT_ID

    crm_project = crm.project.model_copy(update={"study_ids": [STUDY_ID]})
    crm_service.save_record(
        tmp_path / "crm.sqlite3",
        "PROJECT",
        crm_project,
        actor_id="engineer.enterprise",
    )

    # The same project ID enters the engineering pipeline.
    design = _design()
    pipeline = run_engineering_pipeline(
        UnifiedEngineeringPipelineRequest(
            study_id=STUDY_ID,
            project_id=PROJECT_ID,
            site_reference=SITE_ID,
            design=design,
        )
    )
    assert pipeline.project_id == PROJECT_ID
    assert pipeline.study_id == STUDY_ID
    assert pipeline.state == "REPORT_READY"
    assert pipeline.engineering_package is not None
    assert pipeline.financial_summary is not None
    assert pipeline.simulation_summary is not None

    package = EngineeringPackage.model_validate(pipeline.engineering_package)
    assert package.project_id == PROJECT_ID
    assert package.sections["15_hourly_simulation"]["interval_count"] == 8760
    assert package.sections["19_reliability"]["unserved_energy_kwh"] > 0
    assert package.sections["21_financial_analysis"]["currency"] == "TOMAN"

    # The selected engineering inverter points to the same canonical asset ID.
    assert package.sections["08_inverter_selection"]["component_id"] == INV_ID
    topology_inverter = next(
        component
        for component in package.topology.components
        if component.kind == "INVERTER"
    )
    assert topology_inverter.catalog_id == INV_ID

    # BESS is represented by the real simulation input/result, never invented.
    assert design.simulation is not None
    assert design.simulation.battery is not None
    assert design.simulation.battery.component_id == BESS_ID
    assert pipeline.simulation_summary["interval_count"] == 8760

    # Create one explicit ACTIVE project activation and build the Twin over the same IDs.
    activation = ProjectActivation(
        activation_id="activation.enterprise.pv-bess",
        project_id=PROJECT_ID,
        proposal_id="proposal.enterprise.pv-bess",
        revision=2,
        state="ACTIVE",
        acceptance_evidence_ids=["acceptance.enterprise.pv-bess"],
        activated_at=NOW,
        created_at=NOW,
        updated_at=NOW,
    )
    canonical_project = Project(
        project_id=PROJECT_ID,
        requirements_reference=request.request_id,
    )
    intake = _intake(request)
    extra_refs = [
        CanonicalTwinReference(
            reference_id=INV_ID,
            kind="ASSET",
            tenant_id=TENANT,
            project_id=PROJECT_ID,
            site_id=SITE_ID,
            study_id=STUDY_ID,
        ),
        CanonicalTwinReference(
            reference_id=BESS_ID,
            kind="ASSET",
            tenant_id=TENANT,
            project_id=PROJECT_ID,
            site_id=SITE_ID,
            study_id=STUDY_ID,
        ),
    ]
    twin_index = digital_twin.build_canonical_twin_index(
        tenant_id=TENANT,
        project=canonical_project,
        crm_project=crm_project,
        intake=intake,
        activation=activation,
        study_id=STUDY_ID,
        extra_references=extra_refs,
    )
    twin = digital_twin.create_design_twin(
        index=twin_index,
        activation=activation,
        layers=[
            TwinLayerReference(
                layer="ASSETS",
                reference_ids=[INV_ID, BESS_ID],
            )
        ],
        now=NOW,
    )
    assert twin.project_id == PROJECT_ID
    assert twin.study_id == STUDY_ID
    assert twin.site_id == SITE_ID

    registry = asset_registry.create_asset_registry(
        twin=twin,
        canonical_assets=_assets(),
        assets=[
            AssetHierarchyReference(
                asset_id="SYS-ENERGY",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                hierarchy_level="SYSTEM",
            ),
            AssetHierarchyReference(
                asset_id=INV_ID,
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                hierarchy_level="EQUIPMENT",
                parent_asset_id="SYS-ENERGY",
            ),
            AssetHierarchyReference(
                asset_id=BESS_ID,
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                hierarchy_level="EQUIPMENT",
                parent_asset_id="SYS-ENERGY",
            ),
        ],
        now=NOW,
    )
    assert {item.asset_id for item in registry.assets} == {
        "SYS-ENERGY",
        INV_ID,
        BESS_ID,
    }

    # Existing KnowledgeGraph is extended, not replaced.
    graph = digital_twin.integrate_twin_with_knowledge_graph(
        package.graph,
        twin=twin,
        index=twin_index,
    )
    graph = asset_registry.integrate_asset_registry_with_knowledge_graph(
        graph,
        registry=registry,
        twin=twin,
        canonical_assets=_assets(),
    )

    # Wave 2 Engineering Verification reuses the real SIMULATION node/result.
    simulation_calculation = next(
        item
        for item in package.calculation_register
        if item["domain"] == "simulation"
    )
    simulation_node_id = simulation_calculation["calculation_id"]
    simulation_node = next(
        node
        for node in graph.nodes
        if node.node_id == simulation_node_id
    )
    assert simulation_node.type == "SIMULATION"

    simulation_payload = package.sections["15_hourly_simulation"]
    verification = verify_engineering_result(
        EngineeringVerificationRequest(
            target=VerificationTarget(
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                study_id=STUDY_ID,
                result_id=simulation_node_id,
                subject_type="SIMULATION",
                revision=simulation_node.revision,
                payload=simulation_payload,
                payload_hash=sha256_structured(simulation_payload),
                source_engine_id="vida.simulation",
                evidence_ids=[],
            ),
            rules=[
                EngineeringVerificationRule(
                    rule_id="verify.enterprise.interval-count",
                    calculation_id=simulation_node_id,
                    value_path=["interval_count"],
                    independent_value=float(len(design.simulation.timestamps)),
                    tolerance=0.0,
                    required_evidence_ids=[],
                    critical=True,
                )
            ],
            verifier_id="vida.enterprise-golden-verifier",
            verifier_version="1.0",
            current_source_revision=simulation_node.revision,
            verified_at=NOW,
        )
    )
    assert verification.status == "PASS"
    assert verification.project_id == PROJECT_ID
    assert verification.study_id == STUDY_ID
    assert verification.subject_type == "SIMULATION"

    professional_verifications = to_professional_verification_records(verification)
    assert len(professional_verifications) == 1
    assert professional_verifications[0].status == "VERIFIED"

    verification_evidence = verification_validation_evidence(verification)
    manifest_with_verification = StudyManifest.model_validate(
        {
            **pipeline.study_manifest.model_dump(mode="python"),
            "validation_evidence": [
                *pipeline.study_manifest.validation_evidence,
                verification_evidence,
            ],
        }
    )
    assert manifest_with_verification.validation_status == pipeline.study_manifest.validation_status
    assert manifest_with_verification.validation_evidence[-1].kind == "INDEPENDENT_VERIFICATION"

    graph = integrate_verification_with_knowledge_graph(
        graph,
        verification=verification,
    )
    assert verification.verification_id in graph.impact([simulation_node_id])["stale_results"]

    # Canonical SLD/CAD references the same INV-03.
    diagram = diagram_from_topology(
        package.topology,
        diagram_id="diagram.enterprise.pv-bess",
        source_reference=pipeline.engineering_package_reference.artifact_id,
        title="Enterprise PV+BESS SLD",
    )
    assert any(
        node.label == "inverter"
        and node.metadata.get("catalog_id") == INV_ID
        for node in diagram.nodes
    )

    controlled = ControlledDocument(
        document_id="drawing.enterprise.pv-bess",
        document_type="SLD",
        title="Enterprise PV+BESS SLD",
        discipline="ELECTRICAL",
        revision="A",
        status="DRAFT",
        source="enterprise-wave1-golden",
    )
    cad_refs = CanonicalCADReferenceIndex(
        tenant_id=TENANT,
        project_id=PROJECT_ID,
        site_id=SITE_ID,
        study_id=STUDY_ID,
        references=[
            CanonicalCADReference(
                reference_id=controlled.document_id,
                kind="DOCUMENT",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                study_id=STUDY_ID,
            ),
            CanonicalCADReference(
                reference_id=INV_ID,
                kind="ASSET",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                study_id=STUDY_ID,
            ),
        ],
    )
    cad_doc = cad.create_cad_document(
        controlled_document=controlled,
        references=cad_refs,
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
        ),
        layers=default_layer_registry(),
        entities=[
            CADCircle(
                entity_id="cad.inv03",
                layer="VIDA-ELEC-INVERTER",
                engineering_role="INVERTER",
                engineering_reference_id=INV_ID,
                center=CADPoint(x=1.0, y=1.0),
                radius=0.5,
            )
        ],
        source_reference_ids=[INV_ID],
        study_id=STUDY_ID,
        now=NOW,
    )
    graph = cad.integrate_cad_with_knowledge_graph(
        graph,
        document=cad_doc,
        controlled_document=controlled,
        references=cad_refs,
    )

    # Professional report binds the exact study/package/diagram/CAD lineage.
    artifact_refs = [
        ReportArtifactReference(
            artifact_id=pipeline.engineering_package_reference.artifact_id,
            label="Engineering Package",
            media_type=pipeline.engineering_package_reference.media_type,
            source_reference=STUDY_ID,
        ),
        ReportArtifactReference(
            artifact_id=diagram.diagram_id,
            label="SLD",
            media_type="application/vnd.vida.diagram+json",
            source_reference=INV_ID,
        ),
        ReportArtifactReference(
            artifact_id=cad_doc.cad_document_id,
            label="Canonical CAD",
            media_type="application/vnd.vida.cad+json",
            source_reference=INV_ID,
        ),
    ]
    report = build_engineering_report(
        package,
        title="Enterprise PV+BESS Engineering Report",
        study_id=STUDY_ID,
        site_id=SITE_ID,
        study_manifest_reference=pipeline.study_manifest_reference.artifact_id,
        artifact_references=artifact_refs,
        source_references=[
            registry.registry_id,
            twin.twin_id,
            verification.verification_id,
            INV_ID,
            BESS_ID,
        ],
    )
    assert report.metadata.project_id == PROJECT_ID
    assert report.metadata.study_id == STUDY_ID
    assert report.metadata.site_id == SITE_ID
    assert INV_ID in report.source_references
    assert BESS_ID in report.source_references
    assert registry.registry_id in report.source_references
    assert twin.twin_id in report.source_references
    assert verification.verification_id in report.source_references

    # VisualAsset remains a derived presentation of canonical engineering truth.
    visual_refs = CanonicalVisualReferenceIndex(
        tenant_id=TENANT,
        project_id=PROJECT_ID,
        site_id=SITE_ID,
        references=[
            CanonicalVisualReference(
                reference_id=INV_ID,
                kind="ASSET",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
            ),
            CanonicalVisualReference(
                reference_id=cad_doc.cad_document_id,
                kind="CAD_DOCUMENT",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
            ),
            CanonicalVisualReference(
                reference_id=report.metadata.report_id,
                kind="REPORT",
                tenant_id=TENANT,
                project_id=PROJECT_ID,
                site_id=SITE_ID,
                revision=report.metadata.revision,
            ),
        ],
    )
    visual = visual_assets.create_original_visual_asset(
        references=visual_refs,
        source_reference_id=cad_doc.cad_document_id,
        asset_type="SLD",
        artifact_class="ENGINEERING",
        mime_type="image/svg+xml",
        file_hash="c" * 64,
        evidence_role="ENGINEERING_VISUALIZATION",
        report_reference_ids=[report.metadata.report_id],
        approved_for_report=True,
        engineering_relevance="Enterprise PV+BESS SLD visualization",
        study_id=STUDY_ID,
        now=NOW,
    )
    graph = visual_assets.integrate_visual_asset_with_knowledge_graph(
        graph,
        asset=visual,
        references=visual_refs,
    )

    # Final identity continuity across business, engineering, assets and artifacts.
    assert crm_project.project_id == package.project_id == twin.project_id == report.metadata.project_id
    assert registry.project_id == cad_doc.project_id == visual.project_id == PROJECT_ID
    assert INV_ID in graph.trace(cad_doc.cad_document_id)
    assert cad_doc.cad_document_id in graph.trace(visual.asset_id)
    assert simulation_node_id in graph.trace(verification.verification_id)
    assert package.construction_ready is False
