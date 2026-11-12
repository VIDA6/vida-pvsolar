"""Real authenticated HTTP/SQLite intake, with no live model or source-site service."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.panel.db import read
from app.panel.stage3_import import project_inputs_for
from app.panel import project_record, records
from test_vida_panel import env, client, login, HEADER, _headers


def payload(account):
    return {'schema':'solarsanj.project.v1','account_id':account,'transfer_id':'a'*32,
            'step1':{'fullname':'نمونه غیرمحرمانه','country':'ایران','city':'یزد','lat':'31.89','lng':'54.23',
                     'usage':'کارگاه','install_location':'roof','area':'۱۲۰','roof_slope':'15','description':'یک بال بام'},
            'step2':{'grid_possible':'yes','service_phase':'three','system_type':'hybrid','demand_watts':'15000',
                     'emergency':'yes','emergency_text':'روشنایی','total_kwh':'900','bill_name':'sample.pdf'},
            'step3':{'data_version':'2025-STEP3-V2','output':{'phase_balance':{'status':'preliminary'}},'hourly_production':{'slots':[1250]*96},'summary':{'totalWh':30000,'peakW':5000,'hourlyProfile':[1250]*96},
                     'items':[{'device':'روشنایی','watts':500,'count':2,'start':'10:00','end':'16:00'}]}}


def signed(client, env, email='transfer@example.com'):
    csrf = login(client, env, email)
    uid = client.get('/panel/api/session',headers=HEADER).json()['user']['id']
    return uid, _headers(csrf)


def send(client, headers, data):
    return client.post('/panel/api/solarsanj/project-transfer',headers=headers,json=data)


def test_all_stages_saved_private_without_running_tools(client, env):
    uid, headers = signed(client, env)
    data = payload(uid)
    result = send(client, headers, data)
    assert result.status_code == 200, result.text
    result = result.json()
    assert not result['tool_executed'] and not result['quota_charged']
    project = client.get('/panel/api/projects/'+result['project_id'],headers=HEADER).json()
    snapshot = project['external_snapshot']
    assert snapshot['stages']['step1']['area'] == 120
    assert snapshot['stages']['step1']['lat'] == 31.89
    assert snapshot['stages']['step2']['system_type'] == 'hybrid'
    assert snapshot['stages']['step2']['total_kwh'] == 900  # billing period not assumed daily
    assert snapshot['stages']['step3']['items'][0]['device'] == 'روشنایی'
    assert snapshot['stages']['step3']['output']['phase_balance']['status'] == 'preliminary'
    assert len(snapshot['stages']['step3']['hourly_production']['slots']) == 96
    assert 'bill_file_not_transferred' in snapshot['warnings']
    conversation = records.get_conversation(uid,result['conversation_id'])
    values = project_inputs_for(uid, conversation)
    assert values['system_sizing']['required_daily_energy_kwh'] == 30
    assert values['system_sizing']['peak_load_kw'] == 5
    assert 'required_energy_kwh' not in values.get('bess_sizing',{})
    facts = project_record.context_for_chat(uid,result['project_id'])['facts']
    assert any(f['section']=='site' and 'یزد' in f['value'] for f in facts)
    assert all(f['source']=='solarsanj' for f in facts)
    other = TestClient(app)
    other_uid, other_headers = signed(other,env,'other-transfer@example.com')
    assert other.get('/panel/api/projects/'+result['project_id'],headers=HEADER).status_code == 404
    assert other.get('/panel/api/conversations/'+result['conversation_id'],headers=HEADER).status_code == 404
    assert send(other,other_headers,data).status_code == 409
    with read() as c:
        assert c.execute('SELECT COUNT(*) FROM analyses').fetchone()[0] == 0
        assert c.execute('SELECT COUNT(*) FROM usage_events').fetchone()[0] == 0


def test_retry_and_double_click_do_not_duplicate_or_overwrite_old_project(client,env):
    uid,headers = signed(client,env)
    old = client.post('/panel/api/projects',headers=headers,json={'name':'پروژه قبلی'}).json()
    data = payload(uid)
    first = send(client,headers,data).json()
    again = send(client,headers,data).json()
    assert again['duplicate'] and again['project_id']==first['project_id']
    data['transfer_id']='b'*32
    another_click = send(client,headers,data).json()
    assert another_click['duplicate'] and another_click['conversation_id']==first['conversation_id']
    assert records.get_project(uid,old['id'])['name']=='پروژه قبلی'
    data['transfer_id']='a'*32
    data['step1']['city']='کرج'
    assert send(client,headers,data).status_code==409
    with read() as c:
        assert c.execute('SELECT COUNT(*) FROM projects').fetchone()[0]==2
        assert c.execute('SELECT COUNT(*) FROM conversations').fetchone()[0]==1


def test_parallel_retry_commits_one_project(client,env):
    uid,headers=signed(client,env)
    data=payload(uid)
    from app.panel.solarsanj_transfer import receive
    user={'id':uid,'role':'user'}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:receive(user,deepcopy(data)),range(2)))
    assert results[0]['project_id']==results[1]['project_id']
    assert sum(not r['duplicate'] for r in results)==1


@pytest.mark.parametrize('damage',['schema','latitude','size','missing_stage','nan','items','account'])
def test_invalid_transfer_writes_nothing(client,env,damage):
    uid,headers=signed(client,env)
    data=payload(uid)
    if damage=='schema':data['schema']='unknown'
    elif damage=='latitude':data['step1']['lat']='91'
    elif damage=='size':data['step1']['description']='a'*100001
    elif damage=='missing_stage':data['step2']={}
    elif damage=='nan':data['step1']['area']='nan'
    elif damage=='items':data['step3']['items']=[]
    elif damage=='account':data['account_id']='other-user'
    assert send(client,headers,data).status_code in {409,413,422}
    with read() as c:
        assert c.execute('SELECT COUNT(*) FROM projects').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM conversations').fetchone()[0]==0


def test_auth_csrf_and_archived_project_boundaries(client,env):
    uid,headers=signed(client,env)
    data=payload(uid)
    assert send(TestClient(app),HEADER,data).status_code==401
    assert send(client,HEADER,data).status_code==403
    result=send(client,headers,data).json()
    from app.panel.db import transaction
    with transaction() as c:c.execute('UPDATE projects SET archived=1 WHERE id=?',(result['project_id'],))
    assert send(client,headers,data).status_code==409
