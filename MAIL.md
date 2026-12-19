# CyberShield v7.0 · Connected accounts

Use the fictional inbox before setting up an account. For hosted testing, use dedicated test mailboxes with fictional messages. The app is a public research prototype. Sign-in starts a fresh session. Choose **Connected accounts** again after returning.

## Owner setup

1. Register a **Web** OAuth application for each provider you need. Use the exact redirect URI below. Enable the Gmail API in Google Cloud, configure consent and add your test users. Google classifies Gmail metadata and read-only scopes as restricted. Check verification and security assessment requirements before broader distribution.
2. For Outlook register a Microsoft Entra web app for one organisation. Use the directory tenant GUID and delegated Microsoft Graph Mail.ReadBasic. The example targets Microsoft 365 work or school accounts in that tenant. Obtain tenant approval if required.
3. In Streamlit Community Cloud open your app settings and edit Secrets. Merge the template below with existing settings. Keep one shared auth table and remove unused provider sections. Preserve your existing cookie secret or generate one locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Replace every placeholder in private settings. Never put real secrets in this repository or in chat.
4. For optional investigator access move the original Google client settings under auth.investigator and keep investigators.emails. Use distinct OAuth clients for mail and investigator sign-in. Leave investigator settings out to keep that area locked.
5. Restart, choose **Connected accounts** and connect a test account. Confirm the permission prompt, return and manually scan one message. Try a denied account and an expired grant before adding users.

```toml
[auth]
redirect_uri = "https://cybershield-arya.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_PRIVATE_RANDOM_SECRET"
expose_tokens = ["access"]

[auth.gmail]
client_id = "GOOGLE_MAIL_CLIENT_ID"
client_secret = "GOOGLE_MAIL_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
client_kwargs = {scope = "openid email profile https://www.googleapis.com/auth/gmail.metadata", prompt = "select_account"}

[auth.outlook]
client_id = "MICROSOFT_APPLICATION_ID"
client_secret = "MICROSOFT_SECRET_VALUE"
server_metadata_url = "https://login.microsoftonline.com/TENANT_GUID/v2.0/.well-known/openid-configuration"
client_kwargs = {scope = "openid email profile https://graph.microsoft.com/Mail.ReadBasic", prompt = "select_account"}

[auth.investigator]
client_id = "SEPARATE_GOOGLE_CLIENT_ID"
client_secret = "SEPARATE_GOOGLE_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[investigators]
emails = ["approved-user@example.org"]
```

## Privacy and operation

- Default Gmail metadata and Graph Mail.ReadBasic permissions cover more metadata than the app requests. It requests only inbox IDs where necessary, subjects, From and Reply-To. A scan reads up to 1, 5 or 10 emails. No mailbox changes, background polling, notification sending or attachment scanning.
- To include short previews, separately approve the broader read permission in the provider console and replace gmail.metadata with gmail.readonly or Mail.ReadBasic with Mail.Read. These permissions grant read access to full emails. The app requests only the extra snippet or bodyPreview. Disconnect and reconnect after changing scope.
- The server sees the inputs. The app keeps summary results in session memory. The generated CSV contains only record numbers and derived indicators. The .eml upload sends the entire file to Streamlit. Redact first. No URL is followed. Email prediction accuracy has not been validated.
- One account per browser sign-in. Disconnect clears app state and signs out of this session. Close other tabs. Remove provider consent separately in account settings to revoke the grant. Streamlit manages identity cookies. An expired token requires a new sign-in.

[Streamlit sign-in](https://docs.streamlit.io/develop/api-reference/user/st.login) · [Google scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) · [Microsoft permissions](https://learn.microsoft.com/graph/permissions-reference) · [Streamlit Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
