from typing import Any

from mma.providers.browser import Browser
from mma.utils.metadata_cleaner import clean_title


class YoutubeMusicProvider:

    def __init__(self):
        self.cache: dict[str, list[dict]] = {}
        self.browser = Browser()
        self.browser.start()
        self.page = self.browser.current_page
        self.page.goto(
            "https://music.youtube.com",
            wait_until="networkidle",
        )
        self.page.get_by_role(
            "button",
            name="Initiate search",
        ).click()

    def close(self):

        self.browser.stop()

    def search(
        self,
        query: str,
        limit: int = 5,
    ):

        query = " ".join(query.split())

        if query in self.cache:
            return self.cache[query]

        page = self.page

        search_box = page.locator("input#input")

        search_box.click()
        search_box.press("Control+A")
        search_box.press("Delete")
        search_box.fill(query)

        with page.expect_response(
            lambda r: "/youtubei/v1/search" in r.url
        ) as response_info:

            page.keyboard.press("Enter")

        try:

            response = response_info.value
            if response.status != 200:
                return []

            data = response.json()

        except Exception:

            return []

        results = self._parse_search_response(
            data,
            limit,
        )

        unique = {}

        for song in results:

            video_id = song.get("video_id")

            if not video_id:
                continue

            if video_id in unique:
                continue

            unique[video_id] = song

        results = list(unique.values())

        self.cache[query] = results

        return results

    def _parse_search_response(
        self,
        data: Any,
        limit: int,
    ):

        renderers = []

        self._collect_renderers(
            data,
            renderers,
        )

        results = []
        for renderer in renderers:

            if len(results) >= limit:
                break

            song = self._parse_renderer(renderer)
            if not song:
                continue

            title = song["title"].lower()

            BAD = (
                "live",
                "cover",
                "karaoke",
                "reaction",
                "lyrics",
                "lyric",
                "slowed",
                "reverb",
                "remix",
                "dj mix",
                "podcast",
                "novel",
                "interview",
                "explained",
                "episode",
            )

            if any(word in title for word in BAD):
                continue

            results.append(song)

        return results

    def _collect_renderers(
        self,
        node,
        renderers,
    ):

        if isinstance(node, dict):

            for key, value in node.items():

                if key == "musicCardShelfRenderer":
                    renderers.append(
                        {
                            "__top_result__": value,
                        }
                    )
                elif key == "musicResponsiveListItemRenderer" and (
                    "playlistItemData" in value
                    or (
                        "navigationEndpoint" in value
                        and "watchEndpoint" in value["navigationEndpoint"]
                    )
                ):

                    renderers.append(value)

                self._collect_renderers(
                    value,
                    renderers,
                )

        elif isinstance(node, list):

            for item in node:

                self._collect_renderers(
                    item,
                    renderers,
                )
                
    def _parse_renderer(
        self,
        renderer,
    ):

        # ==========================================================
        # Top Result (musicCardShelfRenderer)
        # ==========================================================

        if "__top_result__" in renderer:

            card = renderer["__top_result__"]

            title = ""
            artist = ""
            album = ""
            duration = ""
            video_id = None
            song_type = ""

            try:

                title = "".join(
                    run["text"]
                    for run in card["title"]["runs"]
                )

            except Exception:
                pass

            try:

                video_id = card["onTap"][
                    "watchEndpoint"
                ]["videoId"]

            except Exception:
                pass

            try:

                runs = card["subtitle"]["runs"]

                values = []

                for run in runs:

                    text = run.get(
                        "text",
                        "",
                    ).strip()

                    if not text:
                        continue

                    if text in {
                        "•",
                        ",",
                        "&",
                        "|",
                    }:
                        continue

                    values.append(text)

                if values:
                    song_type = values[0]

                if song_type.lower() != "song":
                    return None

                if len(values) >= 3:

                    duration = values[-1]

                    artist = ", ".join(
                        values[1:-1]
                    )

                elif len(values) == 2:

                    artist = values[1]

                if len(values) >= 3:

                    duration = values[-1]

                    artist = ", ".join(
                        values[1:-1]
                    )

                elif len(values) == 2:

                    artist = values[1]

            except Exception:
                pass

            return {
                "video_id": video_id,
                "title": title.strip(),
                "artist": artist.strip(),
                "album": album.strip(),
                "duration": duration.strip(),
                "duration_seconds": self._duration_to_seconds(
                    duration
                ),
                "type": song_type,
            }

        # ==========================================================
        # Normal musicResponsiveListItemRenderer
        # ==========================================================

        title = ""
        artist = ""
        album = ""
        duration = ""
        video_id = None
        song_type = ""

        try:

            title_runs = renderer["flexColumns"][0][
                "musicResponsiveListItemFlexColumnRenderer"
            ]["text"]["runs"]

            title = "".join(
                run["text"]
                for run in title_runs
            )

        except Exception:
            pass

        try:

            runs = renderer["flexColumns"][1][
                "musicResponsiveListItemFlexColumnRenderer"
            ]["text"]["runs"]

            values = []

            for run in runs:

                text = run.get(
                    "text",
                    "",
                ).strip()

                if not text:
                    continue

                if text == "•":
                    continue

                values.append(text)

            cleaned = []

            for value in values:

                lower = value.lower()

                if lower in {
                    "song",
                    "video",
                    "episode",
                }:

                    song_type = value

                    continue

                if (
                    "plays" in lower
                    or "views" in lower
                    or "monthly audience" in lower
                ):

                    continue

                cleaned.append(value)

            artist_parts = []

            for value in cleaned:

                if ":" in value:

                    duration = value

                    continue

                artist_parts.append(value)

            artist = " ".join(
                artist_parts
            )

        except Exception:
            pass

        try:

            video_id = renderer[
                "playlistItemData"
            ]["videoId"]

        except Exception:

            try:

                video_id = renderer[
                    "navigationEndpoint"
                ][
                    "watchEndpoint"
                ][
                    "videoId"
                ]

            except Exception:
                pass

        return {
            "video_id": video_id,
            "title": title.strip(),
            "artist": artist.strip(),
            "album": album.strip(),
            "duration": duration.strip(),
            "duration_seconds": self._duration_to_seconds(
                duration
            ),
            "type": song_type,
        }

    def _extract_text(
        self,
        column,
    ):

        try:

            runs = (
                column[
                    "musicResponsiveListItemFlexColumnRenderer"
                ][
                    "text"
                ][
                    "runs"
                ]
            )

            return "".join(
                run.get(
                    "text",
                    "",
                )
                for run in runs
            ).strip()

        except Exception:

            return ""

    def _extract_runs(
        self,
        column,
    ):

        try:

            runs = (
                column[
                    "musicResponsiveListItemFlexColumnRenderer"
                ][
                    "text"
                ][
                    "runs"
                ]
            )

            return [
                run.get(
                    "text",
                    "",
                ).strip()
                for run in runs
            ]

        except Exception:

            return []

    @staticmethod
    def _duration_to_seconds(
        duration: str | None,
    ):

        if not duration:
            return None

        try:

            parts = [
                int(part)
                for part in duration.split(":")
            ]

            if len(parts) == 2:

                return (
                    parts[0] * 60
                    + parts[1]
                )

            if len(parts) == 3:

                return (
                    parts[0] * 3600
                    + parts[1] * 60
                    + parts[2]
                )

        except Exception:

            return None

        return None

    @staticmethod
    def _clean_text(
        value: str | None,
    ):

        if not value:
            return ""

        return " ".join(
            value.replace("\n", " ")
            .replace("\t", " ")
            .split()
        )

    @staticmethod
    def _is_song_result(
        renderer,
    ):

        try:

            runs = renderer["flexColumns"][1][
                "musicResponsiveListItemFlexColumnRenderer"
            ]["text"]["runs"]

            text = " ".join(
                run.get("text", "")
                for run in runs
            ).lower()

            return "song" in text

        except Exception:

            return True

    def search_song(
        self,
        artist: str,
        title: str,
        album: str = "",
        limit: int = 15,
    ):

        queries = []

        if artist and title and album:
            queries.append(
                f"{artist} {title} {album}"
            )

        if artist and title:
            queries.append(
                f"{artist} {title} song"
            )

            queries.append(
                f"{artist} {title} official audio"
            )

        if title and album:
            queries.append(
                f"{title} {album}"
            )

        if title and artist:
            queries.append(
                f"{title} {artist}"
            )

        if title:
            queries.append(title)

        # Remove duplicate/empty queries
        queries = list(
            dict.fromkeys(
                q.strip()
                for q in queries
                if q.strip()
            )
        )

        seen = set()
        results = []

        for query in queries:

            for candidate in self.search(
                query=query,
                limit=limit,
            ):

                video_id = candidate.get(
                    "video_id"
                )

                if not video_id:
                    continue

                if video_id in seen:
                    continue

                seen.add(video_id)

                results.append(candidate)

        return results

    def search_filename(
        self,
        filename: str,
        limit: int = 5,
    ):

        filename = clean_title(
            filename.rsplit(".", 1)[0]
        )

        return self.search(
            query=filename,
            limit=limit,
        )

    def debug_search(self, query):
        results = self.search(query, limit=10)

        from rich import print

        for result in results:

            print(result)