from io import BytesIO
from streamlit.testing.v1 import AppTest
from bulk_lab import ingest,records,decisions
from lab import demo_csv
from engine import load_model,scan
from india_model import enrich
from triage import assess,DEMO
from lab_ui import batch_pdf

def test_bulk():
    m=load_model()
    texts=DEMO+['तुमचा ओटीपी पाठवा','आपका खाता बंद होगा','abhi payment karo','zzzqxzz']
    fast=decisions(m,texts)
    for text in texts:
        out=scan(m,text)
        if not out['known_terms']:out.update(label='unclassified',probabilities={})
        assert fast[text]==assess(text,enrich(text,out))[:2]
    for bad in (b'message\n'+100001*b'x\n',b'wrong\na',b'message\n\xff'):
        try:
            for _ in records(BytesIO(bad)):pass
        except ValueError:continue
        raise AssertionError
    b=ingest(BytesIO(demo_csv().encode()),m)
    assert (b.total,b.linked,b.loss)==(10,8,4050000)
    assert b.register().count(b'\n')==11 and b'refund@' not in b.register()
    assert batch_pdf(b).startswith(b'%PDF')
    b.close()
    batch=ingest(BytesIO(b'message,domain,city\n'+b'bank,shared.example,Nagpur\n'*520),m)
    a=AppTest.from_file('app.py',default_timeout=40).run()
    a.session_state['lab_store']=batch
    def click(label):
        next(x for x in a.button if x.label==label).click().run()
        assert not a.exception
    click('Investigation Lab')
    a.number_input[0].set_value(52).run()
    assert 'C520' in a.selectbox[-1].options
    a.radio(key='lab_view').set_value('Cases').run()
    a.number_input[0].set_value(11).run()
    a.text_input[0].set_value('100.25')
    click('Save case changes')
    assert batch.loss==10025
    for name in ['Losses','3D map','Reports']:
        a.radio(key='lab_view').set_value(name).run()
        assert not a.exception
    click('Prepare full CSV')
    click('Clear Lab')
    assert 'lab_store' not in a.session_state

if __name__=='__main__':test_bulk()
