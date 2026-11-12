"""SolarSanj 24:00 must remain a day boundary, not become 00:00."""
import pytest
from app.panel.errors import PanelError
from app.panel.stage3_import import validate_stage3
from test_solarsanj_project_transfer import payload, signed, send
from test_vida_panel import env, client


@pytest.mark.parametrize('value',['24:00','۲۴:۰۰'])
def test_end_of_day_survives_full_project_http_intake_and_replay(client,env,value):
    uid,headers=signed(client,env)
    data=payload(uid)
    data['step3']['items'][0].update(start='00:00',end=value)
    data['step3']['summary'].update(totalWh=24000,peakW=1000,hourlyProfile=[1000]*96)
    result=send(client,headers,data)
    assert result.status_code==200,result.text
    first=result.json()
    project=client.get('/panel/api/projects/'+first['project_id'],headers={'X-VIDA-Panel':'1'}).json()
    item=project['external_snapshot']['stages']['step3']['items'][0]
    assert item['start']=='00:00' and item['end']=='24:00'
    assert project['external_snapshot']['mapped_inputs']['system_sizing']['required_daily_energy_kwh']==24
    again=send(client,headers,data).json()
    assert again['duplicate'] and again['project_id']==first['project_id']


def test_source_allows_start_at_day_boundary_for_overnight_schedule():
    data=payload('example-user')['step3']
    data['items'][0].update(start='24:00',end='06:00')
    item=validate_stage3(data)['items'][0]
    assert item['start']=='24:00' and item['end']=='06:00'


@pytest.mark.parametrize('field,value',[('end','24:01'),('end','24:30'),('end','25:00'),('start','24:59'),('end','23:60'),('end','-1:00')])
def test_invalid_schedule_still_rejected(field,value):
    data=payload('example-user')['step3']
    data['items'][0][field]=value
    with pytest.raises(PanelError) as caught:validate_stage3(data)
    assert caught.value.code=='STAGE3_VALUE_INVALID'


def test_summary_peak_time_cannot_be_end_of_day():
    data=payload('example-user')['step3']
    data['summary']['peakHour']='24:00'
    with pytest.raises(PanelError):validate_stage3(data)
