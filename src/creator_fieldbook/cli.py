"""Local configuration commands are never exposed to MCP."""

import argparse
import logging
import re
import sys
from pathlib import Path

from mcp.server.fastmcp.exceptions import ToolError

from .auth import Profile, disconnect, login
from .common import Reads
from .server import create_server
from .setup import configured_client, public_key, setup
from .trends import read_exports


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
    serve.add_argument(
        "--youtube", action="store_true", help="Use YOUTUBE_API_KEY or the saved YouTube key."
    )
    serve.add_argument(
        "--profile",
        type=alias,
        action="append",
        default=[],
        help="Enable Studio for a saved profile. Repeat for each channel.",
    )
    serve.add_argument(
        "--trends-file", action="append", type=export_file, default=[], metavar="ALIAS=PATH"
    )
    commands.add_parser("setup", help="Check public YouTube access and add Studio channels.")
    signin = commands.add_parser("login", help="Sign in to one Studio channel.")
    signin.add_argument(
        "profile", type=alias, nargs="?", help="Defaults to the handle or channel ID."
    )
    signin.add_argument(
        "--client", type=Path, help="Use this desktop JSON file for this login only."
    )
    remove = commands.add_parser("disconnect", help="Revoke access and remove the saved profile.")
    remove.add_argument("profile", type=alias)

    args = parser.parse_args(sys.argv[1:] or ["serve"])
    reads = Reads()
    if args.action == "setup":
        setup(reads)
    elif args.action == "login":
        path = configured_client(args.client)
        if not path:
            raise ToolError("No valid desktop client JSON. Run creator-fieldbook setup first.")
        login(args.profile, path, reads)
    elif args.action == "disconnect":
        if input("Revoke this Google grant? Other profiles can lose access. [y/N] ").lower() == "y":
            disconnect(args.profile)
    else:
        key = public_key() if args.youtube else None
        if args.youtube and not key:
            print(
                "No public API key. Run creator-fieldbook setup to enable YouTube.", file=sys.stderr
            )
        profiles = [Profile.load(name) for name in args.profile]
        server = create_server(
            key=key, profiles=profiles, exports=read_exports(args.trends_file), reads=reads
        )
        server.run(transport="stdio")


def main():
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        run()
    except ToolError as err:
        sys.exit(str(err))
    except (EOFError, KeyboardInterrupt):
        sys.exit("Cancelled.")
    except Exception:
        sys.exit("Operation failed. Check input files, system keyring, sign-in and network access.")
