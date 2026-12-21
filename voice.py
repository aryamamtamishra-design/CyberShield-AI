"""Short English voice notes. No audio or transcript in shared caches."""
import hashlib, io, json, math, re, tempfile, zipfile
from pathlib import Path
from threading import BoundedSemaphore
from runtime_guard import capacity,Busy
import numpy as np
import streamlit as st

ROOT=Path(__file__).parent
MODEL='vosk-model-small-en-us-0.15'
SHA='30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'
LIMIT=12_000_000
SAMPLE='This is an urgent call from your bank. Your account is blocked. Please tell me your password immediately.'
SLOTS=BoundedSemaphore(2)

def read_clip(raw):
    import soundfile as sf
    from scipy.signal import resample_poly
    if not raw or len(raw)>LIMIT: raise ValueError('Choose a clip up to 12 MB.')
    try:
        with sf.SoundFile(io.BytesIO(raw)) as f:
            rate=f.samplerate
            if f.format not in ('WAV','WAVEX','FLAC','MP3','OGG') or f.channels not in (1,2) or not 8000<=rate<=96000:
                raise ValueError('Use mono or stereo WAV, MP3, FLAC or OGG at 8–96 kHz.')
            if not .4 <= len(f)/rate <= 60: raise ValueError('Choose a clip between 0.4 and 60 seconds.')
            audio=f.read(frames=60*rate,dtype='float32',always_2d=True).mean(axis=1)
    except (RuntimeError,TypeError) as e:
        raise ValueError('Unreadable audio. Try exporting as a WAV file.') from e
    if len(audio)<.4*rate or not np.isfinite(audio).all():raise ValueError('Invalid audio samples.')
    audio=np.clip(audio,-1,1)
    if rate!=16000:
        factor=math.gcd(16000,rate)
        audio=resample_poly(audio,16000//factor,rate//factor)
    peak=float(np.abs(audio).max())
    if peak<.001:raise ValueError('No audible signal. Choose another clip.')
    return (audio*(30000/peak)).astype('<i2')

@st.cache_resource(show_spinner=False)
def speech_model():
    import vosk,requests
    vosk.SetLogLevel(-1)
    with tempfile.TemporaryDirectory() as temp:
        archive=Path(temp)/'model.zip'
        digest=hashlib.sha256()
        with requests.get('https://alphacephei.com/vosk/models/'+MODEL+'.zip',stream=True,timeout=(8,40)) as response, archive.open('wb') as dest:
            response.raise_for_status()
            for part in response.iter_content(256*1024):
                if dest.tell()+len(part)>45_000_000:raise ValueError('Unexpected model size')
                digest.update(part)
                dest.write(part)
        if digest.hexdigest()!=SHA:raise ValueError('Unexpected model checksum')
        with zipfile.ZipFile(archive) as z:z.extractall(temp)
        return vosk.Model(str(Path(temp)/MODEL))

def decode(pcm,model):
    from vosk import KaldiRecognizer
    recognizer=KaldiRecognizer(model,16000)
    chunks=[]
    for i in range(0,len(pcm),4000):
        if recognizer.AcceptWaveform(pcm[i:i+4000].tobytes()):
            chunks.append(json.loads(recognizer.Result())['text'])
    chunks.append(json.loads(recognizer.FinalResult())['text'])
    return ' '.join(t for t in chunks if t).strip()

def cues(t):
    checks=[
      ('Credential request',r'\b(tell|share|read|give|confirm|send|enter)\b.{0,65}\b(password|pin|otp|o t p|code|passcode)\b'),
      ('Payment request',r'\b(pay|transfer|wire|send money|gift card|deposit)\b'),
      ('Time pressure',r'\b(urgent|immediately|right now|within minutes|suspended|blocked)\b'),
      ('Remote access',r'\b(remote access|share your screen|install|anydesk|any desk)\b'),
      ('Secrecy',r"\b(do not tell|keep this secret|stay on the line|don't hang up)\b")]
    return [name for name,pat in checks if re.search(pat,' '.join(t.casefold().split()))]

def voice_page(hero,go,demo):
    ss=st.session_state
    hero('Voice screening','Listen to a short clip, check the transcript and review requests for money or sensitive information.')
    st.caption('Experimental English transcription on this server. Use only authorised, fictional or redacted clips. This tool cannot identify a speaker or detect cloned voices.')
    mode=st.radio('Audio source',['Demo call','Upload audio','Record','Paste transcript'],horizontal=True)
    key=str(ss.get('upload_id',0))
    source=None
    if mode=='Upload audio':
        source=st.file_uploader('Up to 60 seconds · 12 MB',max_upload_size=12,type=['mp3','wav','ogg','flac'],key='clip_'+key)
    elif mode=='Record':
        source=st.audio_input('Record up to 60 seconds',key='mic_'+key)
    if source and source.size>LIMIT: st.warning('Maximum file size is 12 MB.');return
    raw=(ROOT/'voice_demo.wav').read_bytes() if mode=='Demo call' else source.getvalue() if source else b''
    token=(mode,hashlib.sha256(raw).hexdigest())
    if ss.get('voice_token')!=token:
        ss.voice_token=token
        ss.voice_words=SAMPLE if mode=='Demo call' else ''
        ss.voice_origin='Provided demo script' if mode=='Demo call' else 'Manual transcript'
    if raw:
        try: pcm=read_clip(raw)
        except ValueError as e:st.warning(str(e));return
        if mode=='Demo call':st.caption('Fictional computer-generated call. The initial text is its script. Transcribe to replace it with recognised speech.')
        with st.container(border=True):
            st.audio(pcm.astype('float32')/32768,sample_rate=16000)
            peaks=[int(np.max(np.abs(part))) for part in np.array_split(pcm,108)]
            bars=''.join(f'<i style="height:{max(3,round(v/300))}%"></i>' for v in peaks)
            st.markdown(f'<div class="wave6" aria-hidden="true">{bars}</div>',unsafe_allow_html=True)
            st.caption(f'{len(pcm)/16000:.1f} seconds  ·  16 kHz mono  ·  Waveform shows audio volume')
            if st.button('Transcribe audio',type='primary',icon=':material/graphic_eq:'):
                try:
                    with st.spinner('Transcribing in English. First use loads the 40 MB recogniser…'):
                        with capacity(SLOTS): result=decode(pcm,speech_model())
                    if result:
                        ss.voice_words=result
                        ss.voice_origin='Vosk speech recognition'
                    else:st.warning('No words recognised. Enter or correct the text manually.')
                except Busy as ex:st.warning(str(ex))
                except Exception:
                    st.warning('Speech recognition is unavailable. The existing text is unchanged. Enter a transcript manually.')
    elif mode!='Paste transcript':
        st.info('Choose a clip or switch to Paste transcript.')
        return
    st.caption('Starting text · '+ss.voice_origin+' · Correct any errors and remove sensitive details before scanning.')
    words=st.text_area('Review transcript',key='voice_words',height=130,max_chars=10000)
    if words.strip():
        hits=cues(words)
        st.markdown('**Conversation clues**')
        if hits:st.warning(' · '.join(hits))
        else:st.info('No phrase rules matched. Safety is unknown.')
        st.caption('Phrase rules can miss context or negation. The next step applies a text classifier trained on messages, with no validated call accuracy.')
        def inspect():
            demo(ss.voice_words)
            ss.history[-1]['source']='Voice transcript'
            ss.latest['voice_cues']=cues(ss.voice_words)
            go('Message scanner')
        st.button('Scan reviewed transcript',on_click=inspect,type='primary')
