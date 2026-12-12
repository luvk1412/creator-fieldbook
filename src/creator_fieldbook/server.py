"""Register the tools enabled at startup. Never accept credentials from MCP."""

from functools import wraps

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import studio, trends, youtube
from .common import NOTICE, Reads, Result, now


def create_server(*, key=None, profile=None, exports=None, reads=None):
    reads = reads or Reads()
    exports = exports or {}
    server = FastMCP(
        "Creator Fieldbook",
        log_level="ERROR",
        instructions=(
            NOTICE
            + " Cite video URLs and observation times. Use two dated observations for growth. "
            "Keep Studio data private. Never pass it to public tools."
        ),
    )
    names = []

    def tool(fn):
        name = fn.__name__
        names.append(name)
        origin = {
            "youtube": "YouTube Data API",
            "studio": "YouTube Analytics API",
            "trends": "Google Trends",
        }.get(name.split("_")[0], "Creator Fieldbook")
        if name == "studio_reach":
            origin = "YouTube Reporting API"
        annotations = ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=name
            not in ("trends_explore_link", "trends_read_export", "fieldbook_status"),
        )

        @wraps(fn)
        def guarded(**kwargs):
            try:
                result = fn(**kwargs)
                return {"source": origin, "observed_at": now(), "notice": NOTICE, **result}
            except ToolError:
                raise
            except Exception:
                raise ToolError(
                    "Cannot read the response. Check the source and local setup."
                ) from None

        return server.tool(annotations=annotations)(guarded)

    @tool
    def fieldbook_status() -> Result:
        """Check available tools, missing setup and requests in this process. This does not contact Google."""
        missing = []
        if not key:
            missing.append("Enable --youtube with YOUTUBE_API_KEY.")
        if not profile:
            missing.append("Sign in locally and start with --profile NAME for Studio.")
        if not exports:
            missing.append("Use --trends-file ALIAS=PATH to read a Trends CSV.")
        return {
            "tools": sorted(names),
            "missing_setup": missing,
            "trends_exports": sorted(exports),
            "studio_channel": profile.channel if profile else None,
            "last_reach": reads.last_reach,
            "requests_this_process": dict(reads.calls),
            "trends_api": "No direct Explore API. Use a link or a selected Trends export.",
        }

    if key:
        youtube.register(tool, reads, key)
    if profile:
        studio.register(tool, reads, profile)
    trends.register(tool, reads, exports)
    return server
