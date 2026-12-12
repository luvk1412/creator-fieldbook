"""Google Trends Explore links, selected exports and public Google Search RSS."""

import csv
import io
import re
from datetime import date
from typing import Annotated, Literal
from urllib.parse import urlencode

from defusedxml import ElementTree
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from .common import RSS, Limit, Query, Region, Result

Property = Literal["youtube", "images", "news", "froogle", ""]
Terms = Annotated[list[Query], Field(max_length=8)]


def read_exports(files):
    exports = {}
    for alias, path in files:
        if alias in exports or not re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", alias):
            raise ToolError("Use a unique file alias with letters, digits, hyphens or underscores.")
        if path.suffix.lower() != ".csv" or not path.is_file() or path.is_symlink():
            raise ToolError("Select a regular Trends CSV file.")
        with path.open("rb") as f:
            raw = f.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ToolError("Each Trends CSV must be at most 2 MB.")
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True))
        if not rows or max(map(len, rows)) > 100 or any(len(s) > 2000 for row in rows for s in row):
            raise ToolError("Unexpected Trends CSV dimensions.")
        exports[alias] = rows
    return exports


def register(tool, reads, exports):
    @tool
    def trends_explore_link(
        terms: Terms,
        gprop: Property = "youtube",
        region: Region | None = None,
        start: date | None = None,
        end: date | None = None,
        category: Annotated[int, Field(ge=0, le=99999)] = 0,
    ) -> Result:
        """Prepare a Trends chart. Use [] for discovery and empty gprop for web. Returns a link only."""
        if bool(start) != bool(end) or (start and start > end):
            raise ToolError("Supply both dates in order or neither date.")
        if any("," in term for term in terms):
            raise ToolError("Use separate terms without commas.")
        params = {
            "gprop": gprop,
            "date": f"{start} {end}" if start else "today 3-m",
            "geo": region or "",
            "cat": category,
            "q": ",".join(terms),
        }
        return {
            "url": "https://trends.google.com/trends/explore?" + urlencode(params),
            "settings": params,
            "note": "Open the chart to check filters. This link contains no measurements.",
        }

    @tool
    def trends_now(region: Region, limit: Limit = 10) -> Result:
        """Read Google Search trends from the public RSS feed. This is not YouTube Search data."""
        raw = reads.get("trends.rss", RSS, {"geo": region}, raw=True, limit=2_000_000)
        root = ElementTree.fromstring(raw, forbid_dtd=True)
        if root.tag != "rss" or root.find("channel") is None:
            raise ToolError("Unexpected Trends feed.")
        rows = [
            {
                "term": item.findtext("title"),
                "published": item.findtext("pubDate"),
                "approximate_traffic": item.findtext("{*}approx_traffic"),
            }
            for item in root.findall("channel/item")[:limit]
        ]
        return {
            "property": "Google Search",
            "region": region,
            "url": RSS + "?geo=" + region,
            "items": rows,
        }

    if exports:

        @tool
        def trends_read_export(
            alias: str, offset: Annotated[int, Field(ge=0)] = 0, limit: Limit = 30
        ) -> Result:
            """Read rows from a selected Google Trends CSV by alias. Preserve metadata and relative scales."""
            if alias not in exports:
                raise ToolError("Unknown file alias. Check fieldbook_status.")
            rows = exports[alias]
            selected = []
            size = 0
            for row in rows[offset : offset + limit]:
                size += sum(map(len, row))
                if size > 32000:
                    if not selected:
                        raise ToolError("A CSV row is too large.")
                    break
                selected.append(row)
            end = offset + len(selected)
            return {
                "alias": alias,
                "rows": selected,
                "next_offset": end if end < len(rows) else None,
                "note": "Check the property and dates in the export. Compare terms within the same chart.",
            }
