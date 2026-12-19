import streamlit as st
import pandas as pd
import plotly.express as px
import json
from datetime import datetime, timezone
from engine import ROOT, load_model, scan
st.set_page_config(page_title='CyberShield AI',page_icon='🛡️',layout='wide')
st.markdown('''<style>
.block-container{max-width:1280px;padding-top:2.2rem;padding-bottom:3rem} [data-testid="stMetric"]{background:#131e30;border:1px solid #26364c;border-radius:14px;padding:18px} [data-testid="stSidebar"]{border-right:1px solid #26364c} .hero{padding:24px 28px;border:1px solid #26465c;border-radius:18px;background:linear-gradient(110deg,#102b40,#131e30);margin-bottom:24px} .hero h1{margin:0;font-size:2.1rem;color:#f1f5f9} .hero p{color:#a5c4d8;margin:8px 0 0} .eyebrow{color:#67e8f9;font-size:.75rem;letter-spacing:.18em;font-weight:700} div.stButton>button{border-radius:10px} .block-container{max-width:1200px;padding-top:4.5rem}
.hero{position:relative;overflow:hidden;padding:28px 32px;background:radial-gradient(circle at 90% 40%,#105668,transparent 33%),linear-gradient(110deg,#102538,#0d192b);border-color:#234555}
.hero:after{content:'';position:absolute;width:265px;height:265px;right:-20px;top:-55px;background:repeating-radial-gradient(circle,transparent 0 20px,#70e9fc33 21px 22px),conic-gradient(transparent 70%,#4bf6d044 99%,transparent);border-radius:50%}
.hero h1,.hero p,.eyebrow{position:relative;z-index:1;max-width:78%}
.eyebrow{color:#5ae0ce}
.standby,.verdict{background:#101d30;border:1px solid #253a54;border-radius:18px;padding:20px}
.standby{text-align:center;padding:38px 18px}.standby p{color:#a6bad2;font-size:.92rem;margin:8px auto}
.radar{width:146px;height:146px;border-radius:50%;margin:0 auto 23px;border:1px solid #328e9b;background:radial-gradient(circle at 73% 34%,#95ffec 0 3px,transparent 4px),radial-gradient(circle at 36% 69%,#38bdf8 0 2px,transparent 3px),repeating-radial-gradient(circle,#3dbfb644 0 1px,transparent 2px 18px),conic-gradient(from 45deg,transparent 0 70%,#39dfcd77);box-shadow:0 0 35px #10cbc31c}
.verdict{border-left:4px solid var(--tone)}.verdict div{font-size:1.45rem;font-weight:650;color:var(--tone)}.verdict small{color:#b9cde1;letter-spacing:.14em}
.verdict b,.track strong{float:right}.track{font-size:.92rem}.track>div{margin-top:5px;background:#233248;border-radius:8px;overflow:hidden}.track>div>div{height:7px;border-radius:8px}
@media(max-width:760px){.hero:after{display:none}.hero{padding:18px}.hero p,.hero h1,.eyebrow{max-width:100%}.hero h1{font-size:1.7rem}}
</style>''',unsafe_allow_html=True)
@st.cache_resource
def model(): return load_model()
@st.cache_data
def metadata(): return json.loads((ROOT/'metrics.json').read_text()),json.loads((ROOT/'report.json').read_text())
m,r=metadata(); t=m['test_report']; colors={'ham':'#34d399','spam':'#fbbf24','smishing':'#fb7185'}
if 'history' not in st.session_state: st.session_state.history=[]
with st.sidebar:
    st.title('🛡️ CyberShield AI'); st.caption('SMS SCREENING / v1.1')
    page=st.radio('Workspace',['Overview','Message scanner','Compare messages','Threat analysis','Model analytics','Dataset insights','Scan history','About project'],label_visibility='collapsed')
    st.divider(); st.caption('TF-IDF  /  LOGISTIC REGRESSION'); st.caption('Arya Mishra · Research prototype')
def hero(title,subtitle):
    st.markdown(f'<div class="hero"><div class="eyebrow">CYBERSHIELD AI  /  SMS ANALYSIS</div><h1>{title}</h1><p>{subtitle}</p></div>',unsafe_allow_html=True)
def chart(fig):
    fig.update_layout(template='plotly_dark',paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=10,r=10,t=35,b=10),font=dict(color='#cbd5e1')); st.plotly_chart(fig,use_container_width=True)
def distribution():
    d=pd.DataFrame(list(r['cleaned_counts'].items()),columns=['Class','Messages']); chart(px.pie(d,names='Class',values='Messages',hole=.65,color='Class',color_discrete_map=colors))
examples = {
    'College plans': 'Can we meet at college tomorrow at 10?',
    'Prize offer': 'Free entry to win a prize! Text WIN to 80000 now',
    'Bank alert': 'Your bank account will be blocked. Verify your OTP immediately.',
}
ss = st.session_state
names = {'ham':'Legitimate', 'spam':'Spam', 'smishing':'SMS phishing'}
def classify(message):
    out = scan(model(),message)
    if not out['known_terms']:
        out.update(label='unclassified', probabilities={}, features=[])
    return out

def record():
    ss.pop('latest',None)
    ss.pop('issue',None)
    if not ss.message.strip():
        ss.issue='Enter a message or try an example.'
        return
    out=classify(ss.message)
    row={'time_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
         'class':out['label'],'score':max(out['probabilities'].values(),default=None),
         'indicators':'; '.join(out['warnings'])}
    ss.latest=out
    ss.history.append(row)
    ss.history=ss.history[-100:]

def demo(value):
    ss.message=value
    record()

def clear():
    for k in ('message','latest','issue','comparison','left_sms','right_sms'):
        ss.pop(k,None)
    ss.history=[]

def scores(out):
    label=out['label']
    if label=='unclassified':
        st.warning('No vocabulary matched. The model cannot classify this message.')
        return
    score=out['probabilities'][label]
    st.markdown(f"""<div class="verdict" style="--tone:{colors[label]}"><small>MODEL PREDICTION</small>
    <div>{names[label]} <b>{score:.1%}</b></div></div>""",unsafe_allow_html=True)
    for k in names:
        v=out['probabilities'][k]
        st.markdown(f'<div class="track">{names[k]}<strong>{v:.1%}</strong><div><div style="width:{100*v}%;background:{colors[k]}"></div></div></div>',unsafe_allow_html=True)
    st.caption('These scores compare classes. They do not measure the chance of fraud.')
    if score<.6:
        st.warning('Review manually. The top model score is below 60%.')
    elif label=='ham' and out['warnings']:
        st.warning('The model predicts legitimate, but a warning rule matched. Check the sender.')
    elif label=='ham':
        st.info('A legitimate prediction cannot guarantee safety.')
    elif label=='spam':
        st.warning('Possible unsolicited message. Check the sender before replying.')
    else:
        st.error('Possible phishing. Verify the request independently before acting.')

def evidence(out):
    st.markdown('**Rule matches**')
    st.write(' · '.join(out['warnings']) or 'No configured rules matched.')
    if out['features']:
        st.markdown('**Words supporting this prediction**')
        st.caption('Positive contributions to the predicted class score, separate from the rules above.')
        chart(px.bar(pd.DataFrame(out['features'][::-1],columns=['Term','Contribution']),x='Contribution',y='Term',orientation='h',color_discrete_sequence=['#45dacd']).update_layout(height=295))
    if ss.history:
        info={**ss.history[-1],'class_scores':out['probabilities'],'model':m['winner'],'note':'Experimental SMS classifier. Scores are uncalibrated.'}
        st.download_button('Download scan report',json.dumps(info,indent=2),'CyberShield-scan.json','application/json')
        st.caption('The report excludes message text and extracted words.')

with st.sidebar:
    st.caption(f"{len(ss.history)} recent scans in this session")
    st.button('Clear session data',on_click=clear,use_container_width=True)
if page in ['Overview','Message scanner']:
    hero('SMS threat scanner' if page=='Overview' else page,'Screen an English SMS for spam or phishing. Try a fictional example first.')
    left,right=st.columns([1.17,1],gap='large')
    with left:
        st.subheader('Scan a message')
        st.caption('Choose an example to run a scan instantly.')
        for col,(key,value) in zip(st.columns(3),examples.items()):
            col.button(key,on_click=demo,args=(value,),use_container_width=True)
        st.text_area('Message to analyse',key='message',height=130,max_chars=10000,placeholder='Paste a redacted SMS here…',on_change=lambda: ss.pop('latest',None))
        st.button('Analyse message',type='primary',on_click=record,use_container_width=True)
        st.caption('Processed on this server. Remove real OTPs, account numbers and personal details first.')
        if ss.get('issue'): st.warning(ss.issue)
    with right:
        st.subheader('Scan result')
        if 'latest' in ss: scores(ss.latest)
        else:
            st.markdown("""<div class="standby"><div class="radar"></div><b>Ready to scan</b>
            <p>Your prediction and class scores will appear here.</p></div>""",unsafe_allow_html=True)
    if 'latest' in ss:
        with st.expander('Why this result?  ·  Warning indicators and report',expanded=True):
            evidence(ss.latest)
    if page=='Overview':
        st.divider()
        st.subheader('Model performance')
        st.caption('Held-out test set of 870 messages. The model identified 68 of 79 phishing messages.')
        for c,(label,value) in zip(st.columns(4),[('Test accuracy',f"{t['accuracy']:.2%}"),('Macro F1',f"{t['macro avg']['f1-score']:.2%}"),('Phishing recall',f"{t['smishing']['recall']:.2%}"),('Cleaned corpus',f"{r['cleaned']:,}")]): c.metric(label,value)
elif page=='Compare messages':
    hero(page,'Edit two examples to see how wording affects the same trained classifier.')
    st.caption('Use fictional or redacted messages. Comparisons stay out of scan history.')
    with st.form('compare'):
        a,b=st.columns(2)
        first=a.text_area('Message A',examples['College plans'],key='left_sms',max_chars=10000)
        second=b.text_area('Message B',examples['Bank alert'],key='right_sms',max_chars=10000)
        if st.form_submit_button('Compare messages',type='primary'):
            ss.pop('comparison',None)
            if first.strip() and second.strip(): ss.comparison=[classify(first),classify(second)]
            else: st.warning('Fill in both messages.')
    if 'comparison' in ss:
        x,y=ss.comparison
        if x['probabilities'] and y['probabilities']:
            delta=100*(y['probabilities']['smishing']-x['probabilities']['smishing'])
            st.info(f'Change in phishing score from A to B   {delta:+.1f} percentage points')
        for i,(col,out) in enumerate(zip(st.columns(2),ss.comparison)):
            with col:
                st.subheader('Message '+('A','B')[i])
                scores(out)
                st.write('Rule matches')
                st.caption(' · '.join(out['warnings']) or 'None')
elif page=='Threat analysis':
    hero('Threat analysis','Inspect the latest scan and the evidence behind it.')
    if 'latest' in ss:
        scores(ss.latest)
        evidence(ss.latest)
    else: st.info('Run a scan from Overview or Message scanner first.')
elif page=='Model analytics':
    hero('Model analytics','Measured validation and held-out test performance.')
    d=pd.DataFrame(m['validation_best']); chart(px.bar(d,x='model',y=['accuracy','macro_f1','smishing_recall'],barmode='group')); st.caption('Validation results; model selected by macro F1.')
    chart(px.imshow(m['confusion_matrix'],x=m['labels'],y=m['labels'],text_auto=True,labels={'x':'Predicted','y':'Actual'},color_continuous_scale='Blues'))
    st.dataframe(pd.DataFrame({k:t[k] for k in m['labels']}).T,use_container_width=True); st.caption('Held-out test set: 870 messages. Near-duplicate leakage not independently audited.')
elif page=='Dataset insights':
    hero('Dataset insights','Data cleaning, class balance and feature extraction.')
    distribution(); st.dataframe(pd.DataFrame({'Raw':r['raw_counts'],'Cleaned':r['cleaned_counts'],'Mean words':r['mean_words']}),use_container_width=True); st.metric('TF-IDF features',r['features']); st.dataframe(pd.DataFrame({k:v['classes'] for k,v in r['splits'].items()}),use_container_width=True)
elif page=='Scan history':
    hero('Scan history','Last 100 scans in this session. History excludes message text.')
    d=pd.DataFrame(st.session_state.history)
    if d.empty: st.info('No scans yet.')
    else:
        selected=st.multiselect('Filter class',list(colors)+['unclassified'],default=list(colors)+['unclassified']); d=d[d['class'].isin(selected)]; st.dataframe(d,use_container_width=True); st.download_button('Export CSV',d.to_csv(index=False),'scan_history.csv','text/csv')
        st.button('Clear session history',on_click=clear)
else:
    hero('About CyberShield AI','Independent educational prototype · Arya Mishra')
    st.write('SMS → TF-IDF → Logistic Regression → classification + separate warning rules. Designed as a cybercrime screening demonstration, not an official MARVEL product.')
    st.markdown('**Sources:** [SMS Phishing Dataset](https://doi.org/10.17632/f45bkkt8pr.1) (CC BY 4.0); [UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) (supplementary overlap check).')
    st.write('Limitations: English-focused, uncalibrated scores, 11 of 79 phishing messages missed on test data, near-duplicates not audited. No full complaint classification.')
