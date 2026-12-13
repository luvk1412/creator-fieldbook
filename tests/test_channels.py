import asyncio
import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from conftest import CHANNEL, DATES, VIDEO
from mcp.server.fastmcp.exceptions import ToolError

from creator_fieldbook import cli
from creator_fieldbook.auth import SCOPES, Profile
from creator_fieldbook.common import Reads
from creator_fieldbook.server import create_server

OTHER = "UC" + "2" * 22
CHANNELS = [
    {"profile": "main", "channel_id": CHANNEL},
    {"profile": "second", "channel_id": OTHER},
]
REPORTS = {
    "studio_channel_overview": DATES,
    "studio_video_performance": dict(DATES, video_id=VIDEO),
    "studio_content_types": DATES,
    "studio_traffic_sources": DATES,
    "studio_search_terms": DATES,
    "studio_retention": dict(DATES, video_id=VIDEO),
    "studio_audience": DATES,
    "studio_reach": {"day": DATES["start"]},
}


@pytest.fixture
def profiles():
    return [
        Profile(
            row["profile"],
            row["channel_id"],
            SimpleNamespace(valid=True, token=f"token-{i}", scopes=SCOPES, granted_scopes=None),
        )
        for i, row in enumerate(CHANNELS)
    ]


def call(server, name, **kwargs):
    return asyncio.run(server.call_tool(name, kwargs))[1]


def test_only_enabled_channels_listed(profiles, monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["fieldbook", "serve", "--profile", "main", "--profile", "second"]
    )
    monkeypatch.setattr(Profile, "load", {p.name: p for p in profiles}.__getitem__)
    started = []
    monkeypatch.setattr(
        "creator_fieldbook.server.FastMCP.run", lambda s, transport: started.append(s)
    )
    cli.run()
    (server,) = started
    listing = call(server, "studio_list_channels")
    assert listing["channels"] == CHANNELS
    assert listing["channel_required"] and listing["source"] == "Creator Fieldbook"
    status = call(server, "fieldbook_status")
    assert status["studio_channels"] == CHANNELS and status["studio_channel"] is None
    assert not status["requests_this_process"]
    assert "token-" not in str((listing, status))


@pytest.mark.parametrize("count", [1, 2])
def test_channel_schema_and_invalid_requests(profiles, count):
    reads = Reads(httpx.MockTransport(Mock(side_effect=AssertionError)))
    server = create_server(profiles=profiles[:count], reads=reads)
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    assert not tools["studio_list_channels"].annotations.openWorldHint
    assert call(server, "studio_list_channels")["channel_required"] == (count > 1)
    assert call(server, "fieldbook_status")["studio_channel"] == (CHANNEL if count == 1 else None)
    for name, args in REPORTS.items():
        schema = tools[name].inputSchema
        field = schema["properties"]["channel"]
        assert ("channel" in schema["required"]) == (count > 1)
        assert field["enum"] == [s for p in profiles[:count] for s in (p.name, p.channel)]
        if count == 1:
            assert field["default"] == "main"
        else:
            assert "default" not in field
            with pytest.raises(ToolError, match="channel"):
                call(server, name, **args)
        with pytest.raises(ToolError, match="Unknown Studio channel"):
            call(server, name, channel="unconfigured", **args)
    assert not reads.calls


@pytest.mark.parametrize("name", REPORTS)
def test_reports_use_only_selected_credentials(profiles, name):
    requests = []

    def respond(request):
        token = request.headers["authorization"]
        requests.append(token)
        assert request.method == "GET" and "channel" not in request.url.params
        if request.url.params.get("mine") == "true":
            channel = {"Bearer token-0": CHANNEL, "Bearer token-1": OTHER}[token]
            return httpx.Response(200, json={"items": [{"id": channel}]})
        return httpx.Response(200, json={})

    server = create_server(profiles=profiles, reads=Reads(httpx.MockTransport(respond)))
    for selector, index in [("second", 1), (CHANNEL, 0), (OTHER, 1)]:
        report = call(server, name, channel=selector, **REPORTS[name])
        assert requests[-2:] == [f"Bearer token-{index}"] * 2
        assert report["profile"] == profiles[index].name
        assert report["channel_id"] == profiles[index].channel
        if name == "studio_reach":
            assert (
                call(server, "fieldbook_status")["last_reach"]["channel_id"] == report["channel_id"]
            )
    with pytest.raises(ToolError, match="channel"):
        call(server, name, **REPORTS[name])
    assert len(requests) == 6


def test_duplicate_or_ambiguous_profiles_fail_at_startup(profiles):
    first, second = profiles
    for conflict in (
        first,
        replace(second, channel=first.channel),
        replace(second, name=first.channel),
    ):
        with pytest.raises(ToolError, match="unique"):
            create_server(profiles=[first, conflict])


def test_wrong_channel_grant_cannot_fall_back_to_other_profile(profiles):
    def wrong_channel(request):
        assert request.headers["authorization"] == "Bearer token-1"
        return httpx.Response(200, json={"items": [{"id": CHANNEL}]})

    reads = Reads(httpx.MockTransport(wrong_channel))
    server = create_server(profiles=profiles, reads=reads)
    with pytest.raises(ToolError, match="mismatch"):
        call(server, "studio_channel_overview", channel="second", **DATES)
    assert reads.calls == {"channels.mine": 1}
