from advanced import *
from bulk_lab import ingest
from engine import load_model
from streamlit.testing.v1 import AppTest

def test_answers():
    m=load_model()
    b=ingest(io.BytesIO(demo_csv().encode()),m)
    for q in QUESTIONS:
        assert not answer(b,q)[0].startswith('I can'),q
    assert answer(b,QUESTIONS[0])[2][0][0]=='Nagpur'
    assert answer(b,'find UPI IDs connected to at least 2 complaints')[2][0][1]==2
    assert not answer(b,'find UPI IDs connected to more than 2 complaints')[2]
    assert answer(b,'total loss for Mumbai')[0].startswith('I can')
    assert answer(b,'drop table cases')[0].startswith('I can')
    assert answer(b,'total loss')[0].startswith('Total reported loss is ₹40,500')
    assert sorted(t[1] for t in ranking(b.db))==[2,2,4]
    assert 9 in b.words.find(7,.40)[0]
    b.close()
    data='message\nYour bank account is suspended verify now\nConfirm bank account blocked immediately\nDinner is at my house tonight\nOK\n'
    b=ingest(io.BytesIO(data.encode()),m)
    assert list(b.words.find(1,.95)[0])==[2]
    assert b.words.find(4) is None
    networks(b)
    assert not ranking(b.db)
    b.close()

def test_views():
    a=AppTest.from_file('app.py',default_timeout=60).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    click('Advanced Intelligence')
    click(QUESTIONS[2])
    assert a.dataframe
    for v in ['Similar messages','Connected groups','Ask assistant']:
        a.radio(key='lab_advanced').set_value(v).run()
        assert not a.exception and a.dataframe,v
    click('Open Lab')
    click('Load fictional cases')
    click('Advanced Intelligence')
    click('Clear session data')
    assert 'lab_store' not in a.session_state

if __name__=='__main__':
    test_answers()
    test_views()
