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
        content=' '.join((subject[:400],preview[:10000])).strip()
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
    try:auth=st.secrets.get('auth',{})
    except (FileNotFoundError,KeyError):auth={}
    logged=bool(auth and st.user.is_logged_in)
    active=provider(auth,st.user.to_dict()) if logged else None
    if active and not st.user.tokens.get('access'):active=None
    ready=[k for k in PROVIDERS if configuration(auth,k) is not None]
    hero('Connected accounts','Check an email from any inbox. Paste the text or upload a saved email without signing in.')
    def forget():
        ss.pop('mail_rows',None)
        ss.pop('mail_source',None)
    def reset():
        forget()
        ss.pop('mail_text',None)
        ss.mail_rev=ss.get('mail_rev',0)+1
    def run(source,get_items):
        forget()
        try:
            ss.mail_rows=screen(get_items(),classify,names)
            ss.mail_source=source
        except MailError as ex:st.warning(str(ex))
        except Exception:st.warning('Unable to scan this email. Check the input and try again.')
    if logged:
        if active:st.success(PROVIDERS[active]+' connected · Read only')
        else:st.warning('Mail access is unavailable. Disconnect and sign in again to reconnect.')
        with st.expander('Manage connection'):
            st.caption('Disconnecting clears this app session, including Lab data. Revoke access in your provider settings to remove consent.')
            if st.button('Disconnect and clear session'):
                clear()
                st.logout()
                return
    modes=['Paste email','Upload file']
    if active:modes.insert(0,'My inbox')
    elif not logged and ready:modes.append('Connect inbox')
    with st.container(border=True):
        mode=st.segmented_control('How would you like to check email?',modes,default=modes[0],
            key='mail_mode',on_change=reset,label_visibility='collapsed') or modes[0]
        if mode=='Paste email':
            st.caption('Copy the subject and message from Gmail, Outlook or any mail app. Remove personal details, passwords and OTPs before pasting. Text is processed on this server.')
            msg=st.text_area('Email text',placeholder='Paste your email here…',height=135,max_chars=10000,key='mail_text',on_change=forget)
            left,right=st.columns(2)
            if left.button('Scan email',type='primary',width='stretch'):
                if msg.strip():run('Pasted email',lambda:[('','','',msg.strip())])
                else:st.warning('Paste an email above or try the demo.')
            if right.button('Scan demo inbox',width='stretch',help='Try six fictional emails. Your pasted text is ignored.'):
                run('Fictional demo',lambda:DEMO)
        elif mode=='Upload file':
            st.caption('Choose a redacted .eml file up to 500 KB. The full file reaches this server. We check headers and the first 1,000 body characters. Attachments are skipped.')
            f=st.file_uploader('Saved email (.eml)',type=['eml'],key='mailfile'+str(ss.get('mail_rev',0)),on_change=forget)
            if f and f.size>500000:st.error('File exceeds 500 KB.')
            elif f and st.button('Scan email file',type='primary'):run('Saved email',lambda:[parse_eml(f.getvalue())])
        elif mode=='Connect inbox':
            st.write('Choose your provider and approve read-only access. You decide when to scan.')
            for k in ready:
                preview=configuration(auth,k)
                st.caption(PROVIDERS[k]+(' grants read access to mail content. We request headers and a short preview.' if preview else ' shares the subject, sender and reply address.'))
                if st.button('Connect '+PROVIDERS[k],width='stretch'):st.login(k)
        elif active:
            count=st.selectbox('How many recent emails?', [1,5,10],on_change=forget)
            preview=configuration(auth,active)
            st.caption('Read only · No automatic monitoring. We request the subject, sender and reply address'+(' plus a short preview.' if preview else '.'))
            if st.button('Scan inbox now',type='primary'):
                run(PROVIDERS[active]+' inbox',lambda:read_inbox(active,st.user.tokens['access'],count,preview))
    if 'mail_rows' in ss:
        rows=ss.mail_rows
        st.subheader(ss.get('mail_source','Email')+' · Results')
        if rows:
            if len(rows)>1:
                tiles([('Scanned',len(rows))]+[(level,sum(r['Priority']==level for r in rows)) for level in LEVELS])
                st.dataframe(pd.DataFrame(rows),hide_index=True,width='stretch')
                idx=st.selectbox('Review result',range(len(rows)),format_func=lambda i:rows[i]['Email']+' · '+rows[i]['Topic'])
            else:idx=0
            r=rows[idx]
            show=st.warning if r['Priority']!=LEVELS[2] else st.info
            show(r['Priority']+' · '+r['Topic']+' · '+r['Text signal'])
            st.write(r['Reason'])
            if r['Other signals']!='None':st.caption('Also detected · '+r['Other signals'])
            st.download_button('Download summary',pd.DataFrame(rows).to_csv(index=False),'mail-review.csv','text/csv')
        else:st.info('No inbox messages returned.')
    if 'mail_rows' in ss or ss.get('mail_text') or mode=='Upload file':
        st.button('Clear email and results',on_click=reset)
    if not logged and len(ready)<len(PROVIDERS):
        missing=' and '.join(PROVIDERS[k] for k in PROVIDERS if k not in ready)
        with st.expander('Connect '+missing if not ready else 'Why is '+missing+' unavailable?'):
            st.write('Direct sign-in is unavailable for '+missing+' on this site. Use Paste email or Upload file to scan now.')
            st.markdown('[Setup instructions for the site owner](https://github.com/aryamamtamishra-design/CyberShield-AI/blob/main/MAIL.md)')
    st.caption('No email text enters scan history. The SMS model has not been validated for email. It cannot verify senders or confirm safety.')
