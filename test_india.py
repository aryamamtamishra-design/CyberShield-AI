import time
from streamlit.testing.v1 import AppTest
from investigator import allowed,report_pdf
from media_scan import analyse_code,decode,ocr,picture,sample
from india_model import EXAMPLES,hint

def test_policy():
    claims=dict(iss='https://accounts.google.com',email_verified=True,email='a@example.org',sub='test',exp=time.time()+30)
    users=['a@example.org']
    assert allowed(claims,users)
    assert not allowed(claims,[])
    for k,v in [('iss','x'),('email_verified',False),('exp',0),('email','other@example.org')]:
        assert not allowed({**claims,k:v},users)
    assert not allowed({},users)

def test_media():
    assert 'Duplicate payment fields' in decode(picture(sample(True)))[0][1]
    assert 'OTP' in ocr(picture(sample(False)),'eng')
    assert 'Shortened URL' in analyse_code('http://bit.ly/example')[1]
    assert 'Numeric IP address' in analyse_code('https://192.0.2.1')[1]
    assert analyse_code('upi://pay?pa=demo@example&am=-10')[1]
    assert analyse_code('javascript:foo')[1]
    for key,t in EXAMPLES.items(): assert hint(t).startswith(key)

def test_app():
    a=AppTest.from_file('app.py',default_timeout=40).run()
    def click(name):
        next(b for b in a.button if b.label==name).click().run()
        assert not a.exception,name
    for lang in EXAMPLES:
        click(lang)
        assert a.session_state.latest['india']
    click('Open investigation report & PDF')
    pdf=report_pdf(a.session_state.report_info)
    assert pdf.startswith(b'%PDF')
    click('Investigator access')
    assert any('locked' in w.value for w in a.warning)
    click('Screenshot & QR')
    click('Extract text')
    click('Analyse reviewed text')
    assert 'OTP' in a.session_state.source
    click('Screenshot & QR')
    a.radio[0].set_value('QR analysis').run()
    click('Inspect QR code')
    assert a.session_state.media_result[0][1]
    click('Clear session data')
    assert 'media_result' not in a.session_state

if __name__=='__main__':
    test_policy()
    test_media()
    test_app()
    print('PASS')
