from unittest.mock import Mock

import httpx
import pytest
from conftest import CHANNEL, DATES, MINE, VIDEO
from mcp.server.fastmcp.exceptions import ToolError

from creator_fieldbook.auth import SCOPES
from creator_fieldbook.cli import setup_reach
from creator_fieldbook.reach import COLUMNS, REACH

JOBS = {"jobs": [{"id": "abc", "reportTypeId": REACH}]}
REPORT = {
    "downloadUrl": "https://youtubereporting.googleapis.com/v1/media/123",
    "createTime": "2026-03-11T00:00:00Z",
}


@pytest.mark.parametrize(
    ("report", "dimension", "kwargs"),
    [
        ("channel_overview", "day", {"period": "day"}),
        ("video_performance", None, {"video_id": VIDEO}),
        ("content_types", "creatorContentType", {}),
        ("traffic_sources", "insightTrafficSourceType", {}),
        ("search_terms", "insightTrafficSourceDetail", {"video_id": VIDEO}),
        ("retention", "elapsedVideoTimeRatio", {"video_id": VIDEO}),
        ("audience", "ageGroup,gender", {}),
    ],
)
def test_fixed_queries(fieldbook, report, dimension, kwargs):
    result = fieldbook.call(
        "studio_" + report,
        MINE,
        {"columnHeaders": [{"name": "views"}], "rows": [[2]]},
        **DATES,
        **kwargs,
    )
    assert result["rows"] == [{"views": 2}]
    request = fieldbook.calls[-1]
    q = request.url.params
    assert request.url.host == "youtubeanalytics.googleapis.com"
    assert q["ids"] == "channel==MINE" and q.get("dimensions") == dimension
    assert "revenue" not in q["metrics"].lower()
    if report == "search_terms":
        assert q["filters"] == f"video=={VIDEO};insightTrafficSourceType==YT_SEARCH"
        assert q["sort"] == "-views" and q["maxResults"] == "25"


def test_mismatch_stops_before_analytics(fieldbook):
    with pytest.raises(ToolError, match="mismatch"):
        fieldbook.call("studio_channel_overview", {"items": [{"id": "UC" + "2" * 22}]}, **DATES)
    assert len(fieldbook.calls) == 1


def test_broad_grant_is_rejected(fieldbook):
    fieldbook.profile.creds.granted_scopes = SCOPES + ["https://www.googleapis.com/auth/youtube"]
    with pytest.raises(ToolError, match="Unexpected OAuth"):
        fieldbook.call("studio_channel_overview", **DATES)
    assert not fieldbook.calls


def test_reach_missing_and_pending(fieldbook):
    assert (
        fieldbook.call("studio_reach", MINE, {}, day=DATES["start"])["status"] == "setup_required"
    )
    out = fieldbook.call("studio_reach", MINE, JOBS, {}, day=DATES["start"])
    assert out["status"] == "pending_or_unavailable"
    assert fieldbook.call("fieldbook_status")["last_reach"]["day"] == DATES["start"]


def test_reach_uses_latest_revision_and_pacific_day(fieldbook):
    old = dict(REPORT, createTime="2026-03-10T01:00:00Z", downloadUrl="https://example.com")
    content = ",".join(COLUMNS) + f"\n20260308,{CHANNEL},{VIDEO},123,0.04\n"
    out = fieldbook.call(
        "studio_reach",
        MINE,
        JOBS,
        {"reports": [old], "nextPageToken": "next"},
        {"reports": [REPORT]},
        httpx.Response(200, text=content),
        day="2026-03-08",
    )
    assert out["rows"][0]["video_thumbnail_impressions"] == "123"
    q = fieldbook.calls[-2].url.params
    assert q["startTimeAtOrAfter"] == "2026-03-08T08:00:00+00:00"
    assert q["startTimeBefore"] == "2026-03-09T07:00:00+00:00"
    assert q["pageToken"] == "next"


def test_no_token_sent_to_bad_report_host(fieldbook):
    bad = dict(REPORT, downloadUrl="https://example.com/v1/media/file")
    with pytest.raises(ToolError, match="Unexpected report"):
        fieldbook.call("studio_reach", MINE, JOBS, {"reports": [bad]}, day=DATES["start"])
    assert len(fieldbook.calls) == 3


def test_channel_is_checked_in_csv(fieldbook):
    content = ",".join(COLUMNS) + f"\n20260301,wrong,{VIDEO},123,0.04\n"
    with pytest.raises(ToolError, match="does not match"):
        fieldbook.call(
            "studio_reach",
            MINE,
            JOBS,
            {"reports": [REPORT]},
            httpx.Response(200, text=content),
            day=DATES["start"],
        )


def test_only_explicit_cli_can_schedule_new_job(fieldbook, monkeypatch):
    post = Mock(return_value=httpx.Response(200))
    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr("builtins.input", lambda _: "n")
    fieldbook.pending.extend([MINE, JOBS, MINE, {}])
    setup_reach(fieldbook.profile, fieldbook.reads)
    setup_reach(fieldbook.profile, fieldbook.reads)
    post.assert_not_called()
    monkeypatch.setattr("builtins.input", lambda _: "y")
    fieldbook.pending.extend([MINE, {}])
    setup_reach(fieldbook.profile, fieldbook.reads)
    post.assert_called_once()
    assert post.call_args.kwargs["json"]["reportTypeId"] == REACH
