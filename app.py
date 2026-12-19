import streamlit as st
import pandas as pd
import plotly.express as px
import json
from datetime import datetime, timezone
from engine import ROOT, load_model, scan
st.set_page_config(page_title='CyberShield AI',page_icon='🛡️',layout='wide')
st.markdown('''<style>
.block-container{max-width:1280px;padding-top:2.2rem;padding-bottom:3rem} [data-testid="stMetric"]{background:#131e30;border:1px solid #26364c;border-radius:14px;padding:18px} [data-testid="stSidebar"]{border-right:1px solid #26364c} .hero{padding:24px 28px;border:1px solid #26465c;border-radius:18px;background:linear-gradient(110deg,#102b40,#131e30);margin-bottom:24px} .hero h1{margin:0;font-size:2.1rem;color:#f1f5f9} .hero p{color:#a5c4d8;margin:8px 0 0} .eyebrow{color:#67e8f9;font-size:.75rem;letter-spacing:.18em;font-weight:700} div.stButton>button{border-radius:10px} </style>''',unsafe_allow_html=True)
@st.cache_resource
def model(): return load_model()
@st.cache_data
def metadata(): return json.loads((ROOT/'metrics.json').read_text()),json.loads((ROOT/'report.json').read_text())
m,r=metadata(); t=m['test_report']; colors={'ham':'#34d399','spam':'#fbbf24','smishing':'#fb7185'}
if 'history' not in st.session_state: st.session_state.history=[]
with st.sidebar:
    st.title('🛡️ CyberShield AI'); st.caption('THREAT INTELLIGENCE / v1.0')
    page=st.radio('Workspace',['Overview','Message scanner','Threat analysis','Model analytics','Dataset insights','Scan history','About project'],label_visibility='collapsed')
    st.divider(); st.caption('LOCAL ML ENGINE · NO API REQUIRED'); st.caption('Arya Mishra · Research prototype')
def hero(title,subtitle):
    st.markdown(f'<div class="hero"><div class="eyebrow">CYBERSHIELD / INTELLIGENCE WORKSPACE</div><h1>{title}</h1><p>{subtitle}</p></div>',unsafe_allow_html=True)
def chart(fig):
    fig.update_layout(template='plotly_dark',paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=10,r=10,t=35,b=10),font=dict(color='#cbd5e1')); st.plotly_chart(fig,use_container_width=True)
def distribution():
    d=pd.DataFrame(list(r['cleaned_counts'].items()),columns=['Class','Messages']); chart(px.pie(d,names='Class',values='Messages',hole=.65,color='Class',color_discrete_map=colors))
def result(out):
    a,b=st.columns(2); a.metric('Predicted class',out['label'].upper()); b.metric('Model score',f"{max(out['probabilities'].values()):.1%}")
    for k,v in out['probabilities'].items(): st.progress(v,text=f'{k.upper()} · {v:.1%}')
    st.caption('Scores are uncalibrated model probabilities, not verified fraud risk.')
    if not out['known_terms']: st.warning('No recognised vocabulary; prediction is unreliable.')
    if out['label']=='smishing': st.error('Potential phishing. Do not share credentials or follow links; verify independently.')
    elif out['label']=='spam': st.warning('Potential unwanted message. Verify the sender before responding.')
    else: st.info('Predicted legitimate; this does not guarantee safety.')
    st.subheader('Rule-based warning indicators'); st.write(' • '.join(out['warnings']) or 'No configured indicators matched.')
    st.caption('Rules are separate from the trained classifier.')
    if out['features']:
        st.subheader('Features supporting the predicted class'); chart(px.bar(pd.DataFrame(out['features'],columns=['Term','Contribution']),x='Contribution',y='Term',orientation='h',color_discrete_sequence=['#38bdf8']))
    st.caption('For suspected financial cyber fraud in India: call 1930 or visit cybercrime.gov.in.')
if page in ['Overview','Message scanner']:
    hero('Intelligence overview' if page=='Overview' else 'Message scanner','Screen suspicious SMS with a locally trained NLP classifier.')
    if page=='Overview':
        for c,(label,value) in zip(st.columns(4),[('Test accuracy',f"{t['accuracy']:.2%}"),('Macro F1',f"{t['macro avg']['f1-score']:.2%}"),('Cleaned corpus',f"{r['cleaned']:,}"),('Threat classes','3')]): c.metric(label,value)
    with st.form('scanner'):
        text=st.text_area('Message to analyse',placeholder='Paste a message here…',height=150,max_chars=10000); submitted=st.form_submit_button('Analyse message',type='primary',use_container_width=True)
    if submitted:
        try:
            out=scan(model(),text); st.session_state.latest=out; st.session_state.history.append({'time_utc':datetime.now(timezone.utc).isoformat(),'class':out['label'],'score':max(out['probabilities'].values()),'indicators':'; '.join(out['warnings'])})
        except ValueError as e:
            st.session_state.pop("latest",None)
            st.warning(str(e))
    if 'latest' in st.session_state: result(st.session_state.latest)
    if page=='Overview': st.subheader('Corpus composition'); distribution()
elif page=='Threat analysis':
    hero('Threat analysis','Inspect the latest scan and its supporting evidence.')
    if 'latest' in st.session_state: result(st.session_state.latest)
    else: st.info('Run a message scan first.')
elif page=='Model analytics':
    hero('Model analytics','Measured validation and held-out test performance.')
    d=pd.DataFrame(m['validation_best']); chart(px.bar(d,x='model',y=['accuracy','macro_f1','smishing_recall'],barmode='group')); st.caption('Validation results; model selected by macro F1.')
    chart(px.imshow(m['confusion_matrix'],x=m['labels'],y=m['labels'],text_auto=True,labels={'x':'Predicted','y':'Actual'},color_continuous_scale='Blues'))
    st.dataframe(pd.DataFrame({k:t[k] for k in m['labels']}).T,use_container_width=True); st.caption('Held-out test set: 870 messages. Near-duplicate leakage not independently audited.')
elif page=='Dataset insights':
    hero('Dataset insights','Data cleaning, class balance and feature extraction.')
    distribution(); st.dataframe(pd.DataFrame({'Raw':r['raw_counts'],'Cleaned':r['cleaned_counts'],'Mean words':r['mean_words']}),use_container_width=True); st.metric('TF-IDF features',r['features']); st.dataframe(pd.DataFrame({k:v['classes'] for k,v in r['splits'].items()}),use_container_width=True)
elif page=='Scan history':
    hero('Scan history','Session-only records; message text is not retained in the history.')
    d=pd.DataFrame(st.session_state.history)
    if d.empty: st.info('No scans yet.')
    else:
        selected=st.multiselect('Filter class',list(colors),default=list(colors)); d=d[d['class'].isin(selected)]; st.dataframe(d,use_container_width=True); st.download_button('Export CSV',d.to_csv(index=False),'scan_history.csv','text/csv')
        if st.button('Clear session history'): st.session_state.history=[]; st.session_state.pop('latest',None); st.rerun()
else:
    hero('About CyberShield AI','Independent educational prototype · Arya Mishra')
    st.write('SMS → TF-IDF → Logistic Regression → classification + separate warning rules. Designed as a cybercrime screening demonstration, not an official MARVEL product.')
    st.markdown('**Sources:** [SMS Phishing Dataset](https://doi.org/10.17632/f45bkkt8pr.1) (CC BY 4.0); [UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) (supplementary overlap check).')
    st.write('Limitations: English-focused, uncalibrated scores, 11 of 79 phishing messages missed on test data, near-duplicates not audited. No full complaint classification.')
