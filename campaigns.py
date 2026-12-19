"""Within-batch grouping of repeated templates. No persistent text index."""
import re
from itertools import combinations
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import AgglomerativeClustering

SAMPLE = [
    'Your bank account is suspended. Update KYC now at https://bank.example',
    'Your bank account is suspended. Update KYC now at https://secure.example',
    'Your bank account is blocked. Update KYC now at https://help.example',
    'Your Mumbai parcel is on hold. Pay Rs 25 delivery fee at https://delivery.example',
    'Your Mumbai parcel is on hold. Pay Rs 80 delivery fee at https://ship.example',
    'Your Delhi parcel is on hold. Pay Rs 50 delivery fee at https://post.example',
    'Meet me at the library on Friday after class.',
    'I left the keys on the table.',
]

def normalize(text):
    text=re.sub(r'(?:https?://|www\.)\S+', ' ', text.casefold())
    return ' '.join(re.findall(r'[^\W\d_]+',text))

def group_templates(messages, threshold):
    if not 0 < threshold < 1 or len(messages)>100:
        raise ValueError('Use up to 100 messages and a similarity between zero and one.')
    clean=[normalize(t) for t in messages]
    valid=[i for i,t in enumerate(clean) if len(t)>=15 and len(t.split())>=3]
    if len(valid)<2:
        return [],None
    matrix=TfidfVectorizer(analyzer='char_wb',ngram_range=(3,5),sublinear_tf=True).fit_transform([clean[i] for i in valid])
    sim=np.clip((matrix@matrix.T).toarray(),0,1)
    np.fill_diagonal(sim,1)
    labels=AgglomerativeClustering(metric='precomputed',linkage='complete',
        n_clusters=None,distance_threshold=1-threshold+1e-10).fit_predict(1-sim)
    groups={}
    for idx,label in enumerate(labels):
        groups.setdefault(label,[]).append(valid[idx])
    full=np.zeros((len(messages),len(messages)))
    full[np.ix_(valid,valid)]=sim
    return sorted((v for v in groups.values() if len(v)>1),key=lambda v:(-len(v),v[0])),full

def explorer(hero,tiles,classify,names,demo,go,chart):
    import streamlit as st
    import pandas as pd
    import plotly.express as px
    ss=st.session_state
    hero('Campaign explorer','Find repeated wording, compare variants and inspect individual messages.')
    st.caption('Similar wording is a lead for human review. It cannot establish a shared sender or prove fraud.')
    batch=ss.get('batch')
    options=['Review queue','Fictional example'] if batch else ['Fictional example']
    source=st.radio('Message source',options,horizontal=True)
    texts=batch['texts'] if source=='Review queue' else SAMPLE
    st.button('Open review queue to load CSV',on_click=go,args=('Review queue',))
    cutoff=st.slider('Minimum pair similarity (%)',40,95,65,5)
    groups,sim=group_templates(texts,cutoff/100)
    matched=sum(map(len,groups))
    tiles([('Messages',len(texts)),('Groups',len(groups)),('Grouped',matched),('Ungrouped',len(texts)-matched)])
    with st.expander('How matching works'):
        st.write('We remove links starting with http, https or www, digits and punctuation. Messages with fewer than 15 remaining characters or three words are excluded. Character TF-IDF compares fragments of 3–5 characters using cosine similarity. Complete-linkage clustering requires every pair in a group to meet the threshold.')
        st.caption('Scores depend on the current batch. A 100% match can include different amounts or URLs. Generic notices can also match. The default threshold is exploratory.')
    if not groups:
        st.info('No repeated templates at this threshold. Try a lower setting or a different batch.')
        return
    def ref(i):
        return ('SMS' if source=='Review queue' else 'DEMO')+f'-{i+1:03}'
    records=[]
    for n,g in enumerate(groups,1):
        floor=min(sim[i,j] for i,j in combinations(g,2))
        for i in g:
            records.append({'Group':f'G{n:02}','ID':ref(i),'Group size':len(g),
                            'Minimum similarity':f'{floor:.1%}','Model':names.get(classify(texts[i])['label'],'Unclassified')})
    data=pd.DataFrame(records)
    st.download_button('Export grouped IDs · CSV',data.to_csv(index=False),'template_groups.csv','text/csv')
    st.caption('Export contains group numbers, record IDs, sizes, similarity and predictions. IDs refer to this batch only.')
    pick=st.selectbox('Inspect group',range(len(groups)),format_func=lambda n:f'G{n+1:02}  ·  {len(groups[n])} messages')
    ids=groups[pick]
    sub=data[data.Group==f'G{pick+1:02}']
    st.dataframe(sub,hide_index=True,use_container_width=True)
    if len(ids)<=20:
        labels=[ref(i) for i in ids]
        fig=px.imshow(sim[np.ix_(ids,ids)]*100,x=labels,y=labels,zmin=0,zmax=100,
                      text_auto='.0f' if len(ids)<9 else False,aspect='auto',
                      labels={'color':'Match %'},color_continuous_scale=['#17203b','#5152a7','#61eed0'])
        fig.update_traces(hovertemplate='%{x} / %{y} · %{z:.1f}%<extra></extra>')
        chart(fig.update_layout(height=max(260,32*len(ids)),title='Pair similarity (%)'))
    a=st.selectbox('First message',ids,format_func=ref)
    b=st.selectbox('Compare with',[i for i in ids if i!=a],format_func=ref)
    st.subheader(f'{ref(a)} and {ref(b)}  ·  {sim[a,b]:.1%} similar')
    def inspect(i):
        demo(texts[i])
        go('Message scanner')
    for col,i in zip(st.columns(2),(a,b)):
        with col,st.container(border=True):
            st.text(texts[i])
            st.button('Scan '+ref(i),on_click=inspect,args=(i,))
