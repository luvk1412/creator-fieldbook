"""Interactive configuration. The MCP server cannot call the prompts."""

import getpass
import os
import warnings
from pathlib import Path

from mcp.server.fastmcp.exceptions import ToolError

from . import auth
from .common import DATA, RequestRejected

PUBLIC_KEY = ("creator-fieldbook-youtube", "api-key")
CLIENT_PATH = ("creator-fieldbook-config", "desktop-client-path")


def confirm(question):
    while True:
        answer = input(question + " [y/N] ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("Enter y or n.")


def saved_value(entry):
    try:
        store = auth.system_keyring()
    except ToolError:
        # Machines without a supported store can still use an environment key.
        return None
    return store.get_password(*entry)


def saved_key():
    return (saved_value(PUBLIC_KEY) or "").strip()


def public_key():
    return os.getenv("YOUTUBE_API_KEY", "").strip() or saved_key()


def key_is_valid(key, reads):
    if not key.isascii() or not key.isprintable() or " " in key:
        return False
    try:
        doc = reads.get(
            "i18nRegions.list",
            DATA + "/i18nRegions",
            {"part": "id", "fields": "items/id"},
            {"X-Goog-Api-Key": key},
        )
    except RequestRejected:
        return False
    if not doc.get("items"):
        raise ToolError("No region IDs returned. Could not verify the YouTube key.")
    return True


def read_key():
    # getpass can fall back to visible input if the terminal cannot disable echo.
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass("YouTube Data API key (hidden, Enter to skip): ").strip()
        except getpass.GetPassWarning:
            raise ToolError("Use an interactive terminal to enter the API key.") from None


def setup_public(reads):
    env = os.getenv("YOUTUBE_API_KEY", "").strip()
    if env and key_is_valid(env, reads):
        return
    if env:
        print("Google rejected YOUTUBE_API_KEY. Unset it before using a saved key.")
    saved = saved_key()
    if saved and saved != env and key_is_valid(saved, reads):
        return
    if saved:
        print("The stored key cannot access YouTube Data API v3.")
    if not confirm("Enable public YouTube research?"):
        return
    store = auth.system_keyring()
    while key := read_key():
        if key_is_valid(key, reads):
            store.set_password(*PUBLIC_KEY, key)
            print("Key verified and saved. Add --youtube to the server arguments.")
            return
        print("Key rejected. Check the key, API access and restrictions. Try again.")


def valid_client(path):
    try:
        auth.desktop_client(path)
        return True
    except ToolError:
        return False


def configured_client(override=None):
    if override is not None:
        path = override.expanduser()
        return path if valid_client(path) else None
    path = Path.home() / ".config" / "fieldbook" / "client.json"
    if valid_client(path):
        return path
    saved = saved_value(CLIENT_PATH)
    if saved and valid_client(Path(saved)):
        return Path(saved)
    return None


def setup_client():
    current = configured_client()
    if current:
        return current
    while True:
        value = input("Google desktop client JSON path (Enter to finish without Studio): ").strip()
        if not value:
            return None
        if os.name == "posix":
            value = value.replace(r"\ ", " ")
        try:
            path = Path(value.strip('"').strip("'")).expanduser().resolve()
        except (OSError, RuntimeError, ValueError):
            print("Cannot open that path. Try again.")
            continue
        if valid_client(path):
            auth.system_keyring().set_password(*CLIENT_PATH, str(path))
            return path
        print("Choose a valid Google desktop OAuth client JSON file.")


def setup(reads):
    try:
        setup_public(reads)
    except ToolError as error:
        print(f"Public key unchanged. {error}")
    path = setup_client()
    if path:
        added = set()
        while confirm("Add a YouTube channel? Choose no to finish."):
            try:
                profile = auth.login(None, path, reads, added=added)
                if profile:
                    added.add(profile.channel)
            except ToolError as error:
                print(error)
    print("Setup finished.")
