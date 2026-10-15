"""Controlled lifecycle records for professional EPC engineering workflows.

These models provide deterministic validation, traceability and release blockers.
They are not substitutes for external approvals, ERP/DMS/CMMS systems, field
inspection, OEM systems, or professional engineering sign-off.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Model, Identifier
from .professional import Discipline, LifecycleStage


DocumentType = Literal[
    'DESIGN_BASIS', 'CALCULATION', 'DATASHEET', 'SPECIFICATION', 'DRAWING', 'SLD', 'REPORT',
    'METHOD_STATEMENT', 'ITP', 'FAT_PROCEDURE', 'SAT_PROCEDURE', 'O&M_MANUAL', 'AS_BUILT', 'OTHER'
]


class ControlledDocument(Model):
    document_id: Identifier
    document_type: DocumentType
    title: str
    discipline: Discipline
    revision: str
    status: Literal['DRAFT', 'UNDER_REVIEW', 'ISSUED', 'SUPERSEDED'] = 'DRAFT'
    source: str
    evidence_ids: list[Identifier] = Field(default_factory=list)
    predecessor_document_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def issued_is_traceable(self):
        if self.status == 'ISSUED' and not self.evidence_ids:
            raise ValueError('Issued controlled document requires evidence/reference')
        return self


class DocumentRegister(Model):
    documents: list[ControlledDocument] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique_revisions(self):
        keys = [(d.document_id, d.revision) for d in self.documents]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate document revision')
        ids = {d.document_id for d in self.documents}
        for d in self.documents:
            unknown = set(d.predecessor_document_ids) - ids
            if unknown:
                raise ValueError(f'Unknown predecessor document(s): {sorted(unknown)}')
        return self

    def current_documents(self) -> list[ControlledDocument]:
        by_id: dict[str, list[ControlledDocument]] = {}
        for d in self.documents:
            by_id.setdefault(d.document_id, []).append(d)
        return [rows[-1] for _, rows in sorted(by_id.items()) if rows[-1].status != 'SUPERSEDED']


class VendorDeviationRecord(Model):
    deviation_id: Identifier
    vendor: str
    requirement_id: Identifier
    proposed_deviation: str
    technical_impact: str
    commercial_impact: str | None = None
    evidence_ids: list[Identifier] = Field(min_length=1)
    disposition: Literal['OPEN', 'ACCEPTED', 'REJECTED', 'CLARIFICATION_REQUIRED'] = 'OPEN'
    approval_evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def acceptance_requires_approval(self):
        if self.disposition == 'ACCEPTED' and not self.approval_evidence_ids:
            raise ValueError('Accepted vendor deviation requires approval evidence')
        return self


class BidCriterion(Model):
    criterion_id: Identifier
    requirement: str
    critical: bool = False
    status: Literal['PASS', 'FAIL', 'NOT_CHECKED'] = 'NOT_CHECKED'
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def checked_has_evidence(self):
        if self.status in {'PASS', 'FAIL'} and not self.evidence_ids:
            raise ValueError('Checked bid criterion requires evidence')
        return self


class TechnicalBidEvaluation(Model):
    evaluation_id: Identifier
    vendor: str
    equipment_category: str
    criteria: list[BidCriterion] = Field(min_length=1)
    recommendation: Literal['NOT_EVALUATED', 'TECHNICALLY_ACCEPTABLE', 'TECHNICALLY_UNACCEPTABLE'] = 'NOT_EVALUATED'

    @model_validator(mode='after')
    def recommendation_follows_checks(self):
        blockers = [c for c in self.criteria if c.critical and c.status != 'PASS']
        failures = [c for c in self.criteria if c.status == 'FAIL']
        if self.recommendation == 'TECHNICALLY_ACCEPTABLE' and (blockers or failures):
            raise ValueError('Technically acceptable recommendation conflicts with criteria')
        if self.recommendation == 'TECHNICALLY_UNACCEPTABLE' and not failures:
            raise ValueError('Unacceptable recommendation requires at least one failed criterion')
        return self


class AssetRegisterItem(Model):
    asset_id: Identifier
    tag: str
    asset_type: str
    equipment_model_id: Identifier | None = None
    datasheet_revision: str | None = None
    serial_number: str | None = None
    baseline_id: Identifier
    location: str | None = None
    status: Literal['DESIGN', 'INSTALLED', 'COMMISSIONED', 'IN_SERVICE', 'RETIRED']
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def physical_asset_traceability(self):
        if self.status in {'INSTALLED', 'COMMISSIONED', 'IN_SERVICE', 'RETIRED'} and not self.evidence_ids:
            raise ValueError('Physical asset state requires evidence')
        return self


class PunchItem(Model):
    punch_id: Identifier
    description: str
    discipline: Discipline
    severity: Literal['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
    asset_or_location: str
    raised_evidence_ids: list[Identifier] = Field(min_length=1)
    status: Literal['OPEN', 'RECTIFIED', 'VERIFIED_CLOSED'] = 'OPEN'
    close_evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def closure_requires_evidence(self):
        if self.status == 'VERIFIED_CLOSED' and not self.close_evidence_ids:
            raise ValueError('Verified punch closure requires close evidence')
        return self


class HandoverRecord(Model):
    handover_id: Identifier
    as_built_baseline_id: Identifier
    commissioning_baseline_id: Identifier
    document_ids: list[Identifier] = Field(min_length=1)
    punch_items: list[PunchItem] = Field(default_factory=list)
    accepted: bool = False
    acceptance_evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def acceptance_gate(self):
        blockers = [p for p in self.punch_items if p.severity == 'CRITICAL' and p.status != 'VERIFIED_CLOSED']
        if self.accepted and blockers:
            raise ValueError('Handover cannot be accepted with open critical punch items')
        if self.accepted and not self.acceptance_evidence_ids:
            raise ValueError('Accepted handover requires acceptance evidence')
        return self


class AlarmEvent(Model):
    event_id: Identifier
    asset_id: Identifier
    occurred_at: datetime
    severity: Literal['INFO', 'WARNING', 'ALARM', 'CRITICAL']
    event_code: str
    message: str
    source: str
    status: Literal['OPEN', 'ACKNOWLEDGED', 'CLOSED'] = 'OPEN'
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def timezone_aware(self):
        if self.occurred_at.tzinfo is None:
            raise ValueError('Alarm/event timestamp must be timezone-aware')
        return self


class WarrantyRecord(Model):
    warranty_id: Identifier
    asset_id: Identifier
    provider: str
    start_date: date
    end_date: date
    terms_reference: str
    evidence_ids: list[Identifier] = Field(min_length=1)

    @model_validator(mode='after')
    def valid_period(self):
        if self.start_date > self.end_date:
            raise ValueError('Warranty dates reversed')
        return self


class LessonsLearnedRecord(Model):
    lesson_id: Identifier
    lifecycle_stage: LifecycleStage
    observation: str
    root_cause_or_context: str
    lesson: str
    applicability: list[str] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(min_length=1)
    approved_for_reuse: bool = False


class EngineeringRule(Model):
    rule_id: Identifier
    discipline: Discipline
    statement: str
    source: str
    source_revision: str | None = None
    status: Literal['PROPOSED', 'APPROVED', 'RETIRED'] = 'PROPOSED'
    evidence_ids: list[Identifier] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def approved_is_evidenced(self):
        if self.status == 'APPROVED' and not self.evidence_ids:
            raise ValueError('Approved engineering rule requires evidence/reference')
        return self


class ChecklistItem(Model):
    item_id: Identifier
    description: str
    discipline: Discipline
    critical: bool = False
    status: Literal['PASS', 'FAIL', 'NOT_CHECKED', 'NOT_APPLICABLE'] = 'NOT_CHECKED'
    evidence_ids: list[Identifier] = Field(default_factory=list)

    @model_validator(mode='after')
    def checked_is_evidenced(self):
        if self.status in {'PASS', 'FAIL'} and not self.evidence_ids:
            raise ValueError('Checklist conclusion requires evidence')
        return self


class CompletenessMatrix(Model):
    matrix_id: Identifier
    stage: LifecycleStage
    items: list[ChecklistItem] = Field(default_factory=list)

    def blockers(self) -> list[Identifier]:
        return sorted(i.item_id for i in self.items if i.critical and i.status in {'FAIL', 'NOT_CHECKED'})


class ValueEngineeringRecord(Model):
    ve_id: Identifier
    problem: str
    alternatives: list[str] = Field(min_length=2)
    selected_alternative: str
    technical_effect: str
    cost_effect: float | None = None
    energy_effect_kwh: float | None = None
    evidence_ids: list[Identifier] = Field(min_length=1)

    @model_validator(mode='after')
    def selected_exists(self):
        if self.selected_alternative not in self.alternatives:
            raise ValueError('Selected VE alternative must be recorded')
        return self


class ConstructionChangeRecord(Model):
    change_id: Identifier
    tenant_id: Identifier | None = None
    project_id: Identifier | None = None
    site_id: Identifier | None = None
    description: str
    from_revision_ids: list[Identifier] = Field(min_length=1)
    proposed_revision_ids: list[Identifier] = Field(min_length=1)
    reason: str
    affected_systems: list[str] = Field(min_length=1)
    changed_artifact_ids: list[Identifier] = Field(default_factory=list)
    impact_assessment_id: Identifier | None = None
    impact_analysis_evidence_ids: list[Identifier] = Field(default_factory=list)
    approval_evidence_ids: list[Identifier] = Field(default_factory=list)
    application_evidence_ids: list[Identifier] = Field(default_factory=list)
    status: Literal['PROPOSED', 'IMPACT_REVIEWED', 'APPROVED', 'REJECTED', 'APPLIED'] = 'PROPOSED'

    @model_validator(mode='after')
    def controlled_change(self):
        if self.status in {'IMPACT_REVIEWED', 'APPROVED', 'APPLIED'}:
            if self.impact_assessment_id is None:
                raise ValueError('Reviewed/approved/applied construction change requires impact assessment')
            if not self.impact_analysis_evidence_ids:
                raise ValueError('Reviewed/approved/applied construction change requires impact-analysis evidence')
        if self.status in {'APPROVED', 'APPLIED'} and not self.approval_evidence_ids:
            raise ValueError('Approved/applied construction change requires human approval evidence')
        if self.status == 'APPLIED' and not self.application_evidence_ids:
            raise ValueError('Applied construction change requires application evidence')
        return self


class LifecycleFeedbackRecord(Model):
    feedback_id: Identifier
    source_phase: Literal['COMMISSIONING', 'OPERATIONS', 'PERFORMANCE_REVIEW']
    observation: str
    affected_model_ids: list[Identifier] = Field(default_factory=list)
    affected_rule_ids: list[Identifier] = Field(default_factory=list)
    evidence_ids: list[Identifier] = Field(min_length=1)
    action: str | None = None
    status: Literal['OPEN', 'REVIEWED', 'INCORPORATED', 'REJECTED'] = 'OPEN'
