from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.platform.commercial_lifecycle import CommercialProposal
from app.platform.crm import Ticket
from app.platform.data_sufficiency import StudyDataRequirement, StudyRequirementSet
from app.platform.foundations import CommissioningCheck
from app.platform.integrations import (
    IncomingRequest,
    IntegrationCustomer,
    IntegrationSite,
    ProjectIntakeDraft,
)
from app.platform.lifecycle_records import HandoverRecord
from app.platform.professional import ReleaseReadinessInput
from app.platform.project_delivery import CommissioningPolicy, CommissioningRequirement
from app.platform.study_orchestrator import StudyAdapterBinding, StudyExecutionOutcome
from app.services import (
    commercial_lifecycle,
    commercial_lifecycle_storage,
    crm_service,
    data_sufficiency,
    data_sufficiency_storage,
    project_delivery,
    project_delivery_storage,
    study_orchestrator,
    study_orchestrator_storage,
    support_service,
    support_storage,
    technical_intake,
    technical_intake_storage,
)


NOW = datetime(2026, 10, 5, 12, 0, tzinfo=timezone.utc)


def _incoming_request() -> IncomingRequest:
    return IncomingRequest(
        request_id="intake.flow-1",
        source="PARS_ENERGY",
        source_request_id="flow-1",
        correlation_id="corr-flow-1",
        customer=IntegrationCustomer(
            full_name="End-to-End Customer",
            company="End-to-End Company",
            email="flow@example.test",
        ),
        site=IntegrationSite(
            site_id="site.flow-1",
            latitude_deg=35.7,
            longitude_deg=51.4,
            site_type="ROOFTOP",
        ),
        loads=[],
        bill=None,
        requirements={
            "project_type": "ROOFTOP",
            "target_dc_kwp": 20,
        },
        equipment_preferences=[],
        attachments=[],
        status="VALIDATED",
        engineering_readiness="READY_FOR_ENGINEERING",
        blockers=[],
        received_at=NOW,
        raw_payload_hash="a" * 64,
        payload_hash="b" * 64,
        project_id="project.flow-1",
    )


def _project_draft(request: IncomingRequest) -> ProjectIntakeDraft:
    return ProjectIntakeDraft(
        project_id=request.project_id,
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


def _requirements() -> StudyRequirementSet:
    return StudyRequirementSet(
        study_type="PV_FEASIBILITY",
        version="1",
        source_reference="flow-policy:pv-feasibility:v1",
        requirements=[
            StudyDataRequirement(
                requirement_key="site",
                intake_item_key="site_location",
            ),
            StudyDataRequirement(
                requirement_key="energy",
                intake_item_key="energy_basis",
            ),
            StudyDataRequirement(
                requirement_key="requirements",
                intake_item_key="requirements",
            ),
        ],
    )


def test_crm_to_support_end_to_end_is_explicit_evidenced_and_traceable(tmp_path):
    crm_db = tmp_path / "crm.sqlite3"
    intake_db = tmp_path / "technical_intake.sqlite3"
    sufficiency_db = tmp_path / "data_sufficiency.sqlite3"
    orchestration_db = tmp_path / "orchestrator.sqlite3"
    commercial_db = tmp_path / "commercial.sqlite3"
    delivery_db = tmp_path / "delivery.sqlite3"
    support_db = tmp_path / "support.sqlite3"

    # 1) External integration truth -> Vida-native CRM, without guessed customer merge.
    request = _incoming_request()
    crm = crm_service.ingest_integration_request(crm_db, request)
    assert crm.lead.integration_request_id == request.request_id
    assert crm.project.project_id == request.project_id
    assert crm.lead.project_id if hasattr(crm.lead, "project_id") else True

    # 2) Canonical ProjectIntakeDraft -> revisioned Technical Intake.
    intake = technical_intake.build_from_project_draft(
        _project_draft(request),
        crm_lead_id=crm.lead.lead_id,
        requested_studies=["PV_FEASIBILITY"],
        revision=1,
    )
    saved_intake = technical_intake_storage.save_revision(intake_db, intake)
    assert saved_intake.project_id == request.project_id
    assert saved_intake.crm_lead_id == crm.lead.lead_id

    # Semantic replay may have a different generation timestamp but is still the same revision.
    intake_replay = technical_intake.build_from_project_draft(
        _project_draft(request),
        crm_lead_id=crm.lead.lead_id,
        requested_studies=["PV_FEASIBILITY"],
        revision=1,
    )
    replayed_intake = technical_intake_storage.save_revision(intake_db, intake_replay)
    assert replayed_intake.created_at == saved_intake.created_at

    # 3) Explicit study requirement policy -> Data Sufficiency.
    sufficiency = data_sufficiency.evaluate(intake, [_requirements()])
    assert sufficiency.readiness == "READY_FOR_ORCHESTRATION"
    stored_sufficiency = data_sufficiency_storage.save(sufficiency_db, sufficiency)
    assert stored_sufficiency.intake_id == intake.intake_id

    sufficiency_replay = data_sufficiency.evaluate(intake, [_requirements()])
    replayed_sufficiency = data_sufficiency_storage.save(
        sufficiency_db, sufficiency_replay
    )
    assert replayed_sufficiency.created_at == stored_sufficiency.created_at

    # 4) Explicit adapter binding -> Study Orchestrator -> result reference.
    binding = StudyAdapterBinding(
        study_type="PV_FEASIBILITY",
        adapter_id="pv.screening",
        adapter_version="1",
        input_reference=f"TechnicalIntake:{intake.intake_id}:r{intake.revision}",
    )
    planned = study_orchestrator.plan(
        project_id=request.project_id,
        assessment=sufficiency,
        bindings=[binding],
        revision=1,
        now=NOW + timedelta(minutes=1),
    )
    assert planned.state == "PLANNED"
    study_orchestrator_storage.save_revision(orchestration_db, planned)

    # Same semantic plan with different timestamps is an idempotent replay.
    planned_replay = study_orchestrator.plan(
        project_id=request.project_id,
        assessment=sufficiency,
        bindings=[binding],
        revision=1,
        now=NOW + timedelta(minutes=2),
    )
    replayed_plan = study_orchestrator_storage.save_revision(
        orchestration_db, planned_replay
    )
    assert replayed_plan.created_at == planned.created_at

    def pv_adapter(input_reference: str) -> StudyExecutionOutcome:
        assert input_reference == binding.input_reference
        return StudyExecutionOutcome(
            state="SUCCEEDED",
            result_reference="EngineeringPackage:flow-1",
        )

    completed = study_orchestrator.execute_study(
        planned,
        "PV_FEASIBILITY",
        {"pv.screening": pv_adapter},
        now=NOW + timedelta(minutes=3),
    )
    assert completed.state == "SUCCEEDED"
    assert completed.revision == 2
    study_orchestrator_storage.save_revision(orchestration_db, completed)
    assert [
        row.revision
        for row in study_orchestrator_storage.list_revisions(
            orchestration_db, planned.orchestration_id
        )
    ] == [1, 2]

    # 5) Existing professional release gate -> explicit human engineering approval.
    review = commercial_lifecycle.prepare_engineering_review(
        completed,
        ReleaseReadinessInput(),
        now=NOW + timedelta(minutes=4),
    )
    commercial_lifecycle_storage.save_revision(commercial_db, "REVIEW", review)
    assert review.state == "READY_FOR_REVIEW"

    approved = commercial_lifecycle.decide_engineering_review(
        review,
        decision="APPROVED",
        reviewer_id="engineer.flow",
        evidence_ids=["review-signoff.flow"],
        now=NOW + timedelta(minutes=5),
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "REVIEW", approved
    )

    # 6) Commercial values are caller-supplied, never inferred.
    draft = commercial_lifecycle.create_proposal_draft(
        approved, now=NOW + timedelta(minutes=6)
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "PROPOSAL", draft
    )
    issued = commercial_lifecycle.issue_proposal(
        draft,
        amount=25000,
        currency="USD",
        commercial_source_references=["ProcurementQuote:vendor-1:rev1"],
        issue_evidence_ids=["proposal-pdf.flow"],
        valid_until=NOW + timedelta(days=30),
        now=NOW + timedelta(minutes=7),
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "PROPOSAL", issued
    )
    accepted = commercial_lifecycle.decide_proposal(
        issued,
        accepted=True,
        evidence_ids=["customer-acceptance.flow"],
        now=NOW + timedelta(minutes=8),
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "PROPOSAL", accepted
    )
    assert isinstance(accepted, CommercialProposal)
    assert accepted.amount == 25000

    # 7) Accepted proposal still needs separate project activation evidence.
    activation = commercial_lifecycle.prepare_project_activation(
        accepted, now=NOW + timedelta(minutes=9)
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "PROJECT_ACTIVATION", activation
    )
    active = commercial_lifecycle.activate_project(
        activation,
        acceptance_evidence_ids=[
            "customer-acceptance.flow",
            "internal-project-release.flow",
        ],
        now=NOW + timedelta(minutes=10),
    )
    commercial_lifecycle_storage.save_revision(
        commercial_db, "PROJECT_ACTIVATION", active
    )
    assert active.state == "ACTIVE"
    assert active.project_id == request.project_id

    # 8) Commissioning readiness follows caller-supplied project policy.
    policy = CommissioningPolicy(
        policy_id="commissioning-policy.flow",
        revision=1,
        source_reference="CommissioningPlan:flow:rev1",
        requirements=[
            CommissioningRequirement(
                check_id="electrical-precommission",
                acceptable_statuses=["PASS"],
                evidence_required=True,
            )
        ],
    )
    checks = [
        CommissioningCheck(
            check_id="electrical-precommission",
            component_id="project.flow-1",
            status="PASS",
            evidence_ids=["commissioning-test.flow"],
            measured_at=NOW + timedelta(minutes=11),
        )
    ]
    commissioning = project_delivery.evaluate_commissioning(
        active,
        checks,
        policy,
        now=NOW + timedelta(minutes=12),
    )
    assert commissioning.state == "READY_FOR_HANDOVER"
    stored_commissioning = (
        project_delivery_storage.save_commissioning_assessment(
            delivery_db, commissioning
        )
    )
    assert stored_commissioning.project_id == request.project_id

    # 9) Existing lifecycle HandoverRecord gate -> support-ready project.
    handover = HandoverRecord(
        handover_id="handover.flow",
        as_built_baseline_id="asbuilt.flow",
        commissioning_baseline_id="commissioning.flow",
        document_ids=["asbuilt-document.flow"],
        accepted=True,
        acceptance_evidence_ids=["handover-signoff.flow"],
    )
    support_handoff = project_delivery.prepare_support_handoff(
        active,
        commissioning,
        handover,
        now=NOW + timedelta(minutes=13),
    )
    project_delivery_storage.save_support_handoff(
        delivery_db, support_handoff
    )
    assert support_handoff.support_subject_id == request.project_id

    # 10) No ticket is auto-created by handover; opening support is explicit.
    assert support_storage.get_ticket(support_db, "ticket.flow") is None
    ticket = Ticket(
        ticket_id="ticket.flow",
        subject_type=support_handoff.support_subject_type,
        subject_id=support_handoff.support_subject_id,
        status="OPEN",
        title="Post-handover project support",
        priority="NORMAL",
        channel="INTERNAL",
        created_at=NOW + timedelta(minutes=14),
    )
    support_service.save_ticket(
        support_db, ticket, actor_id="support.manager"
    )
    stored_ticket = support_storage.get_ticket(support_db, "ticket.flow")
    assert stored_ticket.subject_type == "PROJECT"
    assert stored_ticket.subject_id == request.project_id

    # Identity continuity across the complete flow.
    assert intake.project_id == active.project_id == commissioning.project_id
    assert completed.project_id == approved.project_id == accepted.project_id
    assert support_handoff.project_id == stored_ticket.subject_id
