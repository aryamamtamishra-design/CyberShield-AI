"""Batch-local similarity search, connected components and bounded question answering."""
import io
import re
from array import array
from hashlib import blake2b
import numpy as np
from scipy.sparse import csr_matrix
from lab import money, demo_csv

_WORDS=re.compile(r'[a-z]+|[\u0900-\u0963]+|[^\W\d_]+',re.I)
_CONTACT=re.compile(r'(?:https?://|www\.)\S+|\S+@\S+|\b[\w.-]+\.[a-z]{2,}\b',re.I)
_STOP=set('a an the to of for in i my your our you me at on we it is was and are has have been from by this that please'.split())
_ALIAS={'suspended':'blocked','frozen':'blocked','locked':'blocked','verify':'confirm','validate':'confirm',
        'immediately':'now','urgently':'now','abhi':'now','courier':'parcel','shipment':'parcel',
        'charges':'fee','fees':'fee','charge':'fee','prize':'reward','winnings':'reward','share':'send',
        'provide':'send','transfer':'pay','registration':'signup','employment':'job','banned':'blocked','asked':'requested','demanded':'requested'}

class WordIndex:
    """Binary bag of words. Per-import keyed hashes keep vocabulary out of state."""
    def __init__(self):
        self.cols=array('i')
        self.ptr=array('i',[0])
    def add(self,text,key):
        terms=set()
        for word in _WORDS.findall(_CONTACT.sub(' ',text.casefold())):
            if word in _STOP:continue
            terms.add(_ALIAS.get(word,word))
            if len(terms)==64:break
        if len(terms)>=3:
            self.cols.extend(sorted({int.from_bytes(blake2b(w.encode(),key=key,digest_size=4).digest(),'little')%1048576 for w in terms}))
        self.ptr.append(len(self.cols))
    def finish(self):
        ptr=np.frombuffer(self.ptr,dtype=np.int32)
        lengths=np.diff(ptr)
        vals=np.repeat(1/np.sqrt(np.maximum(1,lengths).astype('f')),lengths)
        self.matrix=csr_matrix((vals,np.frombuffer(self.cols,dtype=np.int32),ptr),shape=(len(lengths),1048576))
    def find(self,cid,minimum=.55):
        x=self.matrix
        if not 1<=cid<=x.shape[0]:raise ValueError('Choose an existing case number.')
        row=x.getrow(cid-1)
        if not row.nnz:return None
        scores=np.clip(x@row.toarray().ravel(),0,1)
        scores[cid-1]=-1
        ids=np.flatnonzero(scores>=minimum-1e-6)
        ids=ids[np.argsort(-scores[ids],kind='stable')]
        return ids+1,scores[ids]

def networks(batch):
    """Union cases sharing an indicator without enumerating every pair."""
    db=batch.db
    if getattr(batch,'grouped',False):return
    parents=list(range(batch.total+1))
    sizes=[1]*len(parents)
    def root(i):
        while parents[i]!=i:
            parents[i]=parents[parents[i]]
            i=parents[i]
        return i
    last=None
    for tag,i in db.execute('SELECT gid,id FROM edges ORDER BY gid,id'):
        if tag!=last:
            first=i
            last=tag
            continue
        a,b=root(first),root(i)
        if a==b:continue
        if sizes[a]<sizes[b]:a,b=b,a
        parents[b]=a
        sizes[a]+=sizes[b]
    with db:
        db.execute('CREATE TABLE IF NOT EXISTS clusters(id INTEGER PRIMARY KEY,network INTEGER)')
        db.execute('DELETE FROM clusters')
        db.executemany('INSERT INTO clusters VALUES(?,?)',((i,root(i)) for i in range(1,len(parents)) if sizes[root(i)]>1))
        db.execute('CREATE INDEX IF NOT EXISTS members ON clusters(network,id)')
    batch.grouped=True

def ranking(db):
    return db.execute("""SELECT network,count(*),count(distinct nullif(city,'Unmapped')),sum(loss)
        FROM clusters JOIN cases USING(id) GROUP BY network ORDER BY 2 DESC,1""").fetchall()

QUESTIONS=['Which city has the highest reported financial loss?',
           'Find UPI IDs connected to more than 50 complaints.',
           'What are the five most common fraud categories?',
           'Show possible campaigns of linked complaints.',
           'How many high priority cases are there?',
           'What is the total reported loss?']

def answer(batch,q):
    """Only whitelisted aggregate intents. No generated SQL or remote API."""
    db=batch.db
    q=' '.join(re.findall(r'[a-z0-9]+',q.lower().replace(',','')))
    unsupported=('I can answer the example questions below. Try one of them or change the identifier type and count.',[],[])
    patterns=[
        r'(?:which|what) cit(?:y|ies) (?:has|have|had|with) (?:the )?(?:highest|most|largest) (?:reported )?(?:financial )?(?:loss|losses|money lost)',
        r'(?:show |rank |top )?(?:cities|city) by (?:total |reported |financial )*(?:loss|losses)',
        r'(?:(?:show|find|list|count|how many) )?(?:shared )?(?:upi(?: ids?)?|phone(?: numbers?)?|phones|domains?|emails?)(?: (?:connected to|linked to|with|in|appearing in) (?:more than|over|above|at least) [0-9]{1,7} (?:complaints|cases|reports))?',
        r'(?:(?:what are|show|list|give me) )?(?:the )?(?:top )?(?:[1-9]|10|three|five|ten)? ?(?:most common |most frequent )?(?:fraud |scam |complaint )?(?:categories|topics|types)',
        r'(?:(?:show|list|find|how many) )?(?:possible |connected |linked |fraud )?(?:campaigns|groups|networks|clusters)(?: of linked complaints| are there)?',
        r'how many high priority (?:cases|complaints)(?: are there)?',
        r'(?:(?:what is|show|calculate) )?(?:the )?total (?:reported )?(?:financial )?(?:loss|losses|money lost)'
    ]
    if not any(re.fullmatch(p,q) for p in patterns):return unsupported
    if re.search(r'\b(city|cities)\b',q) and re.search(r'\b(loss|losses|lost|money)\b',q):
        rows=db.execute("""SELECT city,sum(loss),count(loss) FROM cases WHERE city!='Unmapped'
            AND loss IS NOT NULL GROUP BY city ORDER BY 2 DESC,1 LIMIT 10""").fetchall()
        if not rows:return 'No mapped cities have reported losses.',[],[]
        return f'{rows[0][0]} ranks first at {money(rows[0][1])}. Ties are sorted alphabetically.', ['City','Reported loss','Known amounts'],[(c,money(v),n) for c,v,n in rows]
    kind=re.search(r'\b(upi|phone|domain|email)s?\b',q)
    if kind:
        k={'upi':'UPI','phone':'Phone','email':'Email','domain':'Domain'}[kind[1]]
        part=re.search(r'\b(more than|over|above|at least) (\d{1,7})\b',q)
        if re.search(r'\d|less than|under|below|exactly',q) and not part:return unsupported
        minimum=max(2,int(part[2])+(part[1]!='at least')) if part else 2
        rows=db.execute('SELECT gid,hits FROM tags WHERE kind=? AND hits>=? ORDER BY gid LIMIT 50',(k,minimum)).fetchall()
        count=db.execute('SELECT count(*) FROM tags WHERE kind=? AND hits>=?',(k,minimum)).fetchone()[0]
        return f'{count:,} shared {k} identifiers appear in at least {minimum:,} cases. Showing up to 50.', ['Masked indicator','Cases'],[(f'{k} {i}',n) for i,n in rows]
    if re.search(r'\b(topics?|categories|types?)\b',q):
        n=re.search(r'\b(\d{1,2}|three|five|ten)\b',q)
        limit=min(10,int({'three':3,'five':5,'ten':10}.get(n[1],n[1]))) if n else 5
        rows=db.execute('SELECT topic,count(*) FROM cases GROUP BY topic ORDER BY 2 DESC,1 LIMIT ?',(limit,)).fetchall()
        return 'Most frequent suggested topics across the batch, including unconfirmed reports.', ['Topic','Cases'],rows
    if re.search(r'\b(campaigns?|networks?|clusters?|groups?)\b',q):
        networks(batch)
        rows=ranking(db)
        return f'Connected groups · {len(rows):,}   |   Linked cases · {batch.linked:,}. Showing up to ten groups.', ['Group','Cases','Mapped cities','Reported loss'],[(f'N{i}',n,c,money(v)) for i,n,c,v in rows[:10]]
    if 'high priority' in q:
        n=db.execute("SELECT count(*) FROM cases WHERE priority='High'").fetchone()[0]
        return f'{n:,} of {batch.total:,} cases have high priority.',[],[]
    if 'total' in q and re.search(r'\b(loss|losses|lost)\b',q):
        return f'Total reported loss is {money(batch.loss)} across {batch.known:,} known amounts.',[],[]
    return unsupported

def show_cases(db,ids,scores=None):
    import streamlit as st
    import pandas as pd
    ids=list(map(int,ids))
    if not ids:return
    keys=','.join('?' for _ in ids)
    found={i:[f'C{i:03}',t,c,p,s,money(v)] for i,t,c,p,s,v in db.execute(
        f'SELECT id,topic,city,priority,status,loss FROM cases WHERE id IN ({keys})',ids)}
    df=pd.DataFrame([found[i] for i in ids],columns=['Case','Topic','City','Priority','Status','Reported loss'])
    if scores is not None:df.insert(1,'Word overlap',[f'{s:.1%}' for s in scores])
    st.dataframe(df,hide_index=True,width='stretch')

def similarity(batch,demo):
    import streamlit as st
    from lab_ui import window
    a,b=st.columns(2)
    cid=a.number_input('Case number · enter 7 for C007',1,batch.total,7 if demo else 1,key='lab_anchor')
    minimum=b.slider('Minimum similarity (%)',30,100,40 if demo else 55,5,key='lab_cutoff')
    topic,city,priority=batch.db.execute('SELECT topic,city,priority FROM cases WHERE id=?',(cid,)).fetchone()
    st.caption(f'C{cid:03}  ·  {topic}  ·  {city}  ·  {priority} priority')
    matches=batch.words.find(cid,minimum/100)
    if matches is None:
        st.info('This message has fewer than three distinct usable words. Choose another case.')
    else:
        ids,scores=matches
        if len(ids):
            st.subheader(f'{len(ids):,} similar complaints')
            start=window('Results · 25 per page',len(ids),25,f'sim_{cid}_{minimum}')
            show_cases(batch.db,ids[start:start+25],scores[start:start+25])
        else:st.info('No matches at this threshold. Try a lower cutoff or another case.')
    with st.expander('How similarity works'):
        st.write('We compare up to 64 distinct words per message using cosine similarity. Common English filler words, numbers, links and address-like strings are filtered. A short synonym list groups terms like courier and parcel. Only hashed word features are retained in the search index.')
        st.caption('A high score can reflect routine wording. Word order, negation and meaning can be missed. Scores are approximate and do not measure the probability of fraud.')

def groups(batch):
    import streamlit as st
    import pandas as pd
    from lab_ui import window
    networks(batch)
    rows=ranking(batch.db)
    if not rows:
        st.info('No shared identifiers were found. Try Similar messages to check for repeated wording.')
        return
    st.caption('Each group follows direct and indirect connections through matching phones, email addresses, domains or UPI IDs. Common services may connect unrelated complaints.')
    start=window(f'{len(rows):,} groups · 25 per page',len(rows),25,'group_list')
    options={f'N{i}':(i,n,c,v) for i,n,c,v in rows[start:start+25]}
    name=st.selectbox('Connected group',list(options),format_func=lambda k:f'{k}  ·  {options[k][1]:,} cases  ·  {options[k][2]:,} mapped cities  ·  {money(options[k][3])}')
    gid,count,_,_=options[name]
    db=batch.db
    links=db.execute("""SELECT kind,gid,hits FROM tags WHERE gid IN (
        SELECT e.gid FROM clusters c CROSS JOIN edges e WHERE c.network=? AND e.id=c.id)
        ORDER BY hits DESC,gid LIMIT 10""",(gid,)).fetchall()
    st.markdown('**Strongest shared links**')
    df=pd.DataFrame([(f'{k} {g}',n) for k,g,n in links],columns=['Masked indicator','Cases'])
    st.dataframe(df,column_config={'Cases':st.column_config.ProgressColumn('Matching cases',min_value=0,max_value=count,format='%d')},hide_index=True,width='stretch')
    st.caption('Up to ten indicators by case count. A complaint may match several indicators. Each case contributes to the group loss only once.')
    pos=window('Members · 25 per page',count,25,'members_'+name)
    ids=[i for i, in db.execute('SELECT id FROM clusters WHERE network=? ORDER BY id LIMIT 25 OFFSET ?',(gid,pos))]
    show_cases(db,ids)
    cid=st.selectbox('Trace a member',ids,format_func=lambda i:f'C{i:03}')
    tags=[f'{k} {g} ({n:,} cases)' for k,g,n in db.execute('SELECT kind,gid,hits FROM edges JOIN tags USING(gid) WHERE id=? ORDER BY gid',(cid,))]
    st.write(' · '.join(tags))

def assistant(batch,demo):
    import streamlit as st
    import pandas as pd
    st.caption('Ask about the whole batch in English. This rule-based assistant uses local database queries. No external AI service receives the questions.')
    choices=QUESTIONS.copy()
    if demo:choices[1]='Find UPI IDs connected to at least 2 complaints.'
    def choose(q):st.session_state.lab_question=q
    st.session_state.setdefault('lab_question',choices[0])
    q=st.text_input('Investigation question',key='lab_question',max_chars=200)
    title,headers,rows=answer(batch,q)
    st.info(title)
    if rows:st.dataframe(pd.DataFrame(rows,columns=headers),hide_index=True,width='stretch')
    st.markdown('**Try a question**')
    cols=st.columns(2)
    for i,question in enumerate(choices):
        cols[i%2].button(question,key=f'lab_ask{i}',on_click=choose,args=(question,),width='stretch')
    st.caption('Supported questions cover city loss rankings, shared identifiers, topic counts, connected groups, high priority counts and total loss. No date or city filters.')

def page(hero,go,model):
    import streamlit as st
    from bulk_lab import ingest
    ss=st.session_state
    hero('Advanced Intelligence','Compare complaints, follow shared identifiers and ask questions about your batch.')
    batch=ss.get('lab_store')
    demo=batch is None
    if not demo and not hasattr(batch,'words'):
        st.info('This batch predates v9. Download the register in the Lab, clear it and reimport your original CSV to enable search.')
        st.button('Open Lab',on_click=go,args=('Investigation Lab',))
        return
    if demo:
        if 'lab_example' not in ss:
            ss.lab_example=ingest(io.BytesIO(demo_csv().encode()),model())
        batch=ss.lab_example
        with batch.db:
            for i,c in enumerate(ss.get('lab_cases',[]),1):
                batch.db.execute('UPDATE cases SET priority=?,status=?,loss=? WHERE id=?',(c['priority'],c['status'],c['loss'],i))
        batch.refresh()
    a,b=st.columns([3,1])
    a.markdown('**Fictional demo · 10 complaints**' if demo else f'**Investigation Lab · {batch.total:,} uploaded complaints**')
    a.caption('Import a redacted CSV in the Lab to replace this example.' if demo else 'Session only · Clear Lab to remove this batch and its search index.')
    b.button('Open Lab',on_click=go,args=('Investigation Lab',),width='stretch')
    view=st.radio('Analysis',['Ask assistant','Similar messages','Connected groups','3D network'],horizontal=True,key='lab_advanced',label_visibility='collapsed')
    with st.container(border=True):
        if view=='Ask assistant':assistant(batch,demo)
        elif view=='Similar messages':similarity(batch,demo)
        elif view=='Connected groups':groups(batch)
        else:
            from network3d import explorer
            explorer(batch)
    st.caption('Human review required. Shared wording and connections alone cannot establish identity or fraud.')
