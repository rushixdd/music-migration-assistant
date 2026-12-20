import re
from urllib.parse import parse_qs, urlsplit

from functools import lru_cache
from pathlib import Path
from time import sleep

import requests
from ytmusicapi import YTMusic

AUTH_FILE = Path("config/headers_auth.json")


class ServiceError(RuntimeError):
    pass


class RateLimit(ServiceError):
    pass


class Session(requests.Session):
    def request(self, *args, **kwargs):
        kwargs.setdefault("timeout", (5, 25))
        headers = kwargs.get("headers")
        if headers and "json" in kwargs:
            # Browser exports include stale client state and a gzip declaration,
            # but requests serializes this payload as uncompressed JSON.
            allowed = {"authorization", "cookie", "x-goog-authuser", "origin",
                       "x-origin", "content-type", "user-agent", "x-goog-visitor-id",
                       "accept", "accept-encoding", "x-goog-pageid"}
            kwargs["headers"] = {k: v for k, v in headers.items() if k.lower() in allowed}
        response = super().request(*args, **kwargs)
        response.raise_for_status()
        return response


def call(operation, *args, read=False, **kwargs):
    # Never repeat a write whose outcome may be unknown.
    for attempt in range(3):
        try:
            return operation(*args, **kwargs)
        except Exception as exc:
            response = getattr(exc, "response", None)
            status = getattr(response, "status_code", None)
            if status in (401, 403):
                raise ServiceError("Access denied. Check permissions and run music authenticate.") from None
            transient = status in (429, 500, 502, 503, 504) or isinstance(
                exc, (requests.Timeout, requests.ConnectionError)
            )
            delay = 2 ** attempt
            if status == 429:
                header = response.headers.get("Retry-After")
                if header:
                    delay = int(header) if header.isdecimal() and len(header) < 5 else 60
            if transient and read and attempt < 2 and delay <= 15:
                sleep(delay)
                continue
            if status == 429:
                raise RateLimit("YouTube rate limit reached. Wait before resuming.") from None
            raise ServiceError(f"YouTube request failed ({status or type(exc).__name__}).") from None


def authenticated(session, credentials=None):
    if credentials is None:
        if not AUTH_FILE.is_file():
            raise ServiceError("Run music authenticate first.")
        credentials = str(AUTH_FILE)
    try:
        client = call(YTMusic, credentials, requests_session=session)
        account = call(client.get_account_info, read=True)
    except RateLimit:
        raise
    except ServiceError as exc:
        raise ServiceError(f"Could not verify YouTube Music login. {exc} "
                           "Refresh the session with music authenticate.") from None
    if not account or not account.get("accountName"):
        raise ServiceError("Could not verify account. Run music authenticate.")
    return client


def video_id_from_link(link):
    url = urlsplit(link.strip())
    if url.scheme not in {"http", "https"} or url.username is not None:
        return None
    video = ""
    if url.hostname == "youtu.be":
        video = url.path.strip("/")
    elif url.hostname in {"youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com"}:
        if url.path.rstrip("/") == "/watch":
            ids = parse_qs(url.query).get("v", [])
            if len(ids) == 1:
                video = ids[0]
        elif url.path.startswith(("/shorts/", "/embed/", "/live/")):
            video = url.path.split("/", 2)[2].rstrip("/")
    return video if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else None


def media_type(value):
    if value == "MUSIC_VIDEO_TYPE_ATV":
        return "song"
    if value in {"MUSIC_VIDEO_TYPE_OMV", "MUSIC_VIDEO_TYPE_UGC", "MUSIC_VIDEO_TYPE_OFFICIAL_SOURCE_MUSIC"}:
        return "video"
    return None


class YoutubeMusicProvider:
    def __init__(self):
        self.session = Session()
        self.client = call(YTMusic, requests_session=self.session)

    def close(self):
        self.search.cache_clear()
        self.session.close()

    def types(self, ids):
        # ytmusicapi lacks a public batch metadata wrapper. Match by ID, never by position.
        data = call(self.client._send_request, "music/get_queue", {"videoIds": ids}, read=True)
        found = {}
        for entry in data.get("queueDatas") or []:
            item = entry.get("content", {}).get("playlistPanelVideoRenderer", {})
            watch = item.get("navigationEndpoint", {}).get("watchEndpoint", {})
            config = watch.get("watchEndpointMusicSupportedConfigs", {}).get("watchEndpointMusicConfig", {})
            kind = media_type(config.get("musicVideoType"))
            if kind and item.get("videoId") in ids:
                found[item["videoId"]] = kind
        return found

    def lookup(self, video):
        # Only the validated ID goes to YouTube, never the supplied URL.
        response = call(self.session.get, "https://www.youtube.com/oembed",
                        params={"url": f"https://www.youtube.com/watch?v={video}", "format": "json"},
                        read=True)
        info = response.json()
        if not info.get("title"):
            raise ServiceError("YouTube returned no title for this video.")
        try:
            kind = self.types([video]).get(video)
        except ServiceError:
            kind = None
        return {"video_id": video, "title": info["title"], "artist": info.get("author_name"),
                "type": kind}

    @lru_cache(maxsize=128)
    def search(self, query, limit=10, videos_only=False):
        results = []
        for kind in (("videos",) if videos_only else ("songs", "videos")):
            rows = call(self.client.search, query, filter=kind, limit=limit, read=True)
            for row in rows:
                if not row.get("videoId") or not row.get("title") or row.get("isAvailable") is False:
                    continue
                results.append({
                    "video_id": row["videoId"],
                    "title": row["title"],
                    "artist": ", ".join(a["name"] for a in row.get("artists") or [] if a.get("name")),
                    "album": (row.get("album") or {}).get("name"),
                    "duration_seconds": row.get("duration_seconds"),
                    "type": media_type(row.get("videoType")) or kind[:-1],
                })
            if any(r["type"] == "song" for r in results):
                break
        return results[:limit]
