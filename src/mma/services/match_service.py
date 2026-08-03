from rich.console import Console
from rich.progress import Progress

from mma.config import load_config
from mma.database.db import get_connection
from mma.models import song
from mma.providers.youtube_music_provider import YoutubeMusicProvider
from mma.repositories.match_repository import MatchRepository
from mma.utils.metadata_cleaner import clean_album, clean_artist, clean_title
from mma.utils.similarity import sort_candidates

console = Console()


class MatchService:

    def __init__(self):

        self.config = load_config()

        self.connection = get_connection(
            self.config.database_path
        )

        self.repository = MatchRepository(
            self.connection
        )

        self.provider = YoutubeMusicProvider()

    def run(self):

        songs = self._load_songs()
        matched = 0
        unmatched = 0
        skipped = 0

        console.print()

        console.print(
            f"Matching {len(songs)} songs..."
        )

        console.print()

        with Progress() as progress:

            task = progress.add_task(
                "Matching",
                total=len(songs),
            )

            for song in songs:
                progress.update(
                    task,
                    advance=1,
                    description=song["filename"],
                )

                has_candidates = self.repository.has_candidates(song["id"])

                if has_candidates:

                    skipped += 1

                    continue

                candidates = self._search(song)

                if candidates:

                    self.repository.save_candidates(
                        song["id"],
                        candidates,
                    )

                    matched += 1

                else:

                    unmatched += 1

        self.provider.close()

        console.rule(
            "[bold green]Matching Complete"
        )

        console.print(
            f"Songs       : {len(songs)}"
        )

        console.print(
            f"Matched     : {matched}"
        )

        console.print(
            f"Skipped     : {skipped}"
        )

        console.print(
            f"Unmatched   : {unmatched}"
        )

    def _search(self, song):

        artist = clean_artist(song.get("artist"))
        title = clean_title(song.get("title"))
        album = clean_album(song.get("album"))
        filename = clean_title(song.get("filename"))
        searches = []

        if artist and title and album:
            searches.append(
                f"{artist} {title} {album}"
            )

        if artist and title:
            searches.append(
                f"{artist} {title} song"
            )

            searches.append(
                f"{artist} {title} official audio"
            )

        if title and album:
            searches.append(
                f"{title} {album}"
            )

        if title:
            searches.append(title)

        if not title and filename:
            searches.append(filename)

        if filename:
            searches.append(filename)

        # Remove duplicates while preserving order
        searches = list(
            dict.fromkeys(
                q.strip()
                for q in searches
                if q.strip()
            )
        )

        candidates = {}
        all_results = []

        for query in searches:

            try:

                results = self.provider.search(
                    query=query,
                    limit=8,
                )

            except Exception:
                continue

            for result in results:

                video_id = result.get("video_id")

                if not video_id:
                    continue

                if video_id in candidates:
                    continue

                candidates[video_id] = True

                all_results.append(result)

        if not all_results:
            return []

        ranked = sort_candidates(
            song,
            all_results,
        )

        return ranked[:10]

    def _load_songs(self):

        cursor = self.connection.execute(
            """
            SELECT *
            FROM songs
            ORDER BY artist,title
            """
        )

        songs = []

        for row in cursor.fetchall():

            song = dict(row)

            song["duration_seconds"] = (
                int(song["duration"])
                if song["duration"]
                else None
            )

            songs.append(song)

        return songs