# Apne computer par ek baar chalao: pip install google-auth-oauthlib
# python get_refresh_token.py  (client_secret.json isi folder me rakho)
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file("client_secret.json",
    ["https://www.googleapis.com/auth/youtube.upload"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
print("\nREFRESH TOKEN (secret rakho):\n", creds.refresh_token)
