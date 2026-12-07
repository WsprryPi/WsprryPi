"""Authorize the maintainer's shared intake Dropbox app and store credentials in Wrangler."""
import getpass
import json
import subprocess
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

key = input("Dropbox app key: ").strip()
secret = getpass.getpass("Dropbox app secret: ")
print("Open this URL in your browser and authorize the project's Dropbox account:")
print("https://www.dropbox.com/oauth2/authorize?" + urlencode(dict(
    client_id=key, response_type="code", token_access_type="offline", scope="files.content.write")))
code = getpass.getpass("Single-use authorization code: ").strip()
body = urlencode(dict(code=code, client_id=key, client_secret=secret,
                      grant_type="authorization_code")).encode()
with urlopen("https://api.dropboxapi.com/oauth2/token", body, timeout=20) as reply:
    refresh = json.load(reply)["refresh_token"]
# Wrangler accepts a JSON object on stdin. Credentials stay out of argv and files.
subprocess.run(["npx", "--no-install", "wrangler", "secret", "bulk"],
               cwd=Path(__file__).resolve().parent, check=True, text=True,
               input=json.dumps(dict(INTAKE_DROPBOX_APP_KEY=key, INTAKE_DROPBOX_APP_SECRET=secret,
                                     INTAKE_DROPBOX_REFRESH_TOKEN=refresh)))
