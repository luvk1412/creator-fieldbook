import json
from unittest.mock import Mock

import pytest
from conftest import CHANNEL, MINE
from google.oauth2.credentials import Credentials
from mcp.server.fastmcp.exceptions import ToolError

from creator_fieldbook import auth
from creator_fieldbook.auth import SCOPES, TOKEN_URI, Profile


def test_keyring_round_trip_and_pkce(fieldbook, monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "system_keyring", lambda: auth.keyring)
    saved = {}
    monkeypatch.setattr(
        auth.keyring, "get_password", lambda service, name: saved.get((service, name))
    )
    monkeypatch.setattr(
        auth.keyring,
        "set_password",
        lambda service, name, record: saved.update({(service, name): record}),
    )
    monkeypatch.setattr("builtins.input", lambda _: "y")
    desktop = tmp_path / "local.json"
    desktop.write_text(
        json.dumps(
            {
                "installed": {
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": TOKEN_URI,
                    "client_id": "example",
                    "client_secret": "example",
                }
            }
        )
    )
    flow = Mock()
    flow.return_value.run_local_server.return_value = Credentials(
        "fake-token",
        refresh_token="example",
        client_id="example",
        client_secret="example",
        token_uri=TOKEN_URI,
        scopes=SCOPES,
    )
    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", flow)
    fieldbook.pending.append(MINE)
    auth.login("work", desktop, fieldbook.reads)
    assert flow.call_args.kwargs["autogenerate_code_verifier"]
    assert flow.return_value.run_local_server.call_args.kwargs["host"] == "127.0.0.1"
    assert Profile.load("work").channel == CHANNEL
    with pytest.raises(ToolError, match="Unknown profile"):
        Profile.load("another")


def test_bad_oauth_client_never_opens_browser(monkeypatch, tmp_path):
    monkeypatch.setattr(auth, "system_keyring", lambda: auth.keyring)
    monkeypatch.setattr(auth.keyring, "get_password", lambda *_: None)
    path = tmp_path / "bad.json"
    path.write_text('{"installed":{"auth_uri":"https://example.com"}}')
    with pytest.raises(ToolError, match="desktop"):
        auth.login("test", path, None)


def test_rejects_unknown_credential_store(monkeypatch):
    monkeypatch.setattr(auth.keyring, "get_keyring", lambda: object())
    with pytest.raises(ToolError, match="credential store"):
        auth.system_keyring()
