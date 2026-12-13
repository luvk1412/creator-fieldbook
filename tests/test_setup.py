import json
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from conftest import CHANNEL
from google.oauth2.credentials import Credentials
from mcp.server.fastmcp.exceptions import ToolError

from creator_fieldbook import auth, cli, setup
from creator_fieldbook.common import Reads

REGIONS = {"items": [{"id": "US"}]}
DESKTOP = {
    "installed": {
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": auth.TOKEN_URI,
        "client_id": "example",
        "client_secret": "example",
    }
}
OTHER = "UC" + "2" * 22


def channel(handle, cid=CHANNEL):
    return {"items": [{"id": cid, "snippet": {"customUrl": handle}}]}


@pytest.fixture
def terminal(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    client = tmp_path / "Desktop client.json"
    client.write_text(json.dumps(DESKTOP))
    saved = {}
    vault = SimpleNamespace(
        get_password=lambda service, name: saved.get((service, name)),
        set_password=lambda service, name, value: saved.update({(service, name): value}),
    )
    monkeypatch.setattr(auth, "system_keyring", lambda: vault)
    secret = Mock(side_effect=AssertionError("Unexpected API key prompt"))
    monkeypatch.setattr(setup.getpass, "getpass", secret)
    sign_in = Mock(
        return_value=Credentials(
            "fake-token",
            refresh_token="refresh-example",
            client_id="example",
            client_secret="example",
            token_uri=auth.TOKEN_URI,
            scopes=auth.SCOPES,
        )
    )
    flow = Mock()
    flow.return_value.run_local_server = sign_in
    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", flow)
    responses = []
    requests = []

    def respond(request):
        assert request.method == "GET"
        requests.append(request)
        value = responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value if isinstance(value, httpx.Response) else httpx.Response(200, json=value)

    monkeypatch.setattr(cli, "Reads", lambda: Reads(httpx.MockTransport(respond)))

    def run(*args, answers=()):
        prompts = Mock(side_effect=answers)
        monkeypatch.setattr("builtins.input", prompts)
        monkeypatch.setattr(sys, "argv", ["creator-fieldbook", *args])
        cli.run()
        assert prompts.call_count == len(answers)
        return [c.args[0] for c in prompts.call_args_list]

    yield SimpleNamespace(
        run=run,
        saved=saved,
        secret=secret,
        sign_in=sign_in,
        client=client,
        requests=requests,
        responses=responses,
    )
    assert not responses


def test_setup_checks_key_then_file_then_loops(terminal, capsys):
    t = terminal
    t.secret.side_effect = ["input-key"]
    t.responses.extend([REGIONS, channel("@First"), channel("@Second", OTHER)])
    prompts = t.run("setup", answers=["yes", str(t.client), "y", "y", "y", "y", "n"])
    assert "Enable" in prompts[0] and "JSON" in prompts[1]
    assert sum("Add a YouTube channel" in p for p in prompts) == 3
    request = t.requests[0]
    assert request.url.path.endswith("/i18nRegions")
    assert request.headers["x-goog-api-key"] == "input-key"
    assert "input-key" not in str(request.url) and "authorization" not in request.headers
    assert t.saved[setup.PUBLIC_KEY] == "input-key"
    assert t.saved[setup.CLIENT_PATH] == str(t.client.resolve())
    assert auth.Profile.load("first").channel == CHANNEL
    assert auth.Profile.load("second").channel == OTHER
    assert t.sign_in.call_count == 2
    out = capsys.readouterr().out
    assert "input-key" not in out and "fake-token" not in out and "refresh-example" not in out
    t.responses.append(REGIONS)
    assert len(t.run("setup", answers=["n"])) == 1
    assert t.sign_in.call_count == 2 and t.secret.call_count == 1


def test_existing_key_and_default_client_skip_to_add_prompt(terminal, tmp_path):
    t = terminal
    default = tmp_path / ".config" / "fieldbook" / "client.json"
    default.parent.mkdir(parents=True)
    t.client.rename(default)
    t.saved[setup.PUBLIC_KEY] = "working"
    t.responses.append(REGIONS)
    prompts = t.run("setup", answers=["n"])
    assert "Add a YouTube channel" in prompts[0]
    assert t.saved == {setup.PUBLIC_KEY: "working"}
    t.sign_in.assert_not_called()
    t.secret.assert_not_called()


def test_env_key_is_used_without_copying(terminal, monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "env-key")
    terminal.responses.append(REGIONS)
    terminal.run("setup", answers=[""])
    assert terminal.requests[0].headers["x-goog-api-key"] == "env-key"
    assert not terminal.saved


def test_rejected_keys_retried_without_logging(terminal, capsys):
    t = terminal
    t.saved[setup.PUBLIC_KEY] = "old-value"
    t.secret.side_effect = ["bad-value", "replacement"]
    t.responses.extend([httpx.Response(400), httpx.Response(403, text="bad-value"), REGIONS])
    t.run("setup", answers=["y", ""])
    assert t.saved[setup.PUBLIC_KEY] == "replacement"
    out = capsys.readouterr().out
    assert not any(key in out for key in ("old-value", "bad-value", "replacement"))


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("offline"),
        httpx.Response(503),
        httpx.Response(403, text="quotaExceeded"),
        httpx.Response(429),
    ],
)
def test_inconclusive_key_check_preserves_key_and_continues(terminal, error):
    t = terminal
    t.saved[setup.PUBLIC_KEY] = "keep"
    t.responses.append(error)
    prompts = t.run("setup", answers=[str(t.client), "n"])
    assert "JSON" in prompts[0] and t.saved[setup.PUBLIC_KEY] == "keep"
    t.secret.assert_not_called()


def test_no_echo_fallback_or_plaintext_storage(terminal):
    terminal.secret.side_effect = setup.getpass.GetPassWarning()
    terminal.run("setup", answers=["y", ""])
    assert not terminal.saved


def test_skip_public_and_repair_missing_or_invalid_client(terminal, tmp_path):
    t = terminal
    t.saved[setup.CLIENT_PATH] = str(tmp_path / "moved.json")
    bad = tmp_path / "web.json"
    bad.write_text('{"web":{}}')
    prompts = t.run("setup", answers=["n", "missing", str(bad), f'"{t.client}"', "n"])
    assert sum("JSON" in p for p in prompts) == 3
    assert t.saved == {setup.CLIENT_PATH: str(t.client.resolve())}
    t.sign_in.assert_not_called()


def test_login_without_client_points_to_setup(terminal):
    with pytest.raises(ToolError, match="creator-fieldbook setup"):
        terminal.run("login")
    terminal.sign_in.assert_not_called()
    assert not terminal.requests


def test_login_once_uses_saved_path_and_accepts_alias(terminal):
    t = terminal
    t.run("setup", answers=["n", str(t.client), "n"])
    t.responses.append(channel("@First"))
    t.run("login", "work", answers=["y"])
    assert t.sign_in.call_count == 1 and auth.Profile.load("work").channel == CHANNEL
    with pytest.raises(ToolError, match="exists"):
        t.run("login", "work")
    assert t.sign_in.call_count == 1


def test_one_time_client_and_no_name(terminal):
    terminal.responses.append(channel("@First"))
    terminal.run("login", "--client", str(terminal.client), answers=["y"])
    assert auth.Profile.load("first").channel == CHANNEL
    assert setup.CLIENT_PATH not in terminal.saved


def test_cancel_and_duplicate_return_to_setup_loop(terminal):
    t = terminal
    t.responses.extend([channel("@First"), channel("@First"), channel("@Other")])
    t.run("setup", answers=["n", str(t.client), "y", "n", "y", "y", "y", "n"])
    assert t.sign_in.call_count == 3
    assert (auth.SERVICE, "first") in t.saved and (auth.SERVICE, "other") not in t.saved


def test_cancel_in_browser_does_not_show_private_error(terminal, capsys):
    t = terminal
    t.sign_in.side_effect = ValueError("private-code")
    t.run("setup", answers=["n", str(t.client), "y", "n"])
    out = capsys.readouterr().out
    assert "sign-in did not finish" in out and "private-code" not in out


def test_serve_uses_saved_key_only_with_youtube(terminal, monkeypatch):
    terminal.saved[setup.PUBLIC_KEY] = "saved-value"
    create = Mock()
    monkeypatch.setattr(cli, "create_server", create)
    terminal.run("serve")
    assert create.call_args.kwargs["key"] is None
    terminal.run("serve", "--youtube")
    assert create.call_args.kwargs["key"] == "saved-value"
    monkeypatch.setenv("YOUTUBE_API_KEY", "env-value")
    terminal.run("serve", "--youtube")
    assert create.call_args.kwargs["key"] == "env-value"


def test_removed_schedule_command(terminal):
    with pytest.raises(SystemExit) as error:
        terminal.run("setup-reach", "main")
    assert error.value.code == 2 and not terminal.requests


def test_invalid_environment_with_valid_saved_key_skips_prompts(terminal, monkeypatch, capsys):
    monkeypatch.setenv("YOUTUBE_API_KEY", "invalid-environment-value")
    terminal.saved[setup.PUBLIC_KEY] = "saved-value"
    terminal.responses.extend([httpx.Response(400), REGIONS])
    prompts = terminal.run("setup", answers=[""])
    assert "JSON" in prompts[0] and "Unset" in capsys.readouterr().out
    assert terminal.saved == {setup.PUBLIC_KEY: "saved-value"}


def test_stale_client_login_suggests_setup(terminal):
    terminal.saved[setup.CLIENT_PATH] = str(terminal.client)
    terminal.client.write_text("not JSON")
    with pytest.raises(ToolError, match="setup first"):
        terminal.run("login", "existing")
    terminal.sign_in.assert_not_called()


def test_login_without_credential_store(terminal, monkeypatch):
    monkeypatch.setattr(auth, "system_keyring", Mock(side_effect=ToolError("No supported store.")))
    with pytest.raises(ToolError, match="setup first"):
        terminal.run("login")
    terminal.sign_in.assert_not_called()
