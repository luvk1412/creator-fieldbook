import asyncio
import sys
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.server.fastmcp.exceptions import ToolError

from creator_fieldbook.trends import read_exports


def test_inventory(fieldbook):
    tools = asyncio.run(fieldbook.server.list_tools())
    assert len(tools) == 21
    for tool in tools:
        assert tool.annotations.readOnlyHint
        assert not tool.annotations.destructiveHint
        assert "url" not in tool.inputSchema["properties"]
    assert fieldbook.call("fieldbook_status")["tools"] == sorted(t.name for t in tools)
    assert not fieldbook.calls


@pytest.mark.parametrize("prop", ["youtube", "news", "images", "froogle", ""])
def test_trends_properties(fieldbook, prop):
    result = fieldbook.call(
        "trends_explore_link", terms=["one & two", "हिंदी"], gprop=prop, region="IN"
    )
    q = parse_qs(urlsplit(result["url"]).query, keep_blank_values=True)
    assert q["gprop"] == [prop] and q["q"] == ["one & two,हिंदी"]
    assert not fieldbook.calls


def test_rss_is_google_search(fieldbook):
    xml = '<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>Test</title><ht:approx_traffic>50+</ht:approx_traffic></item></channel></rss>'
    result = fieldbook.call("trends_now", httpx.Response(200, text=xml), region="AE")
    assert result["property"] == "Google Search"
    assert result["items"][0]["approximate_traffic"] == "50+"


def test_rss_rejects_dtd(fieldbook):
    with pytest.raises(ToolError):
        fieldbook.call(
            "trends_now",
            httpx.Response(200, text="<!DOCTYPE rss><rss><channel/></rss>"),
            region="IN",
        )


def test_export_selected_at_startup(fieldbook, tmp_path):
    f = tmp_path / "trend.csv"
    f.write_text('\ufeffCategory: All\n\nDay,"term, in IN"\n1,<1\n')
    assert read_exports([("chart", f)])["chart"][2] == ["Day", "term, in IN"]
    result = fieldbook.call("trends_read_export", alias="chart", offset=1)
    assert result["rows"] == [["day", "<1"]]
    with pytest.raises(ToolError):
        fieldbook.call("trends_read_export", alias=str(f))


def test_real_stdio_without_credentials():
    async def smoke():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-c", "from creator_fieldbook.cli import main; main()", "serve"],
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            tools = await client.list_tools()
            assert {t.name for t in tools.tools} == {
                "fieldbook_status",
                "trends_now",
                "trends_explore_link",
            }
            result = await client.call_tool("trends_explore_link", {"terms": ["airport"]})
            assert result.structuredContent["settings"]["gprop"] == "youtube"
            assert (await client.call_tool("studio_reach", {})).isError

    asyncio.run(smoke())
