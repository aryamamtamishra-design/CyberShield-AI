import streamlit as st
import pandas as pd
from triage import DEMO, LEVELS, assess, parse_batch

def queue_page(hero,tiles,classify,names,demo,go):
    ss=st.session_state
    hero('Review queue','Screen SMS together, check the evidence and record your decisions.')
    st.caption('Only use fictional or redacted messages. This server processes the file. The current batch stays in this session until replaced or cleared.')
    def start(texts,source):
        rows=[]
        for n,text in enumerate(texts,1):
            out=classify(text)
            topic,level,reason=assess(text,out)
            score=max(out['probabilities'].values(),default=None)
            rows.append({'ID':f'SMS-{n:03}','Priority':level,'Suggested topic':topic,
                         'Model':names.get(out['label'],'Unclassified'),
                         'Top score':f'{score:.1%}' if score is not None else '—',
                         'Status':'Open','Reason':reason,'Signals':' · '.join(out['warnings']) or 'None'})
        ss.batch={'source':source,'texts':texts,'rows':sorted(rows,key=lambda r:LEVELS.index(r['Priority']))}
        for k in ('case_pick','q_level','q_status'):
            ss.pop(k,None)
    def erase():
        ss.pop('batch',None)
        ss.upload_id=ss.get('upload_id',0)+1
    a,b,c=st.columns(3)
    a.button('Run 8 demo messages',on_click=start,args=(DEMO,'Fictional demo'),type='primary',icon=':material/play_arrow:',use_container_width=True)
    b.download_button('Sample CSV',pd.DataFrame({'message':DEMO}).to_csv(index=False),'sample_sms.csv','text/csv',use_container_width=True)
    c.button('Clear batch',on_click=erase,disabled='batch' not in ss,use_container_width=True)
    with st.expander('Upload CSV · up to 100 messages'):
        f=st.file_uploader('One UTF-8 column named message · 500 KB maximum',max_upload_size=1,type=['csv'],key='intake_'+str(ss.get('upload_id',0)))
        if f is not None:
            try:
                if f.size>512000: raise ValueError('File exceeds 500 KB.')
                data=parse_batch(f.getvalue())
                st.button(f'Scan {len(data)} uploaded messages',on_click=start,args=(data,'CSV upload'),type='primary')
            except ValueError as e: st.error(str(e))
        st.caption('Running another batch replaces the current decisions. Export before switching.')
    if 'batch' not in ss:
        st.info('Try the demo to compare phishing, promotions and routine messages. Each example runs through the trained classifier.')
        return
    batch=ss.batch
    rows=batch['rows']
    st.subheader(batch['source'])
    st.button('Group similar messages',icon=':material/hub:',on_click=go,args=('Campaign explorer',))
    done=sum(r['Status']!='Open' for r in rows)
    tiles([('Messages',len(rows)),('Review first',sum(r['Priority']==LEVELS[0] for r in rows)),
           ('Open',len(rows)-done),('Reviewed',done)])
    bars=[]
    labels=[]
    for label,tone in zip(LEVELS,('#ff889e','#f6c678','#68e4cd')):
        count=sum(item['Priority']==label for item in rows)
        if count: bars.append(f'<span style="flex:{count};background:{tone}"></span>')
        labels.append(f'<span style="color:{tone}">● &nbsp;{label} &nbsp;{count}</span>')
    st.markdown(f'<div class="priority"><div>{"".join(bars)}</div><aside>{"".join(labels)}</aside></div>',unsafe_allow_html=True)
    st.caption('The model predicts an SMS class. Keywords suggest topics. Rules set review order. Scores are uncalibrated and decisions do not retrain the model.')
    a,b=st.columns(2)
    level=a.selectbox('Priority',['All priorities',*LEVELS],key='q_level')
    status=b.selectbox('Review status',['All statuses','Open','Escalate','Dismiss'],key='q_status')
    visible=[r for r in rows if level in ('All priorities',r['Priority']) and status in ('All statuses',r['Status'])]
    st.caption(f'Showing {len(visible)} of {len(rows)} messages · {done} reviewed')
    if visible:
        st.dataframe(pd.DataFrame(visible).iloc[:,:6],hide_index=True,use_container_width=True)
        lookup={r['ID']:r for r in visible}
        case=st.selectbox('Inspect a message',list(lookup),key='case_pick')
        r=lookup[case]
        message=batch['texts'][int(case[4:])-1]
        def decide(value):
            r['Status']=value
        def inspect():
            demo(message)
            go('Message scanner')
        with st.container(border=True):
            st.subheader(case+'  ·  '+r['Suggested topic'])
            st.text(message)
            st.write('**'+r['Priority']+'**  ·  '+r['Reason'])
            st.caption('Signals  ·  '+r['Signals'])
            for col,value in zip(st.columns(3),('Escalate','Dismiss','Open')):
                col.button('Reopen' if value=='Open' else value,on_click=decide,args=(value,),disabled=value==r['Status'],use_container_width=True)
            st.button('Open full scan & map',on_click=inspect,icon=':material/travel_explore:')
            st.caption('Review decisions are session labels only. Opening a full scan adds its summary to scan history.')
    else:
        st.info('No messages match these filters.')
    st.download_button('Export all decisions · CSV',pd.DataFrame(rows).to_csv(index=False),'review_decisions.csv','text/csv')
    st.caption('Export includes record IDs and summaries. It omits SMS text, sender numbers and links.')
