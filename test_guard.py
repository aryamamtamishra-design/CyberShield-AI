from runtime_guard import *
import tomllib
from pathlib import Path
from unittest.mock import Mock
from investigator import allowed
import time

def test_runtime():
    cfg=tomllib.loads(Path(__file__).with_name('.streamlit').joinpath('config.toml').read_text())
    assert cfg['client']['showErrorDetails']=='none'
    assert cfg['server']['enableCORS'] and cfg['server']['enableXsrfProtection']
    assert cfg['server']['maxUploadSize']==50
    db=Mock()
    s=dict(page='Overview',history=[1],lab_store=db,lab_rev=3,source='private',report_info={},latest={},mail_text='example',
           disposition_1='old',voice_words='private',geo_input='private',batch={},mail_rev=2,lab_question='private')
    clear_history(s)
    assert 'report_info' not in s and 'latest' not in s and 'disposition_1' not in s and s['lab_store'] is db
    assert not expire_idle(s,1) and not expire_idle(s,1800)
    assert expire_idle(s,3600)
    db.close.assert_called_once()
    assert s==dict(page='Overview',history=[],lab_rev=4,mail_rev=3,upload_id=1,_last_activity=3600)
    with capacity(IMPORTS):
        try:
            with capacity(IMPORTS):raise AssertionError
        except Busy:pass
    try:
        with capacity(IMPORTS):raise RuntimeError
    except RuntimeError:pass
    with capacity(IMPORTS):pass
    claims=dict(iss='https://accounts.google.com',email_verified=True,email='a@example.org',sub='abc',exp=time.time()+60)
    for k,v in [('exp',float('inf')),('email',[]),('sub',' '),('iss','other')]:
        assert not allowed({**claims,k:v},['a@example.org'])

def test_flow():
    from streamlit.testing.v1 import AppTest
    a=AppTest.from_file('app.py',default_timeout=180).run()
    def click(label):
        next(x for x in a.button if x.label==label).click().run()
        assert not a.exception,label
    click('Investigation Lab')
    click('Load fictional cases')
    click('Overview')
    click('Bank alert')
    click('Scan history')
    click('Clear session history')
    assert not a.session_state.history and len(a.session_state.lab_cases)==10
    click('Clear session data')
    assert 'lab_cases' not in a.session_state
    click('Investigator access')
    assert any('locked' in e.value for e in a.warning)
    click('Connected accounts')
    assert a.text_area(key='mail_text').value==''
    a.text_area(key='mail_text').set_value('Urgent OTP payment').run()
    click('Scan email')
    click('Clear session data')
    assert not a.text_area(key='mail_text').value and 'mail_rows' not in a.session_state

if __name__=='__main__':
    test_runtime()
    test_flow()
    print('PASS guards')
