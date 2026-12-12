"""Public data only. No Studio credentials are available to this module."""

import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from .common import DATA, Limit, Page, Query, Region, Result, Video, now

Channel = Annotated[str, Field(pattern=r"^UC[A-Za-z0-9_-]{22}$")]
Playlist = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{10,100}$")]
Language = Annotated[str, Field(pattern=r"^([a-z]{2}|zh-Hans|zh-Hant)$")]
Mode = Literal["summary", "full", "counts"]
VIDEO_FIELDS = "id,status/privacyStatus,statistics(viewCount,likeCount,commentCount)"
SUMMARY = (
    "snippet(title,publishedAt,channelId,channelTitle,liveBroadcastContent,"
    "defaultAudioLanguage,thumbnails),contentDetails/duration,liveStreamingDetails"
)
SEARCH_NOTE = (
    "Region controls availability. Language is a preference. Counts are worldwide. "
    "Search results may be incomplete. View order does not measure recent growth."
)


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observed_at: AwareDatetime
    views: Annotated[dict[Video, Annotated[int, Field(ge=0, strict=True)]], Field(max_length=100)]


def page(limit, token):
    return {"maxResults": limit, "pageToken": token}


def paged(doc, items):
    return {"items": items, "next_page": doc.get("nextPageToken")}


def video_item(item, mode):
    stats = item.get("statistics", {})
    result = {"id": item["id"], "url": "https://www.youtube.com/watch?v=" + item["id"]}
    for key in ("viewCount", "likeCount", "commentCount"):
        result[key] = int(stats[key]) if key in stats else None
    if mode != "counts":
        snippet = item["snippet"]
        for key in (
            "title",
            "publishedAt",
            "channelId",
            "channelTitle",
            "defaultAudioLanguage",
            "liveBroadcastContent",
        ):
            result[key] = snippet.get(key)
        result["duration"] = item.get("contentDetails", {}).get("duration")
        result["thumbnails"] = snippet.get("thumbnails", {})
        if item.get("liveStreamingDetails"):
            result["live"] = item["liveStreamingDetails"]
        if mode == "full":
            result["description"] = snippet.get("description")
    return result


def register(tool, reads, key):
    def get(resource, **params):
        return reads.get(resource + ".list", f"{DATA}/{resource}", params, {"X-Goog-Api-Key": key})

    def videos(ids, mode="summary"):
        ids = list(dict.fromkeys(ids))
        fields = VIDEO_FIELDS
        parts = "statistics,status"
        if mode != "counts":
            parts += ",snippet,contentDetails,liveStreamingDetails"
            fields += "," + SUMMARY
        if mode == "full":
            fields = fields.replace("snippet(title", "snippet(description,title")
        found = {}
        remaining = []
        for start in range(0, len(ids), 50):
            doc = get(
                "videos",
                id=",".join(ids[start : start + 50]),
                part=parts,
                fields=f"items({fields})",
            )
            for item in doc.get("items", []):
                if item.get("status", {}).get("privacyStatus") == "public":
                    found[item["id"]] = item
        # Keep descriptions intact. A continuation uses IDs, never a raw API response.
        items = []
        used = 0
        for index, vid in enumerate(ids):
            if vid not in found:
                continue
            row = video_item(found[vid], mode)
            used += len(row.get("description") or "")
            if used > 32000:
                remaining = ids[index:]
                break
            items.append(row)
        return {
            "items": items,
            "unavailable_ids": [i for i in ids if i not in found],
            "remaining_ids": remaining,
            "recent_growth": "unknown from one observation",
        }

    @tool
    def youtube_get_videos(
        video_ids: Annotated[list[Video], Field(min_length=1, max_length=100)],
        mode: Mode = "full",
        previous: Snapshot | None = None,
    ) -> Result:
        """Read public videos. Use counts twice, passing the first snapshot as previous. Request remaining_ids separately."""
        if previous:
            age = datetime.now(UTC).replace(microsecond=0) - previous.observed_at
            if mode != "counts" or not timedelta(0) < age <= timedelta(days=30):
                raise ToolError("Use counts with an earlier snapshot from the last 30 days.")
        result = videos(video_ids, mode)
        if mode == "counts":
            at = now()
            views = {r["id"]: r["viewCount"] for r in result["items"] if r["viewCount"] is not None}
            result["snapshot"] = {"observed_at": at, "views": views}
            if previous:
                result["recent_growth"] = {
                    "note": "Net change from caller-supplied counts. Corrections can reduce totals. Missing matches are unknown.",
                    "from": previous.observed_at.isoformat(),
                    "to": at,
                    "elapsed_seconds": (
                        datetime.fromisoformat(at) - previous.observed_at
                    ).total_seconds(),
                    "net_views": {
                        vid: count - previous.views[vid]
                        for vid, count in views.items()
                        if vid in previous.views
                    },
                }
        return result

    @tool
    def youtube_search_videos(
        query: Query,
        start: date | None = None,
        end: date | None = None,
        language: Language | None = None,
        region: Region | None = None,
        order: Literal["relevance", "date", "viewCount"] = "relevance",
        limit: Limit = 10,
        page_token: Page | None = None,
    ) -> Result:
        """Search public videos. Dates include both days in UTC. Use two-letter codes such as hi and AE."""
        if end == date.max or (start and end and start > end):
            raise ToolError("Invalid date range.")
        params = dict(
            q=query,
            type="video",
            part="snippet",
            order=order,
            relevanceLanguage=language,
            regionCode=region,
            publishedAfter=f"{start}T00:00:00Z" if start else None,
            publishedBefore=f"{end + timedelta(days=1)}T00:00:00Z" if end else None,
        )
        doc = get(
            "search", **params, **page(limit, page_token), fields="nextPageToken,items(id/videoId)"
        )
        result = videos([row["id"]["videoId"] for row in doc.get("items", [])])
        return {
            **result,
            "next_page": doc.get("nextPageToken"),
            "filters": params,
            "note": SEARCH_NOTE,
        }

    def channels(**filters):
        doc = get(
            "channels",
            part="snippet,statistics,contentDetails",
            maxResults=50,
            fields="items(id,snippet(title,customUrl,publishedAt),statistics,contentDetails/relatedPlaylists/uploads)",
            **filters,
        )
        return [
            {
                "id": c["id"],
                "url": "https://www.youtube.com/channel/" + c["id"],
                **c["snippet"],
                "statistics": c.get("statistics", {}),
                "uploads": c.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads"),
            }
            for c in doc.get("items", [])
        ]

    def channel_lookup(value):
        if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", value):
            return channels(id=value)
        if re.fullmatch(r"@[^\s/@?#,]{1,100}", value):
            return channels(forHandle=value)
        raise ToolError("Supply a channel ID or an @handle.")

    @tool
    def youtube_get_channels(channel: str | list[Channel]) -> Result:
        """Resolve one @handle, one channel ID or up to 50 channel IDs. Subscriber totals can be rounded."""
        if isinstance(channel, list):
            if not 1 <= len(channel) <= 50:
                raise ToolError("Supply 1 to 50 channel IDs.")
            rows = channels(id=",".join(dict.fromkeys(channel)))
        else:
            rows = channel_lookup(channel)
        return {"items": rows, "note": "Public subscriber counts can be rounded or hidden."}

    @tool
    def youtube_search_channels(
        query: Query,
        language: Language | None = None,
        region: Region | None = None,
        limit: Limit = 10,
        page_token: Page | None = None,
    ) -> Result:
        """Find public channels by topic, preferred language and region."""
        doc = get(
            "search",
            part="snippet",
            type="channel",
            q=query,
            relevanceLanguage=language,
            regionCode=region,
            fields="nextPageToken,items(id/channelId)",
            **page(limit, page_token),
        )
        ids = [item["id"]["channelId"] for item in doc.get("items", [])]
        rows = {r["id"]: r for r in channels(id=",".join(ids))} if ids else {}
        return paged(doc, [rows[i] for i in ids if i in rows])

    def playlist_items(playlist_id, limit, token):
        doc = get(
            "playlistItems",
            part="contentDetails",
            playlistId=playlist_id,
            **page(limit, token),
            fields="nextPageToken,items(contentDetails/videoId)",
        )
        result = videos([r["contentDetails"]["videoId"] for r in doc.get("items", [])])
        return {**result, "next_page": doc.get("nextPageToken")}

    @tool
    def youtube_list_uploads(
        channel: str, limit: Limit = 10, page_token: Page | None = None
    ) -> Result:
        """Read recent public uploads by channel ID or @handle, in uploads playlist order."""
        matches = channel_lookup(channel)
        if not matches or not matches[0]["uploads"]:
            raise ToolError("No uploads playlist is available.")
        return playlist_items(matches[0]["uploads"], limit, page_token)

    def public_playlists(**params):
        doc = get(
            "playlists",
            part="snippet,status,contentDetails",
            fields="nextPageToken,items(id,snippet/title,status/privacyStatus,contentDetails/itemCount)",
            **params,
        )
        rows = [
            {
                "id": p["id"],
                "url": "https://www.youtube.com/playlist?list=" + p["id"],
                "title": p["snippet"]["title"],
                "size": p["contentDetails"]["itemCount"],
            }
            for p in doc.get("items", [])
            if p.get("status", {}).get("privacyStatus") == "public"
        ]
        return paged(doc, rows)

    @tool
    def youtube_list_playlists(
        channel_id: Channel, limit: Limit = 10, page_token: Page | None = None
    ) -> Result:
        """List public playlists for a channel ID."""
        return public_playlists(channelId=channel_id, **page(limit, page_token))

    @tool
    def youtube_list_playlist_videos(
        playlist_id: Playlist, limit: Limit = 10, page_token: Page | None = None
    ) -> Result:
        """Read public videos in a public playlist."""
        if not public_playlists(id=playlist_id)["items"]:
            raise ToolError("Public playlist unavailable.")
        return playlist_items(playlist_id, limit, page_token)

    def comment_row(c, video_id):
        return {
            "id": c["id"],
            "text": c["snippet"]["textDisplay"],
            "date": c["snippet"]["publishedAt"],
            "url": f"https://www.youtube.com/watch?v={video_id}&lc={c['id']}",
        }

    @tool
    def youtube_sample_comments(
        video_id: Video,
        order: Literal["time", "relevance"] = "relevance",
        limit: Limit = 20,
        page_token: Page | None = None,
    ) -> Result:
        """Sample published top-level comments for viewer questions. Author fields are omitted."""
        if not videos([video_id], "counts")["items"]:
            raise ToolError("Public video unavailable.")
        doc = get(
            "commentThreads",
            videoId=video_id,
            order=order,
            part="snippet",
            textFormat="plainText",
            **page(limit, page_token),
            fields="nextPageToken,items(id,snippet(videoId,totalReplyCount,"
            "topLevelComment(id,snippet(textDisplay,publishedAt))))",
        )
        rows = []
        for thread in doc.get("items", []):
            snippet = thread["snippet"]
            if snippet.get("videoId") != video_id:
                raise ToolError("The thread does not match this video.")
            row = comment_row(snippet["topLevelComment"], video_id)
            rows.append(
                {**row, "thread_id": thread["id"], "replies": snippet.get("totalReplyCount")}
            )
        return {**paged(doc, rows), "sample_size": len(rows), "order": order, "video_id": video_id}

    @tool
    def youtube_list_replies(
        video_id: Video,
        thread_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,200}$")],
        limit: Limit = 20,
        page_token: Page | None = None,
    ) -> Result:
        """Read replies with a thread_id from youtube_sample_comments. Check next_page for more."""
        if not videos([video_id], "counts")["items"]:
            raise ToolError("Public video unavailable.")
        # comments.list omits the video ID. Bind the parent to the public video first.
        threads = get(
            "commentThreads",
            id=thread_id,
            part="snippet",
            fields="items(snippet(videoId,topLevelComment/id))",
        ).get("items", [])
        if not threads or threads[0]["snippet"].get("videoId") != video_id:
            raise ToolError("The thread does not match this video.")
        parent = threads[0]["snippet"]["topLevelComment"]["id"]
        doc = get(
            "comments",
            part="snippet",
            textFormat="plainText",
            parentId=parent,
            fields="nextPageToken,items(id,snippet(parentId,textDisplay,publishedAt))",
            **page(limit, page_token),
        )
        rows = []
        for reply in doc.get("items", []):
            if reply["snippet"].get("parentId") != parent:
                raise ToolError("The reply does not match this thread.")
            rows.append(comment_row(reply, video_id))
        return {
            **paged(doc, rows),
            "sample_size": len(rows),
            "video_id": video_id,
            "thread_id": thread_id,
        }
