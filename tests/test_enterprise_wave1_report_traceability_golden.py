from __future__ import annotations

from datetime import datetime, timezone

from app.platform.graph import KnowledgeGraph
from app.platform.foundations import Topology
from app.platform.models import Evidence
from app.platform.package import EngineeringPackage
from app.platform.reporting import ReportArtifactReference
from app.services.report_studio import build_engineering_report


NOW = datetime(2026, 10, 6, 13, 0, tzinfo=timezone.utc)


def _package() -> EngineeringPackage:
    return EngineeringPackage(
        project_id="project.enterprise",
        revision=3,
        software_version="enterprise-wave1-golden",
        generated_at=NOW,
        input_hash="a" * 64,
        normalized_inputs={
            "project_id": "project.enterprise",
            "study_id": "study.enterprise",
            "site_id": "site.enterprise",
        },
        status="PARTIAL",
        sections={
            "01_executive_summary": {
                "stable_asset_id": "INV-03",
                "design_revision": 3,
            }
        },
        calculation_register=[
            {
                "calculation_id": "calc.enterprise.inv03",
                "source_reference_ids": ["INV-03"],
            }
        ],
        evidence=[
            Evidence(
                evidence_id="evidence.inv03.datasheet",
                type="MANUFACTURER_DATASHEET",
                source="Synthetic closure fixture",
                source_reference="INV-03",
                revision=2,
                quality="VERIFIED",
            )
        ],
        graph=KnowledgeGraph(nodes=[], edges=[]),
        topology=Topology(components=[], connections=[]),
        qa=[],
        blockers=[],
        limitations=["Synthetic report traceability golden."],
        construction_ready=False,
    )


def test_report_builder_preserves_exact_project_study_revision_and_artifact_traceability():
    artifacts = [
        ReportArtifactReference(
            artifact_id="engineering-package.project.enterprise.r3",
            label="Engineering Package",
            media_type="application/json",
            source_reference="study.enterprise",
        ),
        ReportArtifactReference(
            artifact_id="diagram.enterprise.sld.r3",
            label="Single Line Diagram",
            media_type="image/svg+xml",
            source_reference="INV-03",
        ),
        ReportArtifactReference(
            artifact_id="cad.enterprise.sld.r3",
            label="Canonical CAD",
            media_type="application/vnd.vida.cad+json",
            source_reference="INV-03",
        ),
    ]

    report = build_engineering_report(
        _package(),
        title="Enterprise Wave 1 Report Traceability",
        document_status="DRAFT",
        study_id="study.enterprise",
        site_id="site.enterprise",
        study_manifest_reference="study-manifest.study.enterprise.r1",
        artifact_references=artifacts,
        source_references=[
            "requirement-traceability.enterprise.r2",
            "asset-registry.enterprise.r2",
        ],
    )

    assert report.metadata.project_id == "project.enterprise"
    assert report.metadata.study_id == "study.enterprise"
    assert report.metadata.site_id == "site.enterprise"
    assert report.metadata.revision == 3
    assert report.metadata.study_manifest_reference == "study-manifest.study.enterprise.r1"

    provenance = next(
        section
        for section in report.sections
        if section.section_id == "section.provenance"
    )
    assert [item.artifact_id for item in provenance.artifacts] == [
        "engineering-package.project.enterprise.r3",
        "diagram.enterprise.sld.r3",
        "cad.enterprise.sld.r3",
    ]

    # All explicit lineage anchors plus evidence provenance are preserved.
    assert report.source_references == sorted(
        {
            "INV-03",
            "study.enterprise",
            "study-manifest.study.enterprise.r1",
            "engineering-package.project.enterprise.r3",
            "diagram.enterprise.sld.r3",
            "cad.enterprise.sld.r3",
            "requirement-traceability.enterprise.r2",
            "asset-registry.enterprise.r2",
        }
    )

    # Report ID remains deterministic from project + package revision.
    assert report.metadata.report_id == "report.project.enterprise.r3"


def test_report_builder_rejects_duplicate_artifact_ids():
    duplicate = [
        ReportArtifactReference(
            artifact_id="cad.enterprise.sld.r3",
            label="Canonical CAD",
            media_type="application/vnd.vida.cad+json",
            source_reference="INV-03",
        ),
        ReportArtifactReference(
            artifact_id="cad.enterprise.sld.r3",
            label="Duplicate should fail",
            media_type="application/json",
            source_reference="INV-03",
        ),
    ]

    try:
        build_engineering_report(
            _package(),
            artifact_references=duplicate,
        )
    except ValueError as exc:
        assert "DUPLICATE_REPORT_ARTIFACT_REFERENCE" in str(exc)
    else:
        raise AssertionError("duplicate report artifact IDs must fail closed")
