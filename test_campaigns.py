from itertools import combinations
from campaigns import group_templates, SAMPLE
from streamlit.testing.v1 import AppTest

def test_groups():
    groups,s=group_templates(SAMPLE,.65)
    assert groups==[[0,1,2],[3,4,5]]
    assert group_templates(['','','123','https://example.org'],.65)[0]==[]
    assert group_templates(['test'],.65)[0]==[]
    for cut in [.40,.65,.95]:
        groups,s=group_templates((SAMPLE*13)[:100],cut)
        assert all(s[i,j]>=cut-1e-9 for g in groups for i,j in combinations(g,2))

def test_ui():
    a=AppTest.from_file('app.py',default_timeout=35).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    click('Campaign explorer')
    a.slider[0].set_value(95).run()
    assert not a.exception
    click('Scan DEMO-001')
    assert a.session_state.source==SAMPLE[0]
    click('Review queue')
    click('Run 8 demo messages')
    click('Group similar messages')
    assert a.radio[0].value=='Review queue'
    click('Clear session data')
    assert 'batch' not in a.session_state

if __name__=='__main__':
    test_groups()
    test_ui()
    print('PASS')
