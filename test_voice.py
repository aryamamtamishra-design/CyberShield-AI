from voice import ROOT,read_clip,cues
from streamlit.testing.v1 import AppTest
import io, soundfile as sf, numpy as np

def test_voice():
    raw=(ROOT/'voice_demo.wav').read_bytes()
    assert 16000<len(read_clip(raw))<=960000
    assert 'Credential request' in cues('Tell me your password.')
    assert not cues('See you tomorrow at the park.')
    for seconds in (1,61):
        b=io.BytesIO()
        sf.write(b,np.zeros(16000*seconds),16000,format='WAV')
        try:read_clip(b.getvalue())
        except ValueError:continue
        raise AssertionError('Silence or excessive length allowed')
    a=AppTest.from_file('app.py',default_timeout=35).run()
    def click(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception
    click('Screen a voice note')
    click('Scan reviewed transcript')
    assert 'Credential request' in a.session_state.latest['voice_cues']
    click('Open investigation report & PDF')
    assert a.session_state.report_info['source']=='Voice transcript'
    click('Clear session data')
    assert 'voice_words' not in a.session_state and not a.session_state.history
if __name__=='__main__':
    test_voice()
    print('PASS')
