from lab import *
from streamlit.testing.v1 import AppTest

def test_data():
    fallback=lambda _:dict(label='unclassified',warnings=[])
    cases=build(demo_csv().encode(),fallback)
    assert len(cases)==10 and len(links_for(cases))==5
    assert sum(bool(c['links']) for c in cases)==8
    assert sum(c['loss'] or 0 for c in cases)==4050000
    assert cases[-1]['loss'] is None and cases[-2]['loss']==0
    assert 'refund@' not in str(cases) and '90000' not in str(cases)
    assert len(set(c['city'] for c in cases))==6
    assert build(b'message\nI lost Rs 350 today',fallback)[0]['suggested']==35000
    assert build(b'message\nI lost Rs 350 today',fallback)[0]['loss'] is None
    for raw in [b'wrong\na',b'message\n',b'message\n'+b'hello\n'*101,b'message,loss_inr\nA,-10',b'message\n\xff']:
        try:build(raw,fallback)
        except ValueError:continue
        raise AssertionError('invalid CSV accepted')
    assert pdf(cases,'Demo').startswith(b'%PDF')
    assert len(build(b'message\n'+100*b'hello\n',fallback))==100

def test_flow():
    a=AppTest.from_file('app.py',default_timeout=40).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    def view(name):
        a.radio(key='lab_view').set_value(name).run()
        assert not a.exception
    assert 'lab_cases' not in a.session_state
    click('Investigation Lab')
    click('Load fictional cases')
    assert len(a.session_state.lab_cases)==10
    view('Cases')
    next(b for b in a.selectbox if b.label=='Case status').select('Escalated')
    a.text_input[0].set_value('100.50')
    click('Save case changes')
    assert a.session_state.lab_cases[0]['loss']==10050
    assert a.session_state.lab_cases[0]['status']=='Escalated'
    for name in ['Losses','3D map','Reports']:view(name)
    click('Overview')
    assert not a.session_state.history
    click('Investigation Lab')
    click('Clear Lab')
    assert 'lab_cases' not in a.session_state
    click('Load fictional cases')
    click('Clear session data')
    assert 'lab_cases' not in a.session_state

if __name__=='__main__':
    test_data()
    test_flow()
    print('PASS')
