"""Investigator-only case review with verified Google identity. Fail closed."""
import io,time,textwrap,math
from datetime import datetime,timezone

def allowed(claims,emails):
    return (isinstance(emails,(list,tuple)) and isinstance(claims.get('sub'),str) and bool(claims['sub'].strip())
            and claims.get('iss') in ('accounts.google.com','https://accounts.google.com')
            and claims.get('email_verified') is True and isinstance(claims.get('email'),str) and bool(claims['email'].strip())
            and isinstance(claims.get('exp'),(float,int)) and math.isfinite(claims['exp']) and claims['exp']>time.time()
            and claims['email'].casefold() in {x.strip().casefold() for x in emails if isinstance(x,str)})

def report_pdf(info,decision=None):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor
    buf=io.BytesIO()
    c=canvas.Canvas(buf,pagesize=A4)
    c.setTitle('CyberShield AI | Investigation summary')
    def label(x,y,text,size=11,bold=False,color='#142540'):
        c.setFillColor(HexColor(color));c.setFont('Helvetica-Bold' if bold else 'Helvetica',size)
        c.drawString(x,y,str(text))
    c.setFillColor(HexColor('#10203d'));c.rect(0,710,596,132,fill=1,stroke=0)
    label(40,805,'CYBERSHIELD AI    /    '+('INVESTIGATOR REVIEW' if decision else 'PUBLIC DEMO'),11,True,'#60e2ce')
    label(40,765,info.get('source','Text')+' investigation summary',23,True,'#ffffff')
    label(40,736,'Generated '+datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),10,False,'#c4d9f1')
    for x,title,value in [(40,'PREDICTION',info['prediction']),(224,'PRIORITY',info['review']['priority']),(394,'LANGUAGE HINT',info.get('language','Unknown').split(' ·')[0])]:
        label(x,675,title,9,True,'#336678');label(x,651,value,13,True)
    blocks=[
        ('01    Model and scores',info['model']+'   /   '+('   '.join(f'{k} {v:.1%}' for k,v in info['scores'].items()) or 'No score')),
        ('02    Suggested topic and review reason',str(info['review']['topic'])+'   /   '+str(info['review']['reason'])),
        ('03    Warning indicators',', '.join(info['warning_rules']) or 'None matched. Safety is unknown.'),
        ('04    Technical clues',f"Hosts {info['host_count']}   /   Phone references {info['phone_count']}   /   Numbering country {info['numbering_country']}"),
        ('05    Geographic clues',(', '.join(r['Country'] for r in info['region_clues'][:5]) or 'None')+'. Sender location unknown.'),
        ('06    Review status',decision or 'Automated screening only. No authenticated review recorded.')]
    for i,(title,detail) in enumerate(blocks):
        y=614-i*78
        c.setStrokeColor(HexColor('#d8e1e8'));c.line(40,y+10,555,y+10)
        label(40,y-10,title,12,True)
        for j,line in enumerate(textwrap.wrap(detail,83)[:3]):label(40,y-28-j*13,line,10)
    label(40,123,'Scan time UTC   '+info['scan_utc'],10,True)
    label(40,93,'Experimental transcript screening. Call accuracy is unverified.' if info.get('source')=='Voice transcript' else 'Scores are uncalibrated. Confirm independently before taking action.',10)
    label(40,74,'Message text, links, sender IDs and full phone numbers are omitted.',10)
    label(40,40,'CyberShield AI    /    Independent research prototype',9,True,'#336678')
    c.save()
    return buf.getvalue()

def review_panel(hero,go,clear):
    import streamlit as st
    hero('Investigator access','Only approved, verified Google accounts can create reviewed reports.')
    try:
        auth=st.secrets.get('auth',{})
        cfg=auth.get('investigator',auth)
        emails=st.secrets.get('investigators',{}).get('emails',[])
    except (FileNotFoundError,KeyError):
        cfg={};emails=[]
    if (cfg.get('server_metadata_url')!='https://accounts.google.com/.well-known/openid-configuration'
            or not isinstance(emails,(list,tuple)) or not emails
            or not all(cfg.get(k) for k in ('client_id','client_secret','server_metadata_url')) or not all(auth.get(k) for k in ('cookie_secret','redirect_uri'))):
        st.warning('Investigator workspace locked. The owner must configure Google sign-in and approved email addresses in Streamlit Secrets.')
        st.caption('The public demo remains available for fictional and redacted data only.')
        return
    if not st.user.is_logged_in:
        if st.button('Sign in with Google',type='primary'): st.login('investigator' if 'investigator' in auth else None)
        return
    if st.button('Sign out and clear session'):
        clear()
        st.logout()
        return
    if st.user.get('aud')!=cfg['client_id'] or not allowed(st.user.to_dict(),emails):
        st.error('Access denied or session expired. Sign out and use an approved account.')
        return
    ss=st.session_state
    st.success('Verified investigator session')
    if (not ss.get('report_info') or 'latest' not in ss or not ss.get('history')
            or ss.report_info.get('scan_utc')!=ss.history[-1]['time_utc']):
        st.info('Open Investigation reports after scanning a message, then return here to review it.')
        st.button('Open investigation reports',on_click=go,args=('Investigation reports',))
        return
    info=ss.report_info
    st.write('Scan UTC',info['scan_utc'])
    st.text(ss.source)
    st.write(info['prediction'],info['review']['priority'],info['review']['reason'])
    decision=st.selectbox('Investigator disposition',['Choose a disposition','Refer for further review','Insufficient evidence','Dismiss after review'],key='disposition_'+info['scan_utc'])
    if decision!='Choose a disposition' and allowed(st.user.to_dict(),emails):
        st.download_button('Download reviewed PDF',report_pdf(info,decision),'reviewed.pdf','application/pdf')
        st.caption('Session-only disposition. No complaint is filed or transmitted.')
