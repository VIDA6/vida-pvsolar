from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.platform.reporting import (
    EngineeringReport,
    ReportMetadata,
    ReportParagraph,
    ReportSection,
)
from app.services import project_delivery_storage


T1 = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 10, 6, 12, 30, tzinfo=timezone.utc)


def _report(
    *,
    revision: int,
    result_hash: str,
    text: str,
    supersedes_revision: int | None = None,
) -> EngineeringReport:
    return EngineeringReport(
        metadata=ReportMetadata(
            report_id="report.enterprise.engineering",
            project_id="project.enterprise",
            study_id="study.enterprise",
            site_id="site.enterprise",
            report_type="PV_BESS_ENGINEERING_REPORT",
            title="Enterprise Engineering Report",
            revision=revision,
            supersedes_revision=supersedes_revision,
            status="ISSUED",
            language="en-US",
            created_at=T1 if revision == 1 else T2,
            issued_at=T1 if revision == 1 else T2,
            software_version="enterprise-wave1-golden",
            input_hash=("a" if revision == 1 else "b") * 64,
            result_hash=result_hash,
            template_version="1.0",
        ),
        sections=[
            ReportSection(
                section_id="section.summary",
                title="Summary",
                paragraphs=[
                    ReportParagraph(
                        paragraph_id="summary.1",
                        text=text,
                    )
                ],
            )
        ],
        source_references=[
            "INV-03",
            "study-manifest.study.enterprise.r1",
        ],
    )


def test_issued_report_revision_is_immutable_and_new_issue_supersedes_without_mutation(tmp_path):
    db = tmp_path / "delivery.sqlite3"

    r1 = _report(
        revision=1,
        result_hash="1" * 64,
        text="Issued baseline result.",
    )
    assert project_delivery_storage.save_report_revision(
        db,
        r1,
        tenant_id="tenant.enterprise",
        actor_id="engineer.1",
    ) == r1

    # Idempotent replay of the exact same issued revision is allowed.
    assert project_delivery_storage.save_report_revision(
        db,
        r1,
        tenant_id="tenant.enterprise",
        actor_id="engineer.1",
    ) == r1

    # Same report ID + same revision + changed content must never overwrite history.
    mutated_r1 = _report(
        revision=1,
        result_hash="9" * 64,
        text="Silently mutated old issue.",
    )
    with pytest.raises(ValueError, match="REPORT_REVISION_CONFLICT"):
        project_delivery_storage.save_report_revision(
            db,
            mutated_r1,
            tenant_id="tenant.enterprise",
            actor_id="engineer.2",
        )

    # Upstream change is represented as a new issued revision, linked to r1.
    r2 = _report(
        revision=2,
        supersedes_revision=1,
        result_hash="2" * 64,
        text="Reissued after upstream engineering change.",
    )
    project_delivery_storage.save_report_revision(
        db,
        r2,
        tenant_id="tenant.enterprise",
        actor_id="engineer.2",
    )

    history = project_delivery_storage.list_report_revisions(
        db,
        tenant_id="tenant.enterprise",
        project_id="project.enterprise",
        report_id="report.enterprise.engineering",
    )
    assert [item.metadata.revision for item in history] == [1, 2]
    assert history[0].metadata.result_hash == "1" * 64
    assert history[0].sections[0].paragraphs[0].text == "Issued baseline result."
    assert history[1].metadata.supersedes_revision == 1
    assert history[1].metadata.result_hash == "2" * 64

    # Original issue remains byte/semantic-history equivalent after r2 exists.
    stored_r1 = project_delivery_storage.get_report_revision(
        db,
        tenant_id="tenant.enterprise",
        project_id="project.enterprise",
        report_id="report.enterprise.engineering",
        revision=1,
    )
    assert stored_r1 == r1

    # Tenant boundary remains enforced below API/MCP.
    assert project_delivery_storage.get_report_revision(
        db,
        tenant_id="tenant.other",
        project_id="project.enterprise",
        report_id="report.enterprise.engineering",
        revision=1,
    ) is None


def test_report_revision_chain_fails_closed_on_missing_or_wrong_predecessor():
    with pytest.raises(ValueError, match="FIRST_REPORT_REVISION_CANNOT_SUPERSEDE"):
        _report(
            revision=1,
            supersedes_revision=1,
            result_hash="1" * 64,
            text="bad",
        )

    with pytest.raises(ValueError, match="REPORT_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR"):
        _report(
            revision=3,
            supersedes_revision=1,
            result_hash="3" * 64,
            text="bad chain",
        )
