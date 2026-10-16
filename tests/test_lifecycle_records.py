from datetime import date, datetime, timezone
import pytest
from pydantic import ValidationError

from app.platform.lifecycle_records import (
    ControlledDocument, DocumentRegister, VendorDeviationRecord, BidCriterion, TechnicalBidEvaluation,
    AssetRegisterItem, PunchItem, HandoverRecord, AlarmEvent, WarrantyRecord, LessonsLearnedRecord,
    EngineeringRule, ChecklistItem, CompletenessMatrix, ValueEngineeringRecord, ConstructionChangeRecord,
    LifecycleFeedbackRecord,
)


def test_controlled_document_and_register_require_traceable_issue():
    with pytest.raises(ValidationError):
        ControlledDocument(document_id='sld', document_type='SLD', title='SLD', discipline='ELECTRICAL',
                           revision='A', status='ISSUED', source='engineering')
    doc = ControlledDocument(document_id='sld', document_type='SLD', title='SLD', discipline='ELECTRICAL',
                             revision='A', status='ISSUED', source='engineering', evidence_ids=['file.sld.a'])
    assert DocumentRegister(documents=[doc]).current_documents()[0].revision == 'A'


def test_vendor_deviation_and_bid_acceptance_cannot_bypass_evidence():
    with pytest.raises(ValidationError):
        VendorDeviationRecord(deviation_id='d1', vendor='v', requirement_id='r', proposed_deviation='x',
                              technical_impact='y', evidence_ids=['submittal'], disposition='ACCEPTED')
    criterion = BidCriterion(criterion_id='c1', requirement='Voc', critical=True, status='FAIL', evidence_ids=['calc'])
    with pytest.raises(ValidationError):
        TechnicalBidEvaluation(evaluation_id='e1', vendor='v', equipment_category='module', criteria=[criterion],
                               recommendation='TECHNICALLY_ACCEPTABLE')


def test_asset_and_handover_states_require_evidence_and_closed_critical_punch():
    with pytest.raises(ValidationError):
        AssetRegisterItem(asset_id='inv1', tag='INV-01', asset_type='inverter', baseline_id='asbuilt1', status='INSTALLED')
    punch = PunchItem(punch_id='p1', description='grounding missing', discipline='ELECTRICAL', severity='CRITICAL',
                      asset_or_location='INV-01', raised_evidence_ids=['photo'])
    with pytest.raises(ValidationError):
        HandoverRecord(handover_id='h1', as_built_baseline_id='a', commissioning_baseline_id='c',
                       document_ids=['asbuilt'], punch_items=[punch], accepted=True, acceptance_evidence_ids=['sign'])


def test_alarm_timestamp_and_warranty_period_are_validated():
    with pytest.raises(ValidationError):
        AlarmEvent(event_id='a1', asset_id='inv1', occurred_at=datetime(2026, 1, 1), severity='ALARM',
                   event_code='trip', message='trip', source='scada')
    AlarmEvent(event_id='a2', asset_id='inv1', occurred_at=datetime(2026, 1, 1, tzinfo=timezone.utc), severity='ALARM',
               event_code='trip', message='trip', source='scada')
    with pytest.raises(ValidationError):
        WarrantyRecord(warranty_id='w', asset_id='m1', provider='oem', start_date=date(2027,1,1),
                       end_date=date(2026,1,1), terms_reference='warranty', evidence_ids=['doc'])


def test_lessons_rules_and_checklist_are_evidence_driven():
    LessonsLearnedRecord(lesson_id='l1', lifecycle_stage='COMMISSIONING', observation='x',
                         root_cause_or_context='y', lesson='z', evidence_ids=['ncr.1'])
    with pytest.raises(ValidationError):
        EngineeringRule(rule_id='r1', discipline='PV', statement='x', source='lesson', status='APPROVED')
    matrix = CompletenessMatrix(matrix_id='m1', stage='DETAILED_ENGINEERING', items=[
        ChecklistItem(item_id='c1', description='utility data', discipline='GRID', critical=True)
    ])
    assert matrix.blockers() == ['c1']


def test_value_engineering_construction_change_and_feedback_keep_traceability():
    with pytest.raises(ValidationError):
        ValueEngineeringRecord(ve_id='v1', problem='module', alternatives=['A','B'], selected_alternative='C',
                               technical_effect='x', evidence_ids=['eval'])
    with pytest.raises(ValidationError):
        ConstructionChangeRecord(change_id='c1', description='route', from_revision_ids=['A'],
                                 proposed_revision_ids=['B'], reason='site', affected_systems=['DC'],
                                 status='APPROVED')
    fb = LifecycleFeedbackRecord(feedback_id='f1', source_phase='OPERATIONS', observation='higher clipping',
                                 affected_model_ids=['yield'], evidence_ids=['scada.2026'])
    assert fb.status == 'OPEN'
