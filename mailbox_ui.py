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

