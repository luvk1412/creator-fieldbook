"""Fixed, non-monetary YouTube Analytics reports."""

from datetime import date
from typing import Literal

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from .common import ANALYTICS, Limit, Result, Video
from .reach import read_reach

TRAFFIC = "views,estimatedMinutesWatched"
ACTIVITY = TRAFFIC + ",averageViewDuration,averageViewPercentage,likes,comments,shares"
PERFORMANCE = ACTIVITY + ",subscribersGained,subscribersLost"


def register(tool, reads, profiles):
    # Only profiles enabled at startup can receive a report request.
    choices = {}
    for profile in profiles:
        for key in dict.fromkeys((profile.name, profile.channel)):
            if key in choices:
                raise ToolError("Use unique profile names and channel IDs. Check --profile.")
            choices[key] = profile

    channel_arg = Field(
        default=profiles[0].name if len(profiles) == 1 else ...,
        description="Use a profile name or channel ID from studio_list_channels.",
        json_schema_extra={"enum": list(choices)},
    )

    def select(channel):
        if channel not in choices:
            names = ", ".join(p.name for p in profiles)
            raise ToolError(f"Unknown Studio channel. Choose one of {names}.")
        return choices[channel]

    def query(channel, start, end, metrics, dimensions=None, video_id=None, *, search=False):
        profile = select(channel)
        if start > end:
            raise ToolError("Start must be on or before end.")
        filters = [f"video=={video_id}"] if video_id else []
        params = dict(
            ids="channel==MINE",
            startDate=start,
            endDate=end,
            metrics=metrics,
            dimensions=dimensions,
        )
        if search:
            filters.append("insightTrafficSourceType==YT_SEARCH")
            params.update(maxResults=25, sort="-views")
        if filters:
            params["filters"] = ";".join(filters)
        headers = profile.verified_headers(reads)
        doc = reads.get("reports.query", ANALYTICS, params, headers)
        keys = [header["name"] for header in doc.get("columnHeaders", [])]
        rows = [dict(zip(keys, row, strict=True)) for row in doc.get("rows", [])]
        return {
            "profile": profile.name,
            "channel_id": profile.channel,
            "requested": params,
            "rows": rows,
            "note": "Dates use Pacific time. Recent or private data can be unavailable. Missing rows are not zero.",
        }

    @tool
    def studio_channel_overview(
        start: date,
        end: date,
        period: Literal["total", "day"] = "total",
        channel: str = channel_arg,
    ) -> Result:
        """Read the selected channel's totals or daily performance. Dates include both days."""
        if period == "day" and (end - start).days >= 366:
            raise ToolError("Request up to 366 days for daily performance.")
        return query(channel, start, end, PERFORMANCE, None if period == "total" else "day")

    @tool
    def studio_video_performance(
        video_id: Video, start: date, end: date, channel: str = channel_arg
    ) -> Result:
        """Get views, watch time, engagement and subscriber metrics for one video."""
        return query(channel, start, end, PERFORMANCE, video_id=video_id)

    @tool
    def studio_content_types(start: date, end: date, channel: str = channel_arg) -> Result:
        """Compare Shorts, live streams and other content types reported by YouTube."""
        return query(channel, start, end, ACTIVITY, "creatorContentType")

    @tool
    def studio_traffic_sources(
        start: date, end: date, video_id: Video | None = None, channel: str = channel_arg
    ) -> Result:
        """Get views and watch time by traffic source for the channel or one video."""
        return query(channel, start, end, TRAFFIC, "insightTrafficSourceType", video_id)

    @tool
    def studio_search_terms(
        start: date, end: date, video_id: Video | None = None, channel: str = channel_arg
    ) -> Result:
        """Get up to 25 YouTube search terms that led to views. This is not global search volume."""
        return query(
            channel, start, end, TRAFFIC, "insightTrafficSourceDetail", video_id, search=True
        )

    @tool
    def studio_retention(
        video_id: Video, start: date, end: date, channel: str = channel_arg
    ) -> Result:
        """Get audience retention by elapsed fraction of a video's duration."""
        return query(
            channel,
            start,
            end,
            "audienceWatchRatio,relativeRetentionPerformance",
            "elapsedVideoTimeRatio",
            video_id,
        )

    @tool
    def studio_audience(
        start: date, end: date, video_id: Video | None = None, channel: str = channel_arg
    ) -> Result:
        """Get available age group and gender percentages. YouTube may withhold small samples."""
        return query(channel, start, end, "viewerPercentage", "ageGroup,gender", video_id)

    @tool
    def studio_reach(
        day: date,
        video_id: Video | None = None,
        limit: Limit = 20,
        offset: int = 0,
        channel: str = channel_arg,
    ) -> Result:
        """Read thumbnail impressions and CTR from a daily reach report, by Pacific date. Never schedules jobs."""
        if offset < 0:
            raise ToolError("Offset cannot be negative.")
        profile = select(channel)
        result = read_reach(reads, profile, day, video_id, limit, offset)
        context = {"profile": profile.name, "channel_id": profile.channel, "day": day.isoformat()}
        reads.last_reach = {**context, "status": result["status"]}
        return {**context, **result}
