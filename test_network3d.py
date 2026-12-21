from io import BytesIO
from time import perf_counter
from advanced import networks,ranking
from bulk_lab import ingest
from lab import demo_csv
from engine import load_model
from network3d import snapshot,render,PAGE
from streamlit.testing.v1 import AppTest

def test_network():
    b=ingest(BytesIO(demo_csv().encode()),load_model())
    networks(b)
    group=ranking(b.db)[0][0]
    page=snapshot(b.db,group,0)
    assert page['cases']==4 and len(page['edges'])==6 and len(page['nodes'])==7
    for i,j in page['edges']:
        cid=int(page['nodes'][i][0][1:])
        tag=int(page['nodes'][j][0].split()[-1])
        assert b.db.execute('select 1 from edges where id=? and gid=?',(cid,tag)).fetchone()
    assert all(v not in render(page) for v in ['refund@upi','90000 00001','kyc.example'])
    assert '</script><b>' not in render({'nodes':['</script><b>']})
    b.close()
    a=AppTest.from_file('app.py',default_timeout=60).run()
    next(t for t in a.button if t.label=='Advanced Intelligence').click().run()
    a.radio(key='lab_advanced').set_value('3D network').run()
    assert not a.exception and len(a.get('iframe'))==2 and len(a.dataframe[0].value)==6
    a.selectbox[0].select(a.selectbox[0].options[1].split()[0]).run()
    assert not a.exception and len(a.dataframe[0].value)==2

def stress():
    f=BytesIO(b'message,domain\n')
    f.seek(0,2)
    for i in range(100000):f.write(f'Bank alert for reference {i},shared.example\n'.encode())
    b=ingest(f,load_model())
    start=perf_counter()
    networks(b)
    group,n,_,_=ranking(b.db)[0]
    assert n==100000
    first=snapshot(b.db,group,0)
    last=snapshot(b.db,group,99984)
    assert len(first['nodes'])==PAGE+1 and len(first['edges'])==PAGE
    assert last['cases']==16 and last['nodes'][15][0]=='C100000'
    print(n,b.seconds,perf_counter()-start,len(render(first)))
    b.close()
if __name__=='__main__':
    test_network()
    stress()
