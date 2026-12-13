"""Register the tools enabled at startup. Never accept credentials from MCP."""

from functools import wraps

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import studio, trends, youtube
from .common import NOTICE, Reads, Result, now


def create_server(*, key=None, profile=None, profiles=(), exports=None, reads=None):
    profiles = tuple(profiles) + ((profile,) if profile else ())
    channels = [{"profile": p.name, "channel_id": p.channel} for p in profiles]
    reads = reads or Reads()
    exports = exports or {}
    server = FastMCP(
        "Creator Fieldbook",
        log_level="ERROR",
        instructions=(
            NOTICE
            + " Cite video URLs and observation times. Use two dated observations for growth. "
            "Keep Studio data private. Never pass it to public tools. "
            "For multiple Studio channels, use studio_list_channels. "
            "Ask which channel to use if unclear. Never guess."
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
        if name == "studio_list_channels":
            origin = "Creator Fieldbook"
        if name == "studio_reach":
            origin = "YouTube Reporting API"
        annotations = ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=name
            not in (
                "trends_explore_link",
                "trends_read_export",
                "fieldbook_status",
                "studio_list_channels",
            ),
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
            missing.append("Use --youtube with a saved key or YOUTUBE_API_KEY.")
        if not profiles:
            missing.append("Run creator-fieldbook setup and start with --profile NAME for Studio.")
        if not exports:
            missing.append("Use --trends-file ALIAS=PATH to read a Trends CSV.")
        return {
            "tools": sorted(names),
            "missing_setup": missing,
            "trends_exports": sorted(exports),
            "studio_channel": profiles[0].channel if len(profiles) == 1 else None,
            "studio_channels": channels,
            "last_reach": reads.last_reach,
            "requests_this_process": dict(reads.calls),
            "trends_api": "No direct Explore API. Use a link or a selected Trends export.",
        }

    if key:
        youtube.register(tool, reads, key)
    if profiles:

        @tool
        def studio_list_channels() -> Result:
            """List enabled Studio profile names and channel IDs locally. No Google requests."""
            return {"channels": channels, "channel_required": len(channels) > 1}

        studio.register(tool, reads, profiles)
    trends.register(tool, reads, exports)
    return server
