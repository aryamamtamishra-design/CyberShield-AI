"""Email review screen with optional provider access."""
from mailbox_ui import (PROVIDERS, LEVELS, DEMO, MailError, configuration, provider,
                        screen, parse_eml, read_inbox)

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
            f=st.file_uploader('Saved email (.eml)',max_upload_size=1,type=['eml'],key='mailfile'+str(ss.get('mail_rev',0)),on_change=forget)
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
