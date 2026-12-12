import asyncio
from types import SimpleNamespace

import httpx
import pytest

from creator_fieldbook.auth import SCOPES, Profile
from creator_fieldbook.common import Reads
from creator_fieldbook.server import create_server

VIDEO = "abc12345678"
CHANNEL = "UC" + "1" * 22
MINE = {"items": [{"id": CHANNEL}]}
DATES = {"start": "2026-03-01", "end": "2026-03-07"}


@pytest.fixture
def fieldbook():
    pending = []
    calls = []

    def respond(request):
        calls.append(request)
        assert request.method == "GET"
        assert "test-key" not in str(request.url)
        if request.url.host == "trends.google.com":
            assert (
                "authorization" not in request.headers and "x-goog-api-key" not in request.headers
            )
        elif "authorization" in request.headers:
            assert request.headers["authorization"] == "Bearer fake-token"
            assert "x-goog-api-key" not in request.headers
            assert (
                request.url.host
                in ("youtubeanalytics.googleapis.com", "youtubereporting.googleapis.com")
                or request.url.params["mine"] == "true"
            )
        else:
            assert request.url.host == "youtube.googleapis.com"
            assert request.headers["x-goog-api-key"] == "test-key"
        result = pending.pop(0)
        return result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)

    reads = Reads(httpx.MockTransport(respond))
    creds = SimpleNamespace(valid=True, token="fake-token", scopes=SCOPES, granted_scopes=None)
    profile = Profile("test", CHANNEL, creds)
    server = create_server(
        key="test-key",
        profile=profile,
        exports={"chart": [["date", "term"], ["day", "<1"]]},
        reads=reads,
    )

    def call(name, *responses, **params):
        pending.extend(responses)
        return asyncio.run(server.call_tool(name, params))[1]

    yield SimpleNamespace(
        call=call, calls=calls, profile=profile, reads=reads, server=server, pending=pending
    )
    assert not pending
