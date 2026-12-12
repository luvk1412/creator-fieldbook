"""Local configuration commands are never exposed to MCP."""

import argparse
import logging
import os
import re
import sys
from pathlib import Path

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from .auth import Profile, disconnect, login
from .common import REPORTING, Reads
from .reach import REACH, reach_job
from .server import create_server
from .trends import read_exports


def setup_reach(profile, reads):
    headers = profile.verified_headers(reads)
    if reach_job(reads, headers):
        print("A basic reach job already exists.")
        return
    print("This schedules a daily reach report for channel " + profile.channel + ".")
    if input("Create this schedule? [y/N] ").lower() != "y":
        return
    response = httpx.post(
        REPORTING + "/jobs",
        headers=headers,
        json={"reportTypeId": REACH, "name": "Creator Fieldbook daily reach"},
        trust_env=False,
        timeout=20,
    )
    if not response.is_success:
        raise ToolError("Cannot confirm job creation. Check YouTube Reporting API access.")
    print("Job created. The first report can take 48 hours.")


def alias(value):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", value):
        raise argparse.ArgumentTypeError("Use letters, digits, hyphens and underscores only.")
    return value


def export_file(value):
    name, sep, path = value.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError("Use ALIAS=PATH.")
    return alias(name), Path(path).expanduser()


def run():
    parser = argparse.ArgumentParser(description="Local read-only creator research tools.")
    commands = parser.add_subparsers(dest="action")
    serve = commands.add_parser("serve", help="Start the local stdio MCP server.")
    serve.add_argument("--youtube", action="store_true", help="Use the restricted YOUTUBE_API_KEY.")
    serve.add_argument("--profile", type=alias, help="Enable Studio for this saved profile.")
    serve.add_argument(
        "--trends-file", action="append", type=export_file, default=[], metavar="ALIAS=PATH"
    )
    for name, help_text in [
        ("login", "Connect a channel with desktop OAuth."),
        ("disconnect", "Revoke access and remove the saved profile."),
        ("setup-reach", "Optionally schedule daily thumbnail reach reports."),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("profile", type=alias)
        if name == "login":
            command.add_argument("--client", type=Path, required=True)

    args = parser.parse_args(sys.argv[1:] or ["serve"])
    reads = Reads()
    if args.action == "login":
        login(args.profile, args.client, reads)
    elif args.action == "disconnect":
        if input("Revoke this Google grant? Other profiles can lose access. [y/N] ").lower() == "y":
            disconnect(args.profile)
    elif args.action == "setup-reach":
        setup_reach(Profile.load(args.profile), reads)
    else:
        key = os.getenv("YOUTUBE_API_KEY", "").strip() if args.youtube else None
        if args.youtube and not key:
            print("No YOUTUBE_API_KEY. Public YouTube tools are disabled.", file=sys.stderr)
        profile = Profile.load(args.profile) if args.profile else None
        server = create_server(
            key=key, profile=profile, exports=read_exports(args.trends_file), reads=reads
        )
        server.run(transport="stdio")


def main():
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        run()
    except ToolError as err:
        sys.exit(str(err))
    except Exception:
        sys.exit("Operation failed. Check input files, system keyring, sign-in and network access.")
