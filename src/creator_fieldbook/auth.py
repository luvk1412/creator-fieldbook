"""Only the command line can enroll or disconnect a Studio profile."""

import json
import re
from dataclasses import dataclass

import httpx
import keyring
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from mcp.server.fastmcp.exceptions import ToolError

from .common import DATA

SERVICE = "creator-fieldbook"
SCOPES = [
    "https://www.googleapis.com/auth/" + s for s in ("youtube.readonly", "yt-analytics.readonly")
]
TOKEN_URI = "https://oauth2.googleapis.com/token"


def system_keyring():
    backend = keyring.get_keyring()
    # Never fall back to a plaintext credential file or an in-memory test backend.
    supported = {
        "keyring.backends.macOS",
        "keyring.backends.Windows",
        "keyring.backends.SecretService",
        "keyring.backends.kwallet",
    }
    for candidate in getattr(backend, "backends", [backend]):
        if type(candidate).__module__ in supported:
            return candidate
    raise ToolError("Enable a supported system credential store before using Studio.")


def check_grant(creds):
    if set(creds.scopes or ()) != set(SCOPES) or (
        creds.granted_scopes is not None and set(creds.granted_scopes) != set(SCOPES)
    ):
        raise ToolError("Unexpected OAuth permissions. Revoke access and reconnect this profile.")


def channel_id(reads, headers):
    doc = reads.get(
        "channels.mine",
        DATA + "/channels",
        {"mine": "true", "part": "id", "fields": "items/id"},
        headers,
    )
    items = doc.get("items", [])
    if len(items) != 1 or not re.fullmatch(r"UC[\w-]{22}", items[0]["id"], re.ASCII):
        raise ToolError("Select exactly one channel at sign-in.")
    return items[0]["id"]


@dataclass
class Profile:
    name: str
    channel: str
    creds: Credentials

    def save(self):
        record = {"channel": self.channel, "credentials": json.loads(self.creds.to_json())}
        system_keyring().set_password(SERVICE, self.name, json.dumps(record))

    @classmethod
    def load(cls, name):
        value = system_keyring().get_password(SERVICE, name)
        if not value:
            raise ToolError("Unknown profile. Use the local login command first.")
        data = json.loads(value)
        info = data["credentials"]
        if info.get("token_uri") != TOKEN_URI:
            raise ToolError("Unexpected token service.")
        creds = Credentials.from_authorized_user_info(info)
        check_grant(creds)
        return cls(name, data["channel"], creds)

    def verified_headers(self, reads):
        check_grant(self.creds)
        if not self.creds.valid:
            try:
                self.creds.refresh(Request())
                check_grant(self.creds)
                self.save()
            except Exception:
                raise ToolError("OAuth refresh failed. Reconnect the Studio profile.") from None
        headers = {"Authorization": "Bearer " + self.creds.token}
        if channel_id(reads, headers) != self.channel:
            raise ToolError("Channel mismatch. Reconnect the intended profile.")
        return headers


def login(name, path, reads):
    if system_keyring().get_password(SERVICE, name):
        raise ToolError("This profile exists. Use a new name or disconnect it first.")
    config = json.loads(path.read_text(encoding="utf-8"))
    installed = config.get("installed", {})
    if (
        installed.get("auth_uri")
        not in (
            "https://accounts.google.com/o/oauth2/auth",
            "https://accounts.google.com/o/oauth2/v2/auth",
        )
        or installed.get("token_uri") != TOKEN_URI
    ):
        raise ToolError("Use a Google desktop OAuth client file.")
    flow = InstalledAppFlow.from_client_config(
        {"installed": installed}, scopes=SCOPES, autogenerate_code_verifier=True
    )
    creds = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=180,
        authorization_prompt_message=None,
        prompt="consent",
        access_type="offline",
    )
    check_grant(creds)
    if not creds.refresh_token:
        raise ToolError("No refresh token received. Reconnect the profile.")
    channel = channel_id(reads, {"Authorization": "Bearer " + creds.token})
    print("Selected channel: https://www.youtube.com/channel/" + channel)
    if input("Store this channel in the system keyring? [y/N] ").lower() == "y":
        Profile(name, channel, creds).save()
        print("Profile saved.")


def disconnect(name):
    profile = Profile.load(name)
    response = httpx.post(
        "https://oauth2.googleapis.com/revoke",
        data={"token": profile.creds.refresh_token},
        trust_env=False,
        timeout=20,
    )
    if response.status_code != 200:
        raise ToolError(
            "Google could not confirm revocation. Check your Google account permissions."
        )
    system_keyring().delete_password(SERVICE, name)
