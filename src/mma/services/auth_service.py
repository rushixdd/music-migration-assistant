import re
import shlex
import sys
from urllib.parse import urlsplit

import typer
from ytmusicapi import setup

from mma.providers.youtube_music_provider import AUTH_FILE, Session, authenticated, call


def curl_headers(text: str) -> str:
    """Parse Chrome's Copy as cURL text as data. Never invoke a shell."""
    text = text.lstrip("\ufeff").strip()
    text = re.sub(r"[\\^]\r?\n", " ", text)
    if re.match(r'curl(?:\.exe)?\s+\^"', text, re.I):
        text = re.sub(r"\^(.)", r"\1", text)
    try:
        args = shlex.split(text)
        url = urlsplit(args[1])
        if (args[0].lower() not in {"curl", "curl.exe"} or
                url.scheme != "https" or url.netloc != "music.youtube.com" or
                not url.path.startswith("/youtubei/v1/")):
            raise ValueError
    except (IndexError, ValueError):
        raise typer.BadParameter("Copy a music.youtube.com /youtubei/v1/browse request as cURL (bash).") from None

    headers = {}
    options = iter(args[2:])
    for flag in options:
        if flag in ("-b", "--cookie"):
            headers["cookie"] = next(options, "")
        elif flag in ("-H", "--header"):
            name, _, value = next(options, "").partition(":")
            name = name.strip().lower()
            if name in {"authorization", "cookie", "x-goog-authuser", "x-goog-visitor-id", "x-goog-pageid"}:
                headers[name] = value.strip()
    if not all(headers.get(key) for key in ("authorization", "cookie", "x-goog-authuser")):
        raise typer.BadParameter("Missing sign-in headers. Sign in, reload Music, and copy the browse request again.")
    if any("\r" in v or "\n" in v for v in headers.values()):
        raise typer.BadParameter("Invalid multiline header.")
    return "\n".join(f"{key}: {value}" for key, value in headers.items())


class AuthService:
    def run(self, curl=False):
        if curl:
            if sys.stdin.isatty():
                raise typer.BadParameter("Pipe the copied request with Get-Clipboard -Raw | music authenticate --curl")
            credentials = call(setup, headers_raw=curl_headers(sys.stdin.read()))
        else:
            print("Copy request headers from a signed-in music.youtube.com /youtubei/v1/browse request.")
            print("Use a private terminal. Input is visible. Never share these headers.")
            credentials = call(setup)
        with Session() as session:
            authenticated(session, credentials)
        AUTH_FILE.parent.mkdir(exist_ok=True)
        temp = AUTH_FILE.with_suffix(".tmp")
        temp.write_text(credentials, encoding="utf8")
        temp.replace(AUTH_FILE)
        print("YouTube Music account verified.")
