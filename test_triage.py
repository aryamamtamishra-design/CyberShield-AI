from triage import parse_batch, assess, DEMO
from engine import scan,load_model
from streamlit.testing.v1 import AppTest

def test_import():
    assert parse_batch(b'\xef\xbb\xbfmessage\n"Hello, there"\n')==['Hello, there']
    assert len(parse_batch(b'message\n'+100*b'text\n'))==100
    for invalid in [b'message\n',b'message\n\xff',b'message\nx,y',b'wrong\nx',b'message\n'+101*b'x\n',b'message\n'+2001*b'a',b'message\n"oops',b'message\n   ']:
        try: parse_batch(invalid)
        except ValueError: continue
        raise AssertionError('Accepted invalid CSV')

def test_queue():
    a=AppTest.from_file('app.py',default_timeout=45).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    click('Review queue')
    click('Run 8 demo messages')
    ss=a.session_state
    assert len(ss.batch['rows'])==8
    assert ss.batch['rows'][0]['Priority']=='Review first'
    assert all(text not in str(ss.batch['rows']) for text in DEMO)
    click('Escalate')
    assert ss.batch['rows'][0]['Status']=='Escalate'
    click('Reopen')
    click('Dismiss')
    assert ss.batch['rows'][0]['Status']=='Dismiss'
    a.selectbox(key='q_status').select('Open').run()
    assert len(a.dataframe[0].value)==7
    a.selectbox(key='q_status').select('All statuses').run()
    a.selectbox(key='case_pick').select('SMS-002').run()
    click('Open full scan & map')
    assert ss.source==DEMO[1] and ss.latest['places']
    assert ss.latest['review'][0]=='Delivery & customs'
    click('Review queue')
    assert ss.batch['rows'][0]['Status']=='Dismiss'
    click('Clear session data')
    assert 'batch' not in ss and 'latest' not in ss and not ss.history

if __name__=='__main__':
    test_import()
    model=load_model()
    for text in DEMO:
        out=scan(model,text)
        print(out['label'],assess(text,out))
    test_queue()
    print('PASS')
