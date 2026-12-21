"""Optional workspace. The main scanner and its history are never mutated."""
from collections import Counter
import math,json,sqlite3
import pandas as pd
import streamlit as st
from lab import (build,demo_csv,links_for,summary,amount,money,pdf,STATES,PRIORITIES)

def graph(cases,groups,focus=None):
    if not groups:
        st.info('No shared phone, email, domain or UPI handle found in this batch.')
        return
    if not focus:st.caption('Choose an indicator to see matching cases and their other links. Hover over nodes for details. Shared identifiers cannot establish common ownership or fraud.')
    tag=focus or st.selectbox('Shared indicator',list(groups),format_func=lambda k:f'{k}  ·  {len(groups[k])} cases')
    ids=groups[tag]
    lookup={c['id']:c for c in cases}
    import plotly.graph_objects as go
    page=0
    if len(ids)>10:page=st.selectbox('Cases per view · 10',range(math.ceil(len(ids)/10)),format_func=lambda i:f'Page {i+1}')
    shown=ids[page*10:page*10+10]
    extra=sorted({k for i in shown for k in lookup[i]['links'] if k!=tag})
    if len(extra)>10:st.caption('Showing the first 10 related indicators. The full list is in Reports.')
    extra=extra[:10]
    def coords(rows,x):
        return {key:(x,(len(rows)-1-2*n)/max(len(rows),1)) for n,key in enumerate(rows)}
    pos={tag:(0,0),**coords(shown,1),**coords(extra,2)}
    fig=go.Figure()
    for item in [tag,*extra]:
        for cid in shown:
            if cid in groups[item]:
                fig.add_trace(go.Scatter(x=[pos[item][0],1],y=[pos[item][1],pos[cid][1]],mode='lines',
                    line=dict(width=2,color='#4f829c'),hoverinfo='skip'))
    for keys,colour,symbol,size in [([tag],'#66ead2','diamond',28),(shown,'#a899ff','circle',19),(extra,'#6dc8ff','diamond',18)]:
        if not keys:continue
        details=[(lookup[k]['topic']+' · '+lookup[k]['status']+' · '+money(lookup[k]['loss'])) if k in lookup else str(len(groups[k]))+' matching cases' for k in keys]
        fig.add_trace(go.Scatter(x=[pos[k][0] for k in keys],y=[pos[k][1] for k in keys],text=keys,
          customdata=details,mode='markers+text',textposition='bottom center',textfont=dict(size=12,color='#eef7ff'),
          marker=dict(size=size,color=colour,symbol=symbol,line=dict(width=1,color='white')),
          hovertemplate='%{text}<br>%{customdata}<extra></extra>'))
    fig.update_layout(height=max(300,68*max(len(shown),len(extra))),showlegend=False,margin=dict(t=15,l=8,r=8,b=15),
       xaxis=dict(visible=False,range=[-.46,2.46 if extra else 1.46]),yaxis=dict(visible=False,range=[-1.22,1.12]),
       plot_bgcolor='#0b1729',paper_bgcolor='#0b1729',dragmode='pan')
    st.plotly_chart(fig,use_container_width=True,config={'displaylogo':False})
    st.caption('Diamond · masked identifier      ●  Circle · complaint ID. Matching uses exact normalised values within this batch.')
    case=st.selectbox('Inspect linked case',ids)
    c=lookup[case]
    st.write(' · '.join([case,c['topic'],c['status'],money(c['loss'])]))
    st.caption('Shared identifiers  ·  '+', '.join(c['links']))
    st.caption('Related case IDs on this page  ·  '+', '.join(sorted({i for t in c['links'] for i in groups[t]}-{case})))

def cases_view(cases,batch=None):
    view='All' if batch else st.selectbox('Filter by status',['All',*STATES])
    active=[c for c in cases if view in ('All',c['status'])]
    if not active:st.info('No matching cases.');return
    st.dataframe(pd.DataFrame(summary(active)),hide_index=True,use_container_width=True)
    cid=st.selectbox('Case to update',[c['id'] for c in active])
    c=next(r for r in active if r['id']==cid)
    st.caption('Priority is initially suggested by the message model and review rules. Your changes apply only to this session.')
    with st.form('lab_edit_'+cid+'_'+str(st.session_state.lab_rev)):
        a,b=st.columns(2)
        status=a.selectbox('Case status',STATES,index=STATES.index(c['status']))
        priority=b.selectbox('Priority',PRIORITIES,index=PRIORITIES.index(c['priority']))
        value=st.text_input('Reported loss in INR · leave blank if unknown',value='' if c['loss'] is None else f"{c['loss']/100:.2f}",max_chars=14)
        if c['suggested'] is not None:
            st.caption('Amount mentioned in text · '+money(c['suggested'])+'. Check it against the source before entering it as a loss.')
        if st.form_submit_button('Save case changes',type='primary'):
            try:loss=amount(value)
            except ValueError as e:st.error(str(e));return
            c.update(status=status,priority=priority,loss=loss)
            if batch:
                with batch.db:
                    batch.db.execute('UPDATE cases SET status=?,priority=?,loss=? WHERE id=?',(status,priority,loss,int(cid[1:])))
                batch.refresh()
            st.session_state.lab_saved=cid
            st.rerun()

def losses(cases):
    known=[c for c in cases if c['loss'] is not None]
    st.caption(f'{len(known)} of {len(cases)} cases have a reported amount. Missing amounts are excluded. Each row counts once, even when linked.')
    if not known:st.info('Enter reported losses in Cases to see totals.');return
    field=st.radio('Group by',['City','Topic','Status'],horizontal=True).lower()
    totals=Counter()
    for c in known:totals[c[field]]+=c['loss']
    import plotly.express as px
    df=pd.DataFrame([(k,v/100) for k,v in totals.most_common()],columns=[field.title(),'INR'])
    fig=px.bar(df.head(12).iloc[::-1],x='INR',y=field.title(),orientation='h',color_discrete_sequence=['#5de3ce'],text_auto=',.2f')
    fig.update_layout(height=max(250,min(620,len(df)*55)),template='plotly_dark',margin=dict(t=8,b=8,l=8,r=8),
                      paper_bgcolor='rgba(0,0,0,0)',plot_bgcolor='rgba(0,0,0,0)')
    st.plotly_chart(fig,use_container_width=True)
    if len(df)>12:st.caption('Chart shows 12 largest totals.')
    st.dataframe(df,hide_index=True,use_container_width=True)

def hotspots(cases,cities=None,total=None):
    from earth_view import template
    if cities is None:cities=Counter((c['city'],c['lat'],c['lon']) for c in cases if c['lat'] is not None)
    st.caption('Counts are based on reported Indian cities in the city column. Pins mark approximate city centres. They cannot locate a sender or establish crime rates.')
    if not cities:
        from earth_view import globe
        st.info('No unambiguous city matches. Use the English city name on its own.')
        globe([])
        return
    pts=[(f'{k[0]} · {n}',k[1],k[2],n) for k,n in cities.most_common(100)]
    if len(cities)>100:st.caption("Globe shows the 100 busiest cities. All matched cities appear below.")
    payload=json.dumps(pts,ensure_ascii=True).replace('<',r'\u003c')
    html=template().replace('__TITLE__','REPORTED CITIES').replace('__POINTS__',payload)
    html=html.replace('name,phi,lambda]','name,phi,lambda,count]').replace('arc(x,y,11,','arc(x,y,9+Math.min(7,Math.sqrt(count))*4,').replace('arc(x,y,4.5,','arc(x,y,3+Math.min(7,Math.sqrt(count))*1.6,')
    st.iframe(html,height=470)
    st.caption(f'{sum(cities.values())} mapped · {(total or len(cases))-sum(cities.values())} missing or ambiguous · © GeoNames CC BY 4.0')
    st.dataframe(pd.DataFrame([(k[0],n) for k,n in cities.most_common()],columns=['City','Complaints']),hide_index=True,use_container_width=True)

def page_ui(hero,tiles,classify,model):
    ss=st.session_state
    ss.setdefault('lab_rev',0)
    if ss.get('lab_view')=='3D map' and (ss.get('lab_cases') or 'lab_store' in ss):
        st.subheader('Investigation Lab · Reported cities')
    else:
        hero('Investigation Lab','Explore one complaint batch at a time. The Lab keeps its cases separate from the main scanner.')
    def reset():
        if 'lab_store' in ss:ss.lab_store.close()
        if 'lab_example' in ss:ss.lab_example.close()
        ss.lab_rev=ss.get('lab_rev',0)+1
        for key in list(ss):
            if key.startswith('lab_') and key!='lab_rev':ss.pop(key,None)
    if 'lab_store' in ss:
        bulk_ui(ss.lab_store,tiles,reset)
        return
    def start(raw,source):
        try:cases=build(raw,classify)
        except ValueError as exc:st.error(str(exc));return
        ss.lab_cases=cases
        ss.lab_source=source
    if 'lab_cases' not in ss:
        st.caption('Session only · Use fictional or redacted data. Files are processed on this server. The Lab keeps case summaries, masked links and hashed word features for Advanced Intelligence. No messages enter scan history.')
        a,b=st.columns(2)
        with a,st.container(border=True):
            st.subheader('Try the demo')
            st.write('10 fictional complaints across six cities. Follow a shared UPI handle from one case to another.')
            if st.button('Load fictional cases',type='primary',use_container_width=True):start(demo_csv().encode(),'Fictional demo')
        with b,st.container(border=True):
            st.subheader('Import a batch')
            st.download_button('Download example CSV',demo_csv(),'complaints.csv','text/csv',use_container_width=True)
            f=st.file_uploader('UTF-8 CSV · 100,000 rows · 50 MB',type=['csv'],max_upload_size=50,key='lab_upload_'+str(ss.get('lab_rev',0)))
            if f and f.size>50_000_000:st.error('Maximum file size is 50 MB.')
            elif f is not None and st.button('Import complaints'):
                from bulk_lab import ingest
                bar=st.progress(0,text='Preparing models…')
                def progress(n):
                    if n:bar.progress(.88*f.tell()/f.size,text=f'{n:,} complaints processed')
                    else:bar.progress(.9,text='Indexing shared identifiers…')
                try:
                    ss.lab_store=ingest(f,model(),progress)
                    if 'lab_example' in ss:ss.pop('lab_example').close()
                    for k in ('lab_question','lab_anchor','lab_advanced','lab_cutoff'):ss.pop(k,None)
                except ValueError as exc:st.error(str(exc))
                except (OSError,sqlite3.Error,MemoryError):st.error('Import interrupted. Try a smaller file.')
                finally:bar.empty()
        with st.expander('CSV format and privacy'):
            st.write('Required column • message (up to 2,000 characters). Optional columns • city, loss_inr, phone, upi, email, domain. Use one row per complaint and reuse fictional identifiers consistently. Reported losses must be in rupees without commas. Empty amounts are unknown.')
            st.caption('Text recognition is approximate. Indian mobile numbers and address-like strings can be misidentified. Up to 32 indicators per case are checked. Case IDs follow row order. Use only a single batch in this session.')
        if 'lab_cases' in ss or 'lab_store' in ss:st.rerun()
        return
    cases=ss.lab_cases
    groups=links_for(cases)
    a,b=st.columns([3,1])
    a.caption(ss.lab_source+'  ·  Session only  ·  Download reports before clearing.')
    b.button('Clear Lab',on_click=reset)
    tiles([('Complaints',len(cases)),('Linked cases',sum(bool(c['links']) for c in cases)),('Reported loss',money(sum(c['loss'] for c in cases if c['loss'] is not None)) if any(c['loss'] is not None for c in cases) else 'Unknown'),('Open',sum(c['status']=='Open' for c in cases))])
    view=st.radio('Lab view',['Network','Cases','Losses','3D map','Reports'],horizontal=True,key='lab_view')
    if ss.get('lab_saved'):st.success(ss.pop('lab_saved')+' updated.')
    if view=='Network':graph(cases,groups)
    elif view=='Cases':cases_view(cases)
    elif view=='Losses':losses(cases)
    elif view=='3D map':hotspots(cases)
    else:
        st.subheader('Batch reports')
        st.caption('Includes current statuses, priorities, reported losses, city names and masked links. Raw messages and identifiers are omitted. Review the export before sharing.')
        st.download_button('Download investigation PDF',pdf(cases,ss.lab_source),'investigation-lab.pdf','application/pdf',type='primary')
        st.download_button('Export case register',pd.DataFrame(summary(cases)).to_csv(index=False),'case-register.csv','text/csv')

def window(label,count,size,key):
    pages=math.ceil(count/size)
    if pages<=1:return 0
    return size*(st.number_input(f'{label} · page of {pages:,}',1,pages,1,key='lab_'+key)-1)

def case_rows(db,query,args):
    cases=[]
    for i,topic,priority,city,loss,suggested,status in db.execute(
            'SELECT id,topic,priority,city,loss,suggested,status FROM cases '+query,args):
        tags=[f'{k} {g}' for k,g in db.execute('SELECT kind,gid FROM edges JOIN tags USING(gid) WHERE id=? ORDER BY gid',(i,))]
        cases.append(dict(id=f'C{i:03}',topic=topic,priority=priority,city=city,loss=loss,
                          suggested=suggested,status=status,links=tags))
    return cases

def bulk_ui(batch,tiles,reset):
    db=batch.db
    a,b=st.columns([3,1])
    a.caption(f'CSV · Processed in {batch.seconds:.1f}s · Session only · Download reports before clearing.')
    b.button('Clear Lab',on_click=reset)
    tiles([('Complaints',f'{batch.total:,}'),('Linked cases',f'{batch.linked:,}'),('Reported loss',money(batch.loss)),('Open',f'{batch.open:,}')])
    view=st.radio('Lab view',['Network','Cases','Losses','3D map','Reports'],horizontal=True,key='lab_view')
    if st.session_state.get('lab_saved'):st.success(st.session_state.pop('lab_saved')+' updated.')
    if view=='Cases':
        status=st.selectbox('Filter by status',['All',*STATES])
        where,args=('',()) if status=='All' else ('WHERE status=?',(status,))
        count=db.execute('SELECT count(*) FROM cases '+where,args).fetchone()[0]
        if not count:st.info('No matching cases.');return
        offset=window(f'{count:,} cases · 50 per page',count,50,'cases_'+status+'_'+str(count))
        cases_view(case_rows(db,where+' ORDER BY id LIMIT 50 OFFSET ?',(*args,offset)),batch)
    elif view=='Network':
        count=db.execute('SELECT count(*) FROM tags').fetchone()[0]
        if not count:st.info('No shared indicators found. Open Cases to review individual complaints.');return
        offset=window(f'{count:,} shared indicators · 50 per page',count,50,'tags')
        tags={f'{k} {g}':(g,n) for g,k,n in db.execute('SELECT gid,kind,hits FROM tags WHERE gid>? ORDER BY gid LIMIT 50',(offset,))}
        focus=st.selectbox('Shared indicator',list(tags),format_func=lambda t:f'{t} · {tags[t][1]:,} cases')
        gid,hits=tags[focus]
        pos=window('Linked cases · 10 per page',hits,10,'network_'+str(gid))
        st.caption(f'Showing {pos+1:,}–{min(pos+10,hits):,} of {hits:,} matches. Connections and hover counts cover this page only. A shared identifier does not prove fraud.')
        rows=case_rows(db,'WHERE id IN (SELECT id FROM edges WHERE gid=? ORDER BY id LIMIT 10 OFFSET ?) ORDER BY id',(gid,pos))
        graph(rows,links_for(rows),focus)
    elif view=='3D map':
        cities=Counter({(c,x,y):n for c,x,y,n in db.execute('SELECT city,lat,lon,count(*) FROM cases WHERE lat IS NOT NULL GROUP BY city,lat,lon')})
        hotspots([],cities,batch.total)
    elif view=='Losses':
        st.caption(f'{batch.known:,} of {batch.total:,} cases have a reported amount. Unknown amounts are excluded.')
        if not batch.known:return
        field=st.radio('Group by',['City','Topic','Status'],horizontal=True).lower()
        data=db.execute(f'SELECT {field},sum(loss) FROM cases WHERE loss IS NOT NULL GROUP BY {field} ORDER BY sum(loss) DESC')
        df=pd.DataFrame([(k,v/100) for k,v in data],columns=[field.title(),'INR'])
        st.bar_chart(df.head(12),x=field.title(),y='INR',color='#5de3ce',horizontal=True)
        st.dataframe(df,hide_index=True,use_container_width=True)
    else:
        st.subheader('Batch reports')
        st.caption('The PDF summarises the batch. The CSV contains every case with masked links. Both omit original messages and contact details.')
        st.download_button('Download summary PDF',batch_pdf(batch),'lab-summary.pdf','application/pdf')
        if st.button('Prepare full CSV'):
            st.download_button('Export case register',batch.register(),'case-register.csv','text/csv',on_click='ignore')

def batch_pdf(batch):
    from io import BytesIO
    from reportlab.pdfgen.canvas import Canvas
    out=BytesIO()
    c=Canvas(out)
    c.setFillColorRGB(.04,.13,.22)
    c.rect(0,710,600,140,fill=1,stroke=0)
    c.setFillColorRGB(.4,.95,.82)
    c.setFont('Helvetica-Bold',12)
    c.drawString(42,795,'CYBERSHIELD   /   INVESTIGATION LAB')
    c.setFont('Helvetica-Bold',24)
    c.drawString(42,747,f'{batch.total:,} complaints reviewed by the system')
    c.setFillColorRGB(.04,.13,.22)
    c.setFont('Helvetica',13)
    c.drawString(42,670,f'{batch.linked:,} linked cases   /   {batch.open:,} open   /   {batch.known:,} reported amounts')
    c.drawString(42,640,'Reported loss   '+money(batch.loss).replace('₹','INR '))
    y=590
    for field in ['priority','status','topic']:
        c.setFont('Helvetica-Bold',13)
        c.drawString(42,y,field.upper())
        y-=22
        c.setFont('Helvetica',11)
        for k,n in batch.db.execute(f'SELECT {field},count(*) FROM cases GROUP BY {field} ORDER BY count(*) DESC'):
            c.drawString(42,y,k)
            c.drawRightString(520,y,f'{n:,}')
            y-=20
        y-=20
    c.drawString(42,48,'Review manually. Shared identifiers and automated priorities cannot confirm fraud.')
    c.save()
    return out.getvalue()
