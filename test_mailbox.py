from unittest.mock import patch,Mock
from mailbox_ui import *
from streamlit.testing.v1 import AppTest
import tomllib
from pathlib import Path

def test_access():
    config=tomllib.loads(Path(__file__).with_name('MAIL.md').read_text().split('```toml')[1].split('```')[0].replace('TENANT_GUID','a'*36))['auth']
    for key,iss in [('gmail',GOOGLE),('outlook',MS+'a'*36+'/v2.0')]:
        claims=dict(exp=time.time()+60,iss=iss,sub='abc',aud=config[key]['client_id'])
        assert configuration(config,key) is False
        assert provider(config,claims)==key
        for k,v in [('exp',0),('aud','other'),('iss','https://example.org'),('sub','')]:
            assert provider(config,{**claims,k:v}) is None
        config[key]['client_kwargs']['scope']='openid email '+SCOPES[key][1]
        assert configuration(config,key) is True
        config[key]['client_kwargs']['scope']+=' Mail.Send'
        assert configuration(config,key) is None

def test_wires():
    def response(data):
        r=Mock(status_code=200)
        r.json.return_value=data
        return r
    for preview in (True,False):
        with patch('mailbox_ui.requests.get',side_effect=[response({'messages':[{'id':'abc'}]}),response({'payload':{'headers':[{'name':'Subject','value':'Hi'}]},'snippet':'Preview'})]) as get:
            row=read_inbox('gmail','fake',1,preview)[0]
            assert row[0]=='Hi' and bool(row[3])==preview
            assert ('snippet' in get.call_args.kwargs['params']['fields'])==preview
            assert get.call_args.kwargs['allow_redirects'] is False
        with patch('mailbox_ui.requests.get',return_value=response({'value':[{'subject':'Hi','bodyPreview':'Preview'}]})) as get:
            assert bool(read_inbox('outlook','fake',1,preview)[0][3])==preview
            assert ('bodyPreview' in get.call_args.kwargs['params']['$select'])==preview
    for code in (302,401,403,429,500):
        with patch('mailbox_ui.requests.get',return_value=Mock(status_code=code)):
            try:read_inbox('gmail','fake',1,False)
            except MailError as e:assert 'fake' not in str(e)
            else:raise AssertionError(code)
    m=parse_eml(b'Subject: Report\nContent-Type: text/html\n\n<b>Hello</b><img src="https://example.org">')
    assert m[3]=='Hello'

def test_app():
    a=AppTest.from_file('app.py',default_timeout=120).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    click('Check email')
    assert not any(b.label in ('Connect Gmail','Connect Outlook') for b in a.button)
    assert a.session_state.mail_mode=='Paste email'
    click('Scan email')
    assert 'mail_rows' not in a.session_state
    a.text_area(key='mail_text').set_value('Bank alert. Send your OTP now.').run()
    click('Scan email')
    assert len(a.session_state.mail_rows)==1 and a.session_state.mail_source=='Pasted email'
    assert not a.session_state.history
    click('Clear email and results')
    assert not a.text_area(key='mail_text').value and 'mail_rows' not in a.session_state
    click('Scan demo inbox')
    rows=a.session_state.mail_rows
    assert len(rows)==6 and 'example.org' not in str(rows) and not a.session_state.history
    print([r['Priority'] for r in rows])
    click('Clear session data')
    assert 'mail_rows' not in a.session_state

if __name__=='__main__':
    test_access()
    test_wires()
    test_app()
    print('PASS')
