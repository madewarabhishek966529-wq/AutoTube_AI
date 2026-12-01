"""YouTube OAuth auth — encrypt token with Fernet (doc 07)."""

import json
import os
from pathlib import Path

from cryptography.fernet import Fernet
from google_auth_oauthlib.flow import InstalledAppFlow

from ..config import settings

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


def _fernet() -> Fernet:
    return Fernet(settings.FERNET_KEY.encode())


def run_auth():
    """Run the OAuth flow once. Produces data/yt_token.enc."""
    client_file = settings.YT_CLIENT_SECRET_FILE
    token_file = settings.YT_TOKEN_FILE
    Path(token_file).parent.mkdir(parents=True, exist_ok=True)

    flow = InstalledAppFlow.from_client_secrets_file(client_file, SCOPES)
    creds = flow.run_local_server(port=8080, access_type="offline", prompt="consent")

    token_json = creds.to_json()
    encrypted = _fernet().encrypt(token_json.encode())
    Path(token_file).write_bytes(encrypted)
    print(f"Token saved to {token_file}")


def load_creds():
    """Load, decrypt, refresh if needed, re-save token. Returns google credentials."""
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    token_file = settings.YT_TOKEN_FILE
    data = Path(token_file).read_bytes()
    token_json = _fernet().decrypt(data).decode()
    info = json.loads(token_json)
    creds = Credentials.from_authorized_user_info(info, SCOPES)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # re-save
        Path(token_file).write_bytes(_fernet().encrypt(creds.to_json().encode()))

    return creds


class AuthError(Exception):
    pass