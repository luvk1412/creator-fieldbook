"""Fixed, non-monetary YouTube Analytics reports."""

from datetime import date
from typing import Literal

from mcp.server.fastmcp.exceptions import ToolError

from .common import ANALYTICS, Limit, Result, Video
from .reach import read_reach

TRAFFIC = "views,estimatedMinutesWatched"
ACTIVITY = TRAFFIC + ",averageViewDuration,averageViewPercentage,likes,comments,shares"
PERFORMANCE = ACTIVITY + ",subscribersGained,subscribersLost"


def register(tool, reads, profile):
    def query(start, end, metrics, dimensions=None, video_id=None, *, search=False):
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
            "channel_id": profile.channel,
            "requested": params,
            "rows": rows,
            "note": "Dates use Pacific time. Recent or private data can be unavailable. Missing rows are not zero.",
        }

    @tool
    def studio_channel_overview(
        start: date, end: date, period: Literal["total", "day"] = "total"
    ) -> Result:
        """Read the selected channel's totals or daily performance. Dates include both days."""
        if period == "day" and (end - start).days >= 366:
            raise ToolError("Request up to 366 days for daily performance.")
        return query(start, end, PERFORMANCE, None if period == "total" else "day")

    @tool
    def studio_video_performance(video_id: Video, start: date, end: date) -> Result:
        """Get views, watch time, engagement and subscriber metrics for one video."""
        return query(start, end, PERFORMANCE, video_id=video_id)

    @tool
    def studio_content_types(start: date, end: date) -> Result:
        """Compare Shorts, live streams and other content types reported by YouTube."""
        return query(start, end, ACTIVITY, "creatorContentType")

    @tool
    def studio_traffic_sources(start: date, end: date, video_id: Video | None = None) -> Result:
        """Get views and watch time by traffic source for the channel or one video."""
        return query(start, end, TRAFFIC, "insightTrafficSourceType", video_id)

    @tool
    def studio_search_terms(start: date, end: date, video_id: Video | None = None) -> Result:
        """Get up to 25 YouTube search terms that led to views. This is not global search volume."""
        return query(start, end, TRAFFIC, "insightTrafficSourceDetail", video_id, search=True)

    @tool
    def studio_retention(video_id: Video, start: date, end: date) -> Result:
        """Get audience retention by elapsed fraction of a video's duration."""
        return query(
            start,
            end,
            "audienceWatchRatio,relativeRetentionPerformance",
            "elapsedVideoTimeRatio",
            video_id,
        )

    @tool
    def studio_audience(start: date, end: date, video_id: Video | None = None) -> Result:
        """Get available age group and gender percentages. YouTube may withhold small samples."""
        return query(start, end, "viewerPercentage", "ageGroup,gender", video_id)

    @tool
    def studio_reach(
        day: date, video_id: Video | None = None, limit: Limit = 20, offset: int = 0
    ) -> Result:
        """Read thumbnail impressions and CTR from a daily reach report, by Pacific date. Never schedules jobs."""
        if offset < 0:
            raise ToolError("Offset cannot be negative.")
        result = read_reach(reads, profile, day, video_id, limit, offset)
        reads.last_reach = {"day": day.isoformat(), "status": result["status"]}
        return {"channel_id": profile.channel, "day": day.isoformat(), **result}
