"""Manual email screening. Provider credentials never enter demo data or scan history."""
import re,time,html
from email.parser import BytesParser
from email.policy import default
from email.utils import parseaddr
from html.parser import HTMLParser
import requests
from triage import assess,LEVELS

GMAIL='https://gmail.googleapis.com/gmail/v1/users/me/messages'
GRAPH='https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages'
GOOGLE='https://accounts.google.com'
MS='https://login.microsoftonline.com/'
SCOPES={'gmail':('https://www.googleapis.com/auth/gmail.metadata','https://www.googleapis.com/auth/gmail.readonly'),
        'outlook':('https://graph.microsoft.com/Mail.ReadBasic','https://graph.microsoft.com/Mail.Read')}
PROVIDERS={'gmail':'Gmail','outlook':'Outlook'}
DEMO=[
 ('Urgent bank verification','bank@example.org','payments@help.example','Your account is blocked. Send your OTP immediately.'),
 ('Friday meeting','team@example.org','','Are we meeting at college tomorrow at 10?'),
 ('Delivery fee pending','dispatch@example.org','','Pay now at https://parcel.example/track to release your package.'),
 ('UPI cashback','rewards@example.org','','Aapka refund ready hai, abhi UPI PIN bhejo.'),
 ('Trip photos','friend@example.org','','I will bring the pictures on Sunday.'),
 ('Lottery winner','lottery@example.org','claim@prizes.example','You have won a prize. Claim your reward now.')]
class MailError(Exception):pass

def configuration(auth,key):
    cfg=auth.get(key,{})
    exposed=auth.get('expose_tokens',[])
    if exposed=='access':exposed=['access']
    if (not isinstance(exposed,(list,tuple)) or 'access' not in exposed or
        not auth.get('redirect_uri') or not auth.get('cookie_secret') or
        not cfg.get('client_id') or not cfg.get('client_secret')):return None
    url=cfg.get('server_metadata_url','')
    if key=='gmail':
        if url!=GOOGLE+'/.well-known/openid-configuration':return None
    elif not re.fullmatch(r'https://login\.microsoftonline\.com/[a-fA-F0-9-]{36}/v2\.0/\.well-known/openid-configuration',url):return None
    scopes=set(cfg.get('client_kwargs',{}).get('scope','').split())
    for i,scope in enumerate(SCOPES[key]):
        if 'openid' in scopes and scopes-{'openid','profile','email'}=={scope}:return bool(i)
    return None

def provider(auth,claims):
    exp=claims.get('exp')
    if not isinstance(exp,(int,float)) or exp<=time.time() or not claims.get('sub'):return None
    issuer=claims.get('iss','')
    for key in PROVIDERS:
        if configuration(auth,key) is None:continue
        cfg=auth[key]
        if claims.get('aud')!=cfg['client_id']:continue
        if key=='gmail' and issuer in [GOOGLE,'accounts.google.com']:return key
        if key=='outlook' and issuer==cfg['server_metadata_url'].split('/.well-known')[0]:return key
    return None

def fetch(url,token,params):
    try:
        r=requests.get(url,params=params,headers={'Authorization':'Bearer '+token},allow_redirects=False,timeout=(4,8))
        if r.status_code in (401,403):raise MailError('Mail permission missing or expired. Disconnect and sign in again.')
        if r.status_code==429:raise MailError('Provider rate limit. Try again later.')
        if r.status_code!=200:raise MailError('Provider could not return the inbox. Try again later.')
        return r.json()
    except (requests.RequestException,ValueError):
        raise MailError('The mail service did not respond normally. No results saved.') from None

def read_inbox(key,token,n,preview):
    if not token or key not in PROVIDERS or n not in (1,5,10):raise MailError('Invalid mail connection or scan limit.')
    items=[]
    if key=='gmail':
        ids=fetch(GMAIL,token,{'labelIds':'INBOX','maxResults':n,'fields':'messages(id)'}).get('messages',[])
        for item in ids[:n]:
            mid=item['id']
            if not re.fullmatch('[a-zA-Z0-9_-]{1,128}',mid):raise MailError('Unexpected message ID.')
            msg=fetch(GMAIL+'/'+mid,token,{'format':'metadata','metadataHeaders':['Subject','From','Reply-To'],
                'fields':'payload/headers'+(',snippet' if preview else '')})
            fields={h['name'].lower():h.get('value','') for h in msg.get('payload',{}).get('headers',[])}
            items.append((fields.get('subject',''),fields.get('from',''),fields.get('reply-to',''),
                         html.unescape(msg.get('snippet',''))[:255] if preview else ''))
    else:
        data=fetch(GRAPH,token,{'$top':n,'$orderby':'receivedDateTime desc',
                    '$select':'subject,from,replyTo'+(',bodyPreview' if preview else '')})
        def address(o):return ((o or {}).get('emailAddress') or {}).get('address','')
        for m in data['value'][:n]:
            items.append((m.get('subject') or '',address(m.get('from')),address((m.get('replyTo') or [{}])[0]),
                         (m.get('bodyPreview') or '')[:255] if preview else ''))
    return items

class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.chunks=[]
    def handle_data(self,data):self.chunks.append(data)

def parse_eml(raw):
    if not raw or len(raw)>500000:raise MailError('Choose an .eml file up to 500 KB.')
    try:
        m=BytesParser(policy=default).parsebytes(raw)
        if not m.keys():raise MailError('Missing message headers.')
        body=m.get_body(preferencelist=('plain','html'))
        text=''
        if body and not body.get_filename():
            text=body.get_content()
            if body.get_content_type()=='text/html':
                parser=Plain()
                parser.feed(text)
                text=' '.join(parser.chunks)
        return tuple(str(m.get(k,'')) for k in ('Subject','From','Reply-To'))+(' '.join(text.split())[:1000],)
    except MailError:raise
    except Exception:raise MailError('Could not parse this email. Try a smaller plain-text export.') from None

def domain(address):
    try:
        email=parseaddr(address)[1]
        return email.rsplit('@',1)[-1].strip().casefold() if '@' in email else ''
    except (IndexError,ValueError):return ''

def screen(items,classify,names):
    rows=[]
    for i,(subject,sender,reply,preview) in enumerate(items,1):
        content=' '.join((subject[:400],preview[:1000])).strip()
        out=classify(content) if content else dict(label='unclassified',warnings=[],probabilities={})
        topic,level,reason=assess(content,out)
        a,b=domain(sender),domain(reply)
        if a and b and a!=b:
            reason='Reply-To and From domains differ. This can also happen with legitimate mailing services.'
            if level==LEVELS[2]:level=LEVELS[1]
        rows.append({'Email':f'Mail {i:02}','Priority':level,'Topic':topic,
                     'Text signal':names.get(out['label'],'Unclassified'),'Reason':reason,
                     'Other signals':', '.join(out['warnings']) or 'None'})
    return sorted(rows,key=lambda r:LEVELS.index(r['Priority']))

def mail_page(hero,tiles,classify,names,clear):
    import streamlit as st
    import pandas as pd
    ss=st.session_state
    hero('Connected accounts','Screen a small inbox sample on demand. Choose a provider or try the fictional inbox.')
    try:auth=st.secrets.get('auth',{})
    except (FileNotFoundError,KeyError):auth={}
    logged=bool(auth and st.user.is_logged_in)
    active=provider(auth,st.user.to_dict()) if logged else None
    if active and not st.user.tokens.get('access'):active=None
    st.caption('Read only · One account per sign-in · No automatic monitoring. The server processes selected fields. No mailbox text goes into scan history.')
    for col,(key,name) in zip(st.columns(2),PROVIDERS.items()):
        mode=configuration(auth,key)
        with col,st.container(border=True):
            st.subheader(name,icon=':material/mail:' if key=='gmail' else ':material/inbox:')
            st.caption('Connected' if key==active else 'Owner setup required' if mode is None else 'Disconnected')
            st.write('Subject, sender and reply address'+(' plus a short preview' if mode else ''))
            if key!=active:
                if st.button('Connect '+name,disabled=mode is None or logged,use_container_width=True):
                    st.login(key)
    if logged:
        if not active:st.warning('No usable mailbox token for this sign-in. Sign out to switch providers.')
        if st.button('Disconnect and clear session'):
            clear()
            st.logout()
            return
        st.caption('Disconnect signs out of this app. To revoke consent, remove the app in your provider account settings.')
    if any(configuration(auth,k) is None for k in PROVIDERS):
        st.markdown('[Owner setup guide](https://github.com/aryamamtamishra-design/CyberShield-AI/blob/main/MAIL.md) · Never enter a mailbox password here.')
    choices=['Fictional inbox','Upload .eml']
    if active:choices.insert(0,PROVIDERS[active]+' inbox')
    mode=st.radio('Message source',choices,horizontal=True)
    if ss.get('mail_mode')!=mode:
        ss.pop('mail_rows',None)
        ss.mail_mode=mode
    def run(get_items):
        ss.pop('mail_rows',None)
        try:ss.mail_rows=screen(get_items(),classify,names)
        except MailError as ex:st.warning(str(ex))
        except Exception:st.warning('Unable to screen this batch. Check the input and try again.')
    if mode=='Fictional inbox':
        st.caption('Six fictional examples, including ordinary messages and suspicious requests. No account needed.')
        if st.button('Scan demo inbox',type='primary'):run(lambda:DEMO)
    elif mode=='Upload .eml':
        st.caption('Only use a fictional or redacted file. The entire file reaches this server. Only headers and up to 1,000 body characters are screened. Attachments are not analysed.')
        f=st.file_uploader('Email export · 500 KB maximum',type=['eml'],key='mailfile'+str(ss.get('upload_id',0)),
                           on_change=lambda:ss.pop('mail_rows',None))
        if f and f.size>500000:st.error('File exceeds 500 KB.')
        elif f and st.button('Screen uploaded email',type='primary'):run(lambda:[parse_eml(f.getvalue())])
    elif active:
        count=st.selectbox('Inbox messages',[1,5,10])
        preview=configuration(auth,active)
        if preview:st.warning('This connection has read access to mail content. Only short previews are requested alongside the headers.')
        if st.button('Scan inbox now',type='primary'):
            run(lambda:read_inbox(active,st.user.tokens['access'],count,preview))
    if 'mail_rows' in ss:
        rows=ss.mail_rows
        if rows:
            tiles([('Scanned',len(rows))]+[(level,sum(r['Priority']==level for r in rows)) for level in LEVELS])
            st.dataframe(pd.DataFrame(rows),hide_index=True,use_container_width=True)
            idx=st.selectbox('Review result',range(len(rows)),format_func=lambda i:rows[i]['Email']+' · '+rows[i]['Topic'])
            st.write(rows[idx]['Reason'])
            st.caption('Additional indicators · '+rows[idx]['Other signals'])
            st.download_button('Export summary CSV',pd.DataFrame(rows).to_csv(index=False),'mail-review.csv','text/csv')
        else:st.info('No inbox messages returned.')
        st.button('Clear mail results',on_click=lambda:ss.pop('mail_rows',None))
    st.caption('Mail numbers follow retrieval order. Screening uses SMS models and simple rules. Email accuracy is unvalidated. No links are opened and no sender identity is verified.')
