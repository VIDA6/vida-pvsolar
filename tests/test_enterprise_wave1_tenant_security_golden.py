from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.auth import Principal
from app.platform.cad import (
    CADCoordinateSystem,
    CADDocument,
    CADText,
    CADPoint,
    CanonicalCADReference,
    CanonicalCADReferenceIndex,
    default_layer_registry,
)
from app.platform.reporting import (
    EngineeringReport,
    ReportMetadata,
    ReportParagraph,
    ReportSection,
)
from app.platform.visual_assets import (
    CanonicalVisualReference,
    CanonicalVisualReferenceIndex,
    VisualAsset,
)
from app.services import enterprise_security, project_delivery_storage


NOW = datetime(2026, 10, 6, 12, 45, tzinfo=timezone.utc)
TENANT = "tenant.enterprise"
PROJECT = "project.enterprise"
SITE = "site.enterprise"


def _principal(*resources: str) -> Principal:
    return Principal(
        subject="engineer.enterprise",
        client_id="client.enterprise",
        issuer="test",
        scopes=frozenset({"vida:read", "vida:engineering", "vida:write"}),
        roles=frozenset({"engineer"}),
        resources=frozenset(resources),
        auth_type="test",
    )


class _Record:
    tenant_id = TENANT
    project_id = PROJECT


def _report() -> EngineeringReport:
    return EngineeringReport(
        metadata=ReportMetadata(
            report_id="report.security.enterprise",
            project_id=PROJECT,
            site_id=SITE,
            report_type="PV_BESS_ENGINEERING_REPORT",
            title="Enterprise Security Golden",
            revision=1,
            status="ISSUED",
            language="en-US",
            created_at=NOW,
            issued_at=NOW,
            software_version="enterprise-wave1-golden",
            input_hash="a" * 64,
            result_hash="b" * 64,
        ),
        sections=[
            ReportSection(
                section_id="section.summary",
                title="Summary",
                paragraphs=[
                    ReportParagraph(
                        paragraph_id="summary.1",
                        text="Tenant-scoped issued engineering report.",
                    )
                ],
            )
        ],
        source_references=["INV-03"],
    )


def _cad() -> CADDocument:
    return CADDocument(
        cad_document_id="cad.security.enterprise",
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        controlled_document_id="drawing.security.enterprise",
        controlled_document_revision="A",
        revision=1,
        coordinate_system=CADCoordinateSystem(
            kind="LOCAL_METRIC",
            drawing_unit="M",
        ),
        layers=default_layer_registry(),
        entities=[
            CADText(
                entity_id="annotation.security.1",
                layer="VIDA-ANNOTATION",
                engineering_role="ANNOTATION",
                insert=CADPoint(x=0.0, y=0.0),
                text="Security Golden",
                height=0.25,
            )
        ],
        source_reference_ids=["INV-03"],
        created_at=NOW,
        updated_at=NOW,
    )


def _visual() -> VisualAsset:
    return VisualAsset(
        asset_id="visual.security.enterprise",
        tenant_id=TENANT,
        project_id=PROJECT,
        site_id=SITE,
        asset_type="SLD",
        artifact_class="ENGINEERING",
        source_type="ORIGINAL",
        source_reference_id="INV-03",
        mime_type="image/svg+xml",
        file_hash="c" * 64,
        created_at=NOW,
        evidence_role="ENGINEERING_VISUALIZATION",
        engineering_relevance="Synthetic tenant isolation golden.",
    )


def test_enterprise_authorization_requires_matching_tenant_and_project_grants():
    enterprise_security.authorize_enterprise_record(
        _principal(f"tenant:{TENANT}", f"project:{PROJECT}"),
        record=_Record(),
    )

    with pytest.raises(PermissionError, match="TENANT_ACCESS_DENIED"):
        enterprise_security.authorize_enterprise_record(
            _principal("tenant:tenant.other", f"project:{PROJECT}"),
            record=_Record(),
        )

    with pytest.raises(PermissionError, match="PROJECT_ACCESS_DENIED"):
        enterprise_security.authorize_enterprise_record(
            _principal(f"tenant:{TENANT}", "project:project.other"),
            record=_Record(),
        )


def test_canonical_cad_and_visual_indices_reject_cross_tenant_and_cross_project_refs():
    with pytest.raises(ValidationError, match="CAD_REFERENCE_TENANT_CONTEXT_MISMATCH"):
        CanonicalCADReferenceIndex(
            tenant_id=TENANT,
            project_id=PROJECT,
            site_id=SITE,
            references=[
                CanonicalCADReference(
                    reference_id="INV-03",
                    kind="ASSET",
                    tenant_id="tenant.other",
                    project_id=PROJECT,
                    site_id=SITE,
                )
            ],
        )

    with pytest.raises(ValidationError, match="CAD_REFERENCE_PROJECT_CONTEXT_MISMATCH"):
        CanonicalCADReferenceIndex(
            tenant_id=TENANT,
            project_id=PROJECT,
            site_id=SITE,
            references=[
                CanonicalCADReference(
                    reference_id="INV-03",
                    kind="ASSET",
                    tenant_id=TENANT,
                    project_id="project.other",
                    site_id=SITE,
                )
            ],
        )

    with pytest.raises(ValidationError, match="VISUAL_REFERENCE_TENANT_CONTEXT_MISMATCH"):
        CanonicalVisualReferenceIndex(
            tenant_id=TENANT,
            project_id=PROJECT,
            site_id=SITE,
            references=[
                CanonicalVisualReference(
                    reference_id="INV-03",
                    kind="ASSET",
                    tenant_id="tenant.other",
                    project_id=PROJECT,
                    site_id=SITE,
                )
            ],
        )

    with pytest.raises(ValidationError, match="VISUAL_REFERENCE_PROJECT_CONTEXT_MISMATCH"):
        CanonicalVisualReferenceIndex(
            tenant_id=TENANT,
            project_id=PROJECT,
            site_id=SITE,
            references=[
                CanonicalVisualReference(
                    reference_id="INV-03",
                    kind="ASSET",
                    tenant_id=TENANT,
                    project_id="project.other",
                    site_id=SITE,
                )
            ],
        )


def test_report_cad_and_visual_persistence_are_tenant_and_project_scoped(tmp_path):
    db = tmp_path / "delivery.sqlite3"

    report = _report()
    cad = _cad()
    visual = _visual()

    project_delivery_storage.save_report_revision(
        db,
        report,
        tenant_id=TENANT,
        actor_id="engineer.1",
    )
    project_delivery_storage.save_cad_revision(
        db,
        cad,
        actor_id="engineer.1",
    )
    project_delivery_storage.save_visual_asset_revision(
        db,
        visual,
        actor_id="engineer.1",
    )

    # Correct scope can read the artifacts.
    assert project_delivery_storage.get_report_revision(
        db,
        tenant_id=TENANT,
        project_id=PROJECT,
        report_id=report.metadata.report_id,
        revision=1,
    ) == report
    assert project_delivery_storage.get_cad_revision(
        db,
        tenant_id=TENANT,
        project_id=PROJECT,
        cad_document_id=cad.cad_document_id,
        revision=1,
    ) == cad
    assert project_delivery_storage.get_visual_asset_revision(
        db,
        tenant_id=TENANT,
        project_id=PROJECT,
        asset_id=visual.asset_id,
        revision=1,
    ) == visual

    # Cross-tenant reads fail closed below REST/MCP.
    assert project_delivery_storage.get_report_revision(
        db,
        tenant_id="tenant.other",
        project_id=PROJECT,
        report_id=report.metadata.report_id,
        revision=1,
    ) is None
    assert project_delivery_storage.get_cad_revision(
        db,
        tenant_id="tenant.other",
        project_id=PROJECT,
        cad_document_id=cad.cad_document_id,
        revision=1,
    ) is None
    assert project_delivery_storage.get_visual_asset_revision(
        db,
        tenant_id="tenant.other",
        project_id=PROJECT,
        asset_id=visual.asset_id,
        revision=1,
    ) is None

    # Cross-project reads also fail closed.
    assert project_delivery_storage.get_report_revision(
        db,
        tenant_id=TENANT,
        project_id="project.other",
        report_id=report.metadata.report_id,
        revision=1,
    ) is None
    assert project_delivery_storage.get_cad_revision(
        db,
        tenant_id=TENANT,
        project_id="project.other",
        cad_document_id=cad.cad_document_id,
        revision=1,
    ) is None
    assert project_delivery_storage.get_visual_asset_revision(
        db,
        tenant_id=TENANT,
        project_id="project.other",
        asset_id=visual.asset_id,
        revision=1,
    ) is None


def test_report_revision_namespace_is_tenant_scoped_not_globally_shared(tmp_path):
    db = tmp_path / "delivery.sqlite3"
    report = _report()

    project_delivery_storage.save_report_revision(
        db,
        report,
        tenant_id=TENANT,
        actor_id="engineer.1",
    )

    # Same public report/project identifiers in another tenant form a separate namespace.
    other = report.model_copy(deep=True)
    assert project_delivery_storage.save_report_revision(
        db,
        other,
        tenant_id="tenant.other",
        actor_id="engineer.2",
    ) == other

    assert len(project_delivery_storage.list_report_revisions(
        db,
        tenant_id=TENANT,
        project_id=PROJECT,
        report_id=report.metadata.report_id,
    )) == 1
    assert len(project_delivery_storage.list_report_revisions(
        db,
        tenant_id="tenant.other",
        project_id=PROJECT,
        report_id=report.metadata.report_id,
    )) == 1
