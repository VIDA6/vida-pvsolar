"""User-facing response checks against the real BESS engine, without a model."""
from app.engineering_models import BessSizingInput
from app.services.bess import size_bess
from app.panel.chat_service import _authoritative_message


def test_peak_only_bess_does_not_claim_capacity_or_dump_engine_diagnostics():
    inputs = {'peak_power_kw': 12.165}
    result = size_bess(BessSizingInput(**inputs))
    answer = _authoritative_message(tool_id='bess_sizing', inputs=inputs,
        result=result, analysis_id='private-id', language='fa',
        origins={'peak_power_kw': 'solarsanj-stage3'})
    assert result['status'] == 'NOT_CHECKED'
    assert '12.165' in answer and 'ظرفیت و تعداد باتری قابل تعیین نیست' in answer
    assert 'مدت پشتیبانی' in answer
    assert '/panel/api/' not in answer and 'Reserve is added' not in answer
    assert 'NOT_CHECKED' not in answer and 'peak_power_kw=' not in answer
    assert result['assumptions'] and result['limitations']


def test_known_energy_does_not_ask_for_loads_and_duration_again():
    inputs = {'required_energy_kwh': 15, 'peak_power_kw': 3}
    result = size_bess(BessSizingInput(**inputs))
    answer = _authoritative_message(tool_id='bess_sizing', inputs=inputs,
        result=result, analysis_id='private-id', language='fa')
    assert 'عمق دشارژ' in answer
    assert 'مدت پشتیبانی باید مشخص' not in answer


def test_generic_not_checked_notice_is_not_duplicated():
    answer = _authoritative_message(tool_id='bess_sizing', inputs={},
        result={'status':'NOT_CHECKED','result':{'nominal_energy_requirement_kwh':10}},
        analysis_id='private-id', language='fa')
    assert answer.count('نتیجه مقدماتی است') == 1
    assert answer.count('طراحی نهایی تأییدشده نیست') == 1
