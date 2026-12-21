import streamlit as st
import pandas as pd
import plotly.express as px
import json
from datetime import datetime, timezone
from engine import ROOT, load_model, scan
st.set_page_config(page_title='CyberShield AI',page_icon='🛡️',layout='wide')
from html import escape
from earth_view import globe, country_points
st.markdown('<style>'+(ROOT/'theme.css').read_text()+'</style>',unsafe_allow_html=True)
ss=st.session_state
ss.setdefault('history',[])
ss.setdefault('page','Overview')
page=ss.page

def go(name):
    ss.page=name

def hero(title,subtitle):
    points=[]
    if page in ('Overview','Message scanner','Threat analysis',*investigation):
        current=page not in investigation or ss.get('geo_input',ss.get('source'))==ss.get('source')
        if current:
            points=[(city,lat,lon) for city,_,lat,lon in (ss.get('latest',{}).get('places') or []) if lat is not None]
    with st.container(key='earth_header'):
        left,right=st.columns([1.1,1],gap='small')
        with left:
            st.markdown(f'<div class="hero"><small>CYBERSHIELD &nbsp; 11.1 &nbsp; / &nbsp; {escape(page.upper())}</small><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',unsafe_allow_html=True)
        with right:
            globe(points,compact=True)

def tiles(items):
    body=''.join(f'<div><span>{i:02}</span><small>{escape(k)}</small><b>{escape(str(v))}</b></div>' for i,(k,v) in enumerate(items,1))
    st.markdown(f'<div class="tiles">{body}</div>',unsafe_allow_html=True)

def choose(label,values,key):
    return st.segmented_control(label,values,default=values[0],key=key) or values[0]
@st.cache_resource
def model(): return load_model()
@st.cache_data
def metadata(): return json.loads((ROOT/'metrics_v6.json').read_text()),json.loads((ROOT/'report.json').read_text())
m,r=metadata(); t=m['test_report']; colors={'ham':'#34d399','spam':'#fbbf24','smishing':'#fb7185'}
def chart(fig):
    fig.update_layout(template='plotly_dark',paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)',margin=dict(l=10,r=10,t=35,b=10),font=dict(color='#cbd5e1')); st.plotly_chart(fig,use_container_width=True)
examples = {
    'College plans': 'Can we meet at college tomorrow at 10?',
    'Prize offer': 'Free entry to win a prize! Text WIN to 80000 now',
    'Bank alert': 'Your bank account will be blocked. Verify your OTP immediately.',
}
ss = st.session_state
names = {'ham':'Legitimate', 'spam':'Spam', 'smishing':'SMS phishing'}
from india_model import enrich,EXAMPLES
from investigator import review_panel,report_pdf
names.update(scam='Possible scam',other='Lower signal')
colors.update(scam='#fb7185',other='#8bd5eb')
def model_name(out):
    return 'India binary classifier' if out.get('india') else m['winner']

def classify(message,force=False):
    out = scan(model(),message)
    if not out['known_terms']:
        out.update(label='unclassified', probabilities={}, features=[])
    return enrich(message,out,force)

def sender_field(key):
    st.text_input('Displayed sender · optional', key=key, max_chars=31,
                  placeholder='Country code e.g. +91 or fictional international number',
                  help='Processed on this server. Use only a calling code for privacy. A number inside the SMS is never treated as its sender.')

def location_panel(out):
    plan, area = out.get('plan', ('Unknown','Unavailable'))
    places = out.get('places')
    with st.container(border=True):
        st.subheader('Sender & location clues', icon=':material/travel_explore:')
        tiles([('Physical location','Unknown'),('Numbering country',plan),
               ('Fixed-line area',area),('Indian place matches',len(places) if places is not None else 'Unavailable')])
        st.caption('A displayed number can be spoofed or used abroad. SMS text cannot locate a sending device. These clues do not affect the fraud score.')
        if places is None:
            st.warning('India lookup unavailable. Check IN.zip.')
        elif places:
            st.markdown('**Possible places mentioned in the SMS**')
            st.write('  •  '.join(f'{place}, {state}' for place,state,_,_ in places))
            rows=[p for p in places if p[2] is not None]
            if rows:
                if st.toggle('Show large Earth view',key='large_'+page):
                    globe([(city,lat,lon) for city,_,lat,lon in rows])
            st.caption('Up to 12 matches from selected towns and cities. Ambiguous names have no pin. Data © [GeoNames](https://www.geonames.org/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)')
        else:
            st.caption('No supported Indian place name found in this message.')


def record(sender_key='sender_input'):
    ss.pop('report_info',None)
    ss.pop('latest',None)
    ss.pop('source',None)
    ss.pop('issue',None)
    if not ss.message.strip():
        ss.issue='Enter a message or try an example.'
        return
    from location_clues import number_plan, mentions
    out=classify(ss.message,sender_key=='sender_input' and ss.get('force_india',False))
    out['plan']=number_plan(ss.get(sender_key,'') if sender_key else '')
    if sender_key: ss[sender_key]=''
    out['places']=mentions(ss.message)
    ss.geo_input=ss.message
    from triage import assess
    topic,level,why=assess(ss.message,out)
    out['review']=(topic,level,why)
    row={'source':'Text','language':out['language'],'model':model_name(out),'topic':topic,'priority':level,'reason':why,'time_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
         'sender_location':'Unknown','numbering_country':out['plan'][0],
         'class':out['label'],'score':max(out['probabilities'].values(),default=None),
         'indicators':'; '.join(out['warnings'])}
    ss.latest=out
    ss.source=ss.message
    ss.history.append(row)
    ss.history=ss.history[-100:]

def demo(value):
    ss.force_india=False
    ss.message=value
    ss.sender_input=ss.geo_sender=""
    record(None)

def load_geo_example():
    from clues import SAMPLE
    ss.geo_input=SAMPLE
    demo(SAMPLE)

def run_geo():
    ss.message=ss.geo_input
    record("geo_sender")

def clear():
    if 'lab_store' in ss:ss.lab_store.close()
    if 'lab_example' in ss:ss.lab_example.close()
    ss.lab_rev=ss.get('lab_rev',0)+1
    for key in list(ss):
        if key.startswith('lab_') and key!='lab_rev':ss.pop(key,None)
    ss.pop('batch',None)
    ss.upload_id=ss.get('upload_id',0)+1
    for k in ('mail_rows','mail_mode','mail_text','mail_source','mail_rev','voice_token','voice_origin','voice_words','media_token','ocr_edit','media_result','report_info','force_india','sender_input','geo_sender','geo_input','source','message','latest','issue','comparison','left_sms','right_sms'):
        ss.pop(k,None)
    ss.history=[]
    ss.pop("filter",None)

def scores(out):
    label=out['label']
    if label=='unclassified':
        st.warning('No vocabulary matched. The model cannot classify this message.')
        return
    if out.get('india'):
        st.caption(out['language']+' · Experimental India model · Review manually')
    score=out['probabilities'][label]
    st.markdown(f"""<div class="verdict" style="--tone:{colors[label]}"><small>MODEL PREDICTION</small>
    <div>{names[label]} <b>{score:.1%}</b></div></div>""",unsafe_allow_html=True)
    for k in out['probabilities']:
        v=out['probabilities'][k]
        st.markdown(f'<div class="track">{names[k]}<strong>{v:.1%}</strong><div><div style="width:{100*v}%;background:{colors[k]}"></div></div></div>',unsafe_allow_html=True)
    st.caption('These scores compare classes. They do not measure the chance of fraud.')
    if out.get('india'):
        st.warning('High false-alarm rate on external tests. A lower signal cannot establish safety.')
        return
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
        st.caption('Positive word contributions only. The model also uses character fragments, which are omitted here.')
        chart(px.bar(pd.DataFrame(out['features'][::-1],columns=['Term','Contribution']),x='Contribution',y='Term',orientation='h',color_discrete_sequence=['#45dacd']).update_layout(height=295))
    if ss.history:
        info={**ss.history[-1],'class_scores':out['probabilities'],'model':model_name(out),'note':'Experimental SMS classifier. Scores are uncalibrated.'}
        st.download_button('Download scan report',json.dumps(info,indent=2),'CyberShield-scan.json','application/json')
        st.caption('The report excludes message text and extracted words.')

investigation=['Geographic intelligence','URL & phone intelligence','Investigation reports']
with st.sidebar:
    st.markdown('<div class="brand"><span class="shield-mark" aria-hidden="true">◈</span><div>CyberShield <em>AI</em></div><small>v11.1</small></div>',unsafe_allow_html=True)
    for group,links in [('Workspace',[('Overview','space_dashboard'),('Connected accounts','mail'),('Message scanner','document_scanner'),('Voice screening','graphic_eq'),('Screenshot & QR','qr_code_scanner'),('Review queue','assignment'),('Campaign explorer','hub'),('Compare messages','compare_arrows'),('Threat analysis','policy')]),('Investigate',[('Investigation Lab','science'),('Advanced Intelligence','psychology')]+list(zip(investigation,['public','contact_phone','description']))+[('Investigator access','lock')]),('Insights',[('Model analytics','monitoring'),('India validation','fact_check'),('Dataset insights','database'),('Scan history','history'),('About project','info')])]:
        st.markdown(f'<div class="kicker">{group}</div>',unsafe_allow_html=True)
        for name,icon in links:
            st.button(name,icon=f':material/{icon}:',key='nav_'+icon,type='primary' if page==name else 'secondary',on_click=go,args=(name,),use_container_width=True)
    st.divider()
    st.markdown(f'<div class="side-meta"><span>Arya Mishra</span><span>Recent scans · {len(ss.history)}</span></div>',unsafe_allow_html=True)
    st.button('Clear session data',icon=':material/delete_sweep:',on_click=clear,use_container_width=True)

if page=='Investigation Lab':
    from lab_ui import page_ui
    page_ui(hero,tiles,classify,model)
elif page=='Advanced Intelligence':
    from advanced import page as advanced_page
    advanced_page(hero,go,model)
elif page=='Connected accounts':
    from email_review import mail_page
    mail_page(hero,tiles,classify,names,clear)
elif page=='Voice screening':
    from voice import voice_page
    voice_page(hero,go,demo)
elif page=='Screenshot & QR':
    from media_scan import page_ui
    page_ui(hero,demo,go)
elif page=='Investigator access':
    review_panel(hero,go,clear)
elif page=='India validation':
    from external_ui import external_page
    external_page(hero,ROOT)
elif page=='Campaign explorer':
    from campaigns import explorer
    explorer(hero,tiles,classify,names,demo,go,chart)
elif page=='Review queue':
    from queue_ui import queue_page
    queue_page(hero,tiles,classify,names,demo,go)
elif page in ['Overview','Message scanner']:
    if page=='Overview':
        hero('Fraud screening','Review messages, emails, calls and payment links. Start with a fictional example or a redacted message.')
    else:
        hero(page,'Scan English, Hindi, Marathi or Hinglish messages. Review the evidence behind each alert.')
    if page=='Overview':
        with st.container(key='entry6'):
            for col,(label,dest,icon) in zip(st.columns(4),[('Check email','Connected accounts','mail'),('Screen a voice note','Voice screening','graphic_eq'),('Screenshot or QR','Screenshot & QR','qr_code_scanner'),('Review a batch','Review queue','assignment')]):
                col.button(label,icon=f':material/{icon}:',on_click=go,args=(dest,),use_container_width=True)
        st.markdown(f'''<div class="bench6"><span>ENGLISH SMS TEST</span><b>{t['accuracy']:.2%} accuracy</b><b>{t['smishing']['recall']:.2%} phishing recall</b><span>870 messages</span></div>''',unsafe_allow_html=True)
    if 'message' not in ss and 'latest' in ss: ss.message=ss.source
    left,right=st.columns([1.12,1])
    with left, st.container(key='compose'):
        st.subheader('Scan a message')
        st.caption('Try a fictional example or paste a redacted SMS.')
        for col,(key,value) in zip(st.columns(3),examples.items()):
            col.button(key,on_click=demo,args=(value,),use_container_width=True)
        with st.expander('Hindi · Marathi · Hinglish examples'):
            for col,(lang,value) in zip(st.columns(3),EXAMPLES.items()):
                col.button(lang,on_click=demo,args=(value,),use_container_width=True)
        st.text_area('Message to analyse',key='message',height=135,max_chars=10000,label_visibility='collapsed',placeholder='Enter a redacted SMS…',on_change=lambda: ss.pop('latest',None))
        st.checkbox('Force India model',key='force_india',help='Overrides automatic script and keyword routing for missed Hinglish or mixed text.',on_change=lambda:ss.pop('latest',None))
        sender_field('sender_input')
        st.button('Analyse message',icon=':material/radar:',type='primary',on_click=record,use_container_width=True)
        st.caption('Server-side scan. Remove real OTPs, numbers and personal details.')
        if ss.get('issue'): st.warning(ss.issue)
    with right, st.container(key='output'):
        st.subheader('Scan result')
        if 'latest' in ss:
            if 'voice_cues' in ss.latest:
                st.caption('Reviewed voice transcript · SMS model scores are experimental for calls.')
                st.write('Call indicators · '+(' / '.join(ss.latest['voice_cues']) or 'None'))
            scores(ss.latest)
            if 'review' in ss.latest:
                topic,level,why=ss.latest['review']
                st.markdown(f'<div class="route"><small>RULE-BASED REVIEW</small><br><b>{level} · {topic}</b><br>{why}</div>',unsafe_allow_html=True)
        else:
            st.markdown('<div class="standby"><div class="radar"></div><b>Ready to scan</b>Choose Bank alert to see a phishing example.</div>',unsafe_allow_html=True)
    if 'latest' in ss:
        st.button('Open investigation report & PDF',on_click=go,args=('Investigation reports',))
        location_panel(ss.latest)
        st.button('Explore geographic clues',icon=':material/public:',on_click=go,args=(investigation[0],))
        with st.expander('Why this result?  ·  Warning indicators and report',expanded=True):
            evidence(ss.latest)
    elif page=='Overview':
        st.button('Review multiple messages  ·  CSV or 8 examples',icon=':material/assignment:',on_click=go,args=('Review queue',),use_container_width=True)
        st.button('Find repeated messages  ·  Campaign explorer',icon=':material/hub:',on_click=go,args=('Campaign explorer',),use_container_width=True)
        st.subheader('Explore the model')
        for c,(label,dest) in zip(st.columns(3),[('Compare two messages','Compare messages'),('Explore prediction errors','Model analytics'),('Inspect training data','Dataset insights')]):
            c.button(label+'  ↗',use_container_width=True,on_click=go,args=(dest,))
elif page=='Compare messages':
    hero(page,'Compare messages. Language hints select the model for each text.')
    st.caption('Use fictional or redacted messages. Comparisons stay out of scan history.')
    with st.container(key='play'):
        a,b=st.columns(2)
        first=a.text_area('Message A',examples['College plans'],key='left_sms',on_change=lambda:ss.pop('comparison',None),max_chars=10000)
        second=b.text_area('Message B',examples['Bank alert'],key='right_sms',on_change=lambda:ss.pop('comparison',None),max_chars=10000)
        if st.button('Compare scores',type='primary',key='compare_now'):
            ss.pop('comparison',None)
            if first.strip() and second.strip(): ss.comparison=[classify(first),classify(second)]
            else: st.warning('Fill in both messages.')
    if 'comparison' in ss:
        x,y=ss.comparison
        if 'smishing' in x['probabilities'] and 'smishing' in y['probabilities']:
            delta=100*(y['probabilities']['smishing']-x['probabilities']['smishing'])
            st.info(f'Change in phishing score from A to B   {delta:+.1f} percentage points')
        for i,(col,out) in enumerate(zip(st.columns(2),ss.comparison)):
            with col:
                st.subheader('Message '+('A','B')[i])
                scores(out)
                st.write('Rule matches')
                st.caption(' · '.join(out['warnings']) or 'None')
elif page=='Threat analysis':
    hero('What changed the prediction?','Remove one influential term from a copy of the last scan and run the model again.')
    if 'latest' not in ss:
        st.info('Scan a message first, or load a fictional example here.')
        st.button('Analyse bank example',on_click=demo,args=(examples['Bank alert'],),type='primary')
    else:
        out=ss.latest
        if out['features']:
            term=st.selectbox('Term to remove',[k for k,v in out['features']])
            import re
            pattern=r'(?u)\b'+r'\W+'.join(map(re.escape,term.split()))+r'\b'
            edited=re.sub(pattern,' ',ss.source,flags=re.I).strip()
            st.caption('This removes all matching occurrences. It can also change neighbouring word pairs and TF-IDF weights.')
            if edited and edited!=ss.source:
                revised=classify(edited)
                a,b=st.columns(2)
                with a:
                    st.subheader('Original')
                    scores(out)
                with b:
                    st.subheader('Without selected term')
                    scores(revised)
                if out['label'] in revised['probabilities']:
                    key=out['label']
                    change=100*(revised['probabilities'][key]-out['probabilities'][key])
                    st.info(f'{names[key]} score change  {change:+.1f} percentage points')
            else:
                st.info('Choose another term. A comparison needs some remaining text.')
        else: scores(out)
        evidence(out)

elif page in investigation:
    from clues import analyse, summary
    import plotly.graph_objects as graph
    hero(page, 'Explore clues in the latest SMS. The sender’s physical location is unknown.')
    with st.container(key='play'):
        st.caption('Use fictional or redacted text. For phone analysis include an international prefix. This public app processes the text on its server.')
        st.button('Try Nagpur delivery example',icon=':material/science:',on_click=load_geo_example)
        if 'geo_input' not in ss: ss.geo_input=ss.get('source','') if 'latest' in ss else ''
        typed=st.text_area('Message for investigation',key='geo_input',max_chars=10000,height=98)
        sender_field('geo_sender')
        st.button('Investigate message',type='primary',icon=':material/manage_search:',on_click=run_geo)
    if 'latest' not in ss:
        st.info('Start with the fictional example or enter a redacted message.')
        st.stop()
    if typed!=ss.source:
        st.info('Select Investigate message to update the results for this edit.')
        st.stop()
    domains,phones,points=analyse(ss.source)
    regions=summary(points)
    tiles([('Place names',sum(p['Source']=='Text' for p in points)),('Phone numbers',len(phones)),('Hosts',len(domains)),('Regions',len(regions))])
    if len(regions)>1:
        st.warning('Multiple regions appear in the clues. Check each source separately. International services and domain choices can explain a mismatch.')
    if page=='Geographic intelligence':
        location_panel(ss.latest)
        st.subheader('Geographic clues')
        st.caption('Counts show geographic clues by country. Globe markers use a capital or major city for orientation. They do not locate senders.')
        if points:
            choice=choose('Filter by source',['All','Text','Phone','Domain'],'geo_filter')
            shown=[p for p in points if choice=='All' or p['Source']==choice]
            if shown:
                d=pd.DataFrame(summary(shown))
                view=choose('Map view',['3D Earth','Flat map'],'map_view')
                markers=country_points(summary(shown))
                if view=='3D Earth' and markers:
                    globe(markers,countries=True)
                    if len(markers)<len(d):
                        st.caption('Some regions have no available marker. See the full table below.')
                else:
                    fig=graph.Figure(graph.Choropleth(locations=d.ISO.tolist(),z=d.Clues.tolist(),text=d.Country.tolist(),
                        colorscale=[[0,'#30335c'],[.45,'#7972e2'],[1,'#63efd1']],zmin=0,zmax=max(int(d.Clues.max()),2),
                        marker_line_color='#a7c2e0',colorbar=dict(title='Clues',dtick=1,len=.6),
                        hovertemplate='%{text} · %{z} clues<extra></extra>'))
                    fig.update_geos(showframe=False,showcoastlines=False,showcountries=True,countrycolor='#39425b',
                        showland=True,landcolor='#232d45',bgcolor='#101523',projection_type='natural earth')
                    chart(fig.update_layout(height=410))
                st.dataframe(pd.DataFrame(shown).drop(columns='ISO'),hide_index=True,use_container_width=True)
            else: st.info('No geographic clues from this source.')
        else: st.info('No supported place names, international numbers or country suffixes were found. No location inferred.')
        st.caption('Names use a local GeoNames dictionary of countries and selected cities. Common words and places with the same name can lead to false matches.')
    elif page=='URL & phone intelligence':
        st.subheader('Domain inspection')
        st.caption('Links are displayed with [.] and never opened. A suffix can suggest a registry region. Hosting country and destination behind shortened links are unknown.')
        if domains: st.dataframe(pd.DataFrame(domains).drop(columns='cc'),hide_index=True,use_container_width=True)
        else: st.info('No supported web addresses detected.')
        st.subheader('Phone numbering clues')
        st.caption('Only recognised international numbers beginning with + are considered. Area hints reflect numbering metadata and can be outdated. No calls or lookups to outside services.')
        if phones: st.dataframe(pd.DataFrame(phones).drop(columns='cc'),hide_index=True,use_container_width=True)
        else: st.info('No recognised international phone numbers.')
        st.caption('Structural flags do not establish fraud. Absence of flags cannot establish safety.')
    else:
        st.subheader('Investigation report')
        out=ss.latest
        info={'source':ss.history[-1].get('source','Text'),'language':out.get('language','Unknown'),'scan_utc':ss.history[-1]['time_utc'],'prediction':names.get(out['label'],'Unclassified'),
              'model':model_name(out),'scores':out['probabilities'],'warning_rules':out['warnings']+out.get('voice_cues',[]),
              'region_clues':regions,'evidence_sources':sorted(set(p['Source'] for p in points)),
              'domain_flags':sorted(set(d['Observations'] for d in domains)),
              'review':{k:ss.history[-1].get(k) for k in ('topic','priority','reason')},
              'numbering_country':ss.history[-1].get('numbering_country','Unknown'),
              'phone_count':len(phones),'host_count':len(domains),'sender_location':'Unknown',
              'limitations':'Clues can be ambiguous. Class scores are uncalibrated. Verify independently.'}
        st.caption('Exports include country names and counts. They omit message text, full numbers, hostnames, URLs and city names.')
        lines=['CyberShield AI | '+info['source']+' investigation report',info['scan_utc'],'','Prediction  '+info['prediction'],'Model  '+model_name(out)]
        lines.append('Rule-based review  '+ ' · '.join(str(v) for v in info['review'].values()))
        lines.extend(f'{names[k]}  {v:.1%}' for k,v in out['probabilities'].items())
        lines.extend(['','Rule matches  '+(', '.join(info['warning_rules']) or 'None'),f'Phones  {len(phones)}   /   Hosts  {len(domains)}','Domain checks  '+(', '.join(info['domain_flags']) or 'None'),'Sources  '+(', '.join(info['evidence_sources']) or 'None')])
        lines.extend(f"{row['Country']}  ·  {row['Clues']} clues" for row in regions)
        lines.extend(['','Numbering country  '+info['numbering_country'],'Sender location unknown',info['limitations']])
        report='\n'.join(lines)
        ss.report_info=info
        st.download_button('Download demo PDF',report_pdf(info),'CyberShield-summary.pdf','application/pdf',type='primary')
        st.caption('Public summary only. Verified investigator review requires sign-in.')
        st.text(report)
        a,b=st.columns(2)
        a.download_button('Download text report',report,'CyberShield-report.txt','text/plain',use_container_width=True)
        b.download_button('Download JSON',json.dumps(info,indent=2),'CyberShield-report.json','application/json',use_container_width=True)
    for col,dest in zip(st.columns(2),[x for x in investigation if x!=page]):
        col.button(dest+'  ↗',on_click=go,args=(dest,),use_container_width=True)
    st.caption('Geographic data © GeoNames (CC BY 4.0) · Phone metadata via libphonenumber')

elif page=='Model analytics':
    hero('Model analytics','Compare validation results or inspect the 23 errors from the English SMS test set.')
    st.caption('English SMS only · v5.1 scored 845/870 and v6.0 scored 847/870 on the same test split. Both detected 68/79 phishing messages. No independent call benchmark.')
    view=choose('Explore',['Test errors','Compare models','Class performance'],'analysis_view')
    if view=='Test errors':
        focus=st.selectbox('Actual message type',['smishing','spam','ham'],format_func=names.get)
        i=m['labels'].index(focus)
        row=m['confusion_matrix'][i]
        tiles([('Actual messages',sum(row)),('Correct',row[i]),('Missed',sum(row)-row[i]),('Recall',f'{row[i]/sum(row):.1%}')])
        st.write('**Predictions for this class**')
        chart(px.bar(x=[names[k] for k in m['labels']],y=row,text=row,labels={'x':'Predicted class','y':'Messages'},color_discrete_sequence=['#78e8d3']).update_layout(height=280))
        with st.expander('Full confusion matrix'):
            chart(px.imshow(m['confusion_matrix'],x=m['labels'],y=m['labels'],text_auto=True,labels={'x':'Predicted','y':'Actual'},color_continuous_scale='Blues'))
    elif view=='Compare models':
        options={'Macro F1':'macro_f1','Accuracy':'accuracy','Phishing recall':'smishing_recall'}
        metric=choose('Validation metric',list(options),'validation_metric')
        d=pd.DataFrame(m['validation_best']).sort_values(options[metric])
        d[metric]=100*d[options[metric]]
        chart(px.bar(d,x=metric,y='model',orientation='h',range_x=[0,105],text=d[metric].map('{:.2f}%'.format),color_discrete_sequence=['#aca1ff']).update_layout(height=315))
        st.caption('Selected by validation macro F1. The v6.0 model adds hashed character fragments to the original words and word pairs.')
    else:
        d=pd.DataFrame({names[k]:t[k] for k in m["labels"]}).T
        st.dataframe(d.style.format({'precision':'{:.2%}','recall':'{:.2%}','f1-score':'{:.2%}','support':'{:.0f}'}),use_container_width=True)
        st.download_button('Export class metrics',d.to_csv(),'class-metrics.csv','text/csv')
    st.caption('Historical English SMS data. Similar messages across splits may inflate results.')

elif page=='Dataset insights':
    hero('Dataset insights','Explore how cleaning and splitting changed the balance of message types.')
    sets={'Raw':r['raw_counts'],'Cleaned':r['cleaned_counts'],**{k.title():v['classes'] for k,v in r['splits'].items()}}
    key=choose('Dataset',list(sets),'subset')
    d=sets[key]
    tiles([('Total',f'{sum(d.values()):,}')]+[(names[k],f'{d[k]:,}') for k in m["labels"]])
    mode=choose('Chart',['Share','Count'],'chart_type')
    df=pd.DataFrame([(names[k],d[k]) for k in m["labels"]],columns=['Class','Messages'])
    palette={names[k]:v for k,v in colors.items()}
    fig=px.pie(df,names='Class',values='Messages',hole=.6,color='Class',color_discrete_map=palette) if mode=='Share' else px.bar(df,x='Class',y='Messages',text='Messages',color='Class',color_discrete_map=palette)
    chart(fig.update_layout(height=315))
    with st.expander('Cleaning and feature extraction'):
        st.write('Cleaning removed 174 rows, including 68 rows with conflicting labels. The second dataset shared 4,886 messages with the first, so it was excluded from training.')
        st.write('The vectorizer learned 10,636 word and word-pair features from the training split alone. The English model also uses 32,768 hashed character features.')
        st.dataframe(pd.Series(r['mean_words'],name='Mean words per cleaned SMS'))

elif page=='Scan history':
    hero('Scan history','The last 100 scans in this session. History and exports exclude message text.')
    d=pd.DataFrame(ss.history)
    if d.empty:
        st.info('No recent scans. Try a fictional example to create your first record.')
        st.button('Open scanner',on_click=go,args=('Message scanner',),type='primary')
    else:
        options={**names,'unclassified':'Unclassified'}
        selected=st.multiselect('Prediction',list(options),default=list(options),format_func=options.get)
        d=d[d['class'].isin(selected)]
        view=choose('Show',['All scans','Rule matches','Below 60%','No score'],'filter')
        if view=='Rule matches': d=d[d.indicators!='']
        if view=='Below 60%': d=d[pd.to_numeric(d.score,errors='coerce')<.6]
        if view=='No score': d=d[d.score.isna()]
        st.caption(f'Matching records · {len(d)}')
        st.dataframe(d.iloc[::-1],use_container_width=True,hide_index=True)
        st.download_button('Export filtered CSV',d.to_csv(index=False),'scan_history.csv','text/csv',disabled=d.empty)
        st.button('Clear session history',on_click=clear)

else:
    hero('Inside CyberShield AI','Arya Mishra  ·  Independent SMS screening prototype.')
    topic=choose('Explore',['How it works','Limits','Data sources'],'learn')
    if topic=='How it works':
        with st.expander('01   How does a message become a prediction?',expanded=True):
            st.write('TF-IDF weights familiar words and word pairs. Character fragments add spelling context. A logistic regression model with balanced class weights compares three classes. Separate rules flag wording about passwords, urgency and payments.')
        with st.expander('02   What does the score mean?'):
            st.write('Scores describe how the model ranks the classes. They are uncalibrated. The 60% review prompt is a demonstration setting.')
        st.button('Try a comparison',on_click=go,args=('Compare messages',),type='primary')
    elif topic=='Limits':
        st.write('The classifier missed 11 of 79 phishing messages in testing. The experimental India model has separate external tests. Neither model can confirm sender identity. This independent project is unaffiliated with MARVEL.')
        st.write('The app processes inputs on the server. Use fictional messages. Clear session data removes the current app session’s scan results and comparison inputs.')
    else:
        st.markdown('[Mishra & Soni, SMS Phishing Dataset](https://doi.org/10.17632/f45bkkt8pr.1) · CC BY 4.0 · cleaned and split for this prototype.')
        st.markdown('[UCI SMS Spam Collection](https://archive.ics.uci.edu/dataset/228/sms+spam+collection) · overlap check only.')
