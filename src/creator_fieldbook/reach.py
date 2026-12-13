"""Read the latest revision for one Pacific day. Keep the report in memory."""

import csv
import io
import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from mcp.server.fastmcp.exceptions import ToolError

from .common import REPORTING

REACH = "channel_reach_basic_a1"
COLUMNS = (
    "date",
    "channel_id",
    "video_id",
    "video_thumbnail_impressions",
    "video_thumbnail_impressions_ctr",
)


def pages(reads, headers, url, field, params):
    token = None
    for _ in range(5):
        doc = reads.get(
            "jobs.list" if field == "jobs" else "jobs.reports.list",
            url,
            {**params, "pageSize": 100, "pageToken": token},
            headers,
        )
        yield from doc.get(field, [])
        token = doc.get("nextPageToken")
        if not token:
            return
    raise ToolError("Too many report pages. Check jobs in the Reporting API.")


def reach_job(reads, headers):
    for job in pages(reads, headers, REPORTING + "/jobs", "jobs", {}):
        if job["reportTypeId"] == REACH and not job.get("expireTime"):
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", job["id"]):
                raise ToolError("Invalid reporting job ID.")
            return job["id"]
    return None


def read_reach(reads, profile, day, video_id, limit, offset):
    headers = profile.verified_headers(reads)
    job = reach_job(reads, headers)
    if not job:
        return {
            "status": "setup_required",
            "note": "No daily reach report is scheduled for this channel. Fieldbook only reads existing reports.",
        }
    start = datetime.combine(day, time.min, ZoneInfo("America/Los_Angeles"))
    end = start + timedelta(days=1)
    params = {
        "startTimeAtOrAfter": start.astimezone(UTC).isoformat(),
        "startTimeBefore": end.astimezone(UTC).isoformat(),
    }
    reports = pages(reads, headers, f"{REPORTING}/jobs/{job}/reports", "reports", params)
    report = max(reports, key=lambda r: datetime.fromisoformat(r["createTime"]), default=None)
    if not report:
        return {
            "status": "pending_or_unavailable",
            "note": "New reports can take 48 hours. Older reports can expire.",
        }
    url = report["downloadUrl"]
    if (
        not re.fullmatch(
            r"https://youtubereporting\.googleapis\.com/v1/media/[a-zA-Z0-9._~%/=-]+", url
        )
        or ".." in url
    ):
        raise ToolError("Unexpected report download URL.")
    raw = reads.get("media.download", url, headers=headers, raw=True, limit=32_000_000)
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if not set(COLUMNS).issubset(reader.fieldnames or []):
        raise ToolError("Unrecognized reach report.")
    rows = []
    count = 0
    for row in reader:
        if row["channel_id"] != profile.channel or row["date"].replace("-", "") != day.strftime(
            "%Y%m%d"
        ):
            raise ToolError("Reach report does not match the selected channel and day.")
        if video_id and row["video_id"] != video_id:
            continue
        if offset <= count < offset + limit:
            rows.append({col: row[col] for col in COLUMNS})
        count += 1
    return {
        "status": "available",
        "generated_at": report["createTime"],
        "rows": rows,
        "next_offset": offset + limit if count > offset + limit else None,
    }
