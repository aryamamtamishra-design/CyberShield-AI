# Investigator access

The public demo processes redacted examples on the server. Only the investigator workspace and reviewed PDF generation require approved Google sign-in. Use separate private hosting and a security review before using real complaints.

1. In Google Cloud create an OAuth web client for this app, configure the consent screen and restrict testers. Register the exact redirect URI below.
2. In Streamlit Community Cloud open the app settings and Secrets. Add the following TOML with your own values. Generate a random cookie secret locally with python -c "import secrets; print(secrets.token_urlsafe(48))". Never put secrets in Git or chat.
3. Save and restart. Test with an approved and a denied account. Sign in before starting a case because login starts a new session. Open Investigation reports, then Investigator access to select a disposition. Log out after use. Remove a user by removing their entry and restarting the app.

```toml
[auth]
redirect_uri = "https://cybershield-arya.streamlit.app/oauth2callback"
cookie_secret = "REPLACE_WITH_RANDOM_SECRET"
client_id = "REPLACE_WITH_GOOGLE_CLIENT_ID"
client_secret = "REPLACE_WITH_GOOGLE_CLIENT_SECRET"
server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"

[investigators]
emails = ["approved-user@example.org"]
```

[Streamlit login](https://docs.streamlit.io/develop/api-reference/user/st.login) · [Cloud secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
