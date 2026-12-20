from rich.console import Console

from mma.config import load_config
from mma.database.db import get_connection
from mma.providers.youtube_music_provider import YoutubeMusicProvider
from mma.repositories.match_repository import MatchRepository
from mma.services.match_service import search_ranked


class ReviewService:

    def __init__(self):

        self.console = Console()

        config = load_config()

        self.connection = get_connection(
            config.database_path,
        )

        self.repository = MatchRepository(
            self.connection,
        )

    def run(self):
        try:
            self._review()
        finally:
            self.connection.close()

    def _review(self):
        songs = self.repository.get_review_songs()
        for index, song in enumerate(songs, 1):
            while True:
                rows = self.repository.get_candidates(song["id"])
                self.console.rule(f"Review {index}/{len(songs)}")
                self.console.print(song["path"], markup=False)
                self.console.print(f"{song['artist'] or '?'} - {song['title']} ({song['duration']}s)", markup=False)
                for i, row in enumerate(rows, 1):
                    self.console.print(
                        f"{i}. {row['type'] or 'unknown'} {row['confidence']}% {row['artist']} - {row['title']} "
                        f"({row['album'] or '-'}, {row['duration_seconds']}s) "
                        f"https://music.youtube.com/watch?v={row['video_id']}", markup=False
                    )
                choice = input("Number / Enter best / r search / s skip / q quit > ").strip().lower()
                if choice == "q":
                    return
                if choice == "s":
                    break
                if choice == "r":
                    query = input("Search query > ").strip()
                    if query:
                        provider = YoutubeMusicProvider()
                        try:
                            ranked = search_ranked(provider, song, query)
                        finally:
                            provider.close()
                        if ranked:
                            self.repository.save_candidates(song["id"], ranked)
                        else:
                            self.console.print("No results. Previous options retained.")
                    continue
                choice = choice or "1"
                if choice.isdecimal() and len(choice) <= 2 and 1 <= int(choice) <= len(rows):
                    self.repository.select_candidate(song["id"], rows[int(choice)-1]["video_id"])
                    break
                self.console.print("Choose a listed number or search again.")
