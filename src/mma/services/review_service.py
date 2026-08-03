from rich.console import Console

from mma.config import load_config
from mma.database.db import get_connection
from mma.providers.youtube_music_provider import YoutubeMusicProvider
from mma.repositories.match_repository import MatchRepository
from mma.utils.metadata_cleaner import clean_title
from mma.utils.similarity import (
    sort_candidates,
)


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
        songs = self.repository.get_review_songs()
        total = len(songs)
        if total == 0:

            self.console.print(
                "[bold green]Nothing to review.[/bold green]"
            )

            return

        for index, song in enumerate(
            songs,
            start=1,
        ):

            candidates = self.repository.get_candidates(
                song["id"],
            )

            if not candidates:
                continue

            while True:

                self._print_song(
                    index,
                    total,
                    song,
                    candidates,
                )

                choice = input(
                    "\n[Enter=Best | 1-9=Choose | r=Search Again | s=Skip | q=Quit] > "
                ).strip().lower()

                if choice == "":
                    choice = "1"

                if choice == "q":

                    self.console.print()

                    self.console.print(
                        "[yellow]Review cancelled.[/yellow]"
                    )

                    return

                if choice == "s":

                    break

                if choice == "r":

                    query = input(
                        "\nSearch query > "
                    ).strip()

                    if not query:
                        continue

                    

                    provider = YoutubeMusicProvider()

                    try:

                        new_candidates = provider.search(
                            query=query,
                            limit=15,
                        )

                    finally:

                        provider.close()

                    new_candidates = sort_candidates(
                        song,
                        new_candidates,
                    )[:10]

                    self.repository.save_candidates(
                        song["id"],
                        new_candidates,
                    )

                    candidates = self.repository.get_candidates(
                        song["id"],
                    )

                    continue

                if not choice.isdigit():

                    self.console.print(
                        "[red]Invalid choice.[/red]"
                    )

                    continue

                option = int(choice)

                if option < 1 or option > len(candidates):

                    self.console.print(
                        "[red]Invalid choice.[/red]"
                    )

                    continue

                candidate = candidates[
                    option - 1
                ]

                self.repository.select_candidate(
                    song["id"],
                    candidate["video_id"],
                )

                self.console.print(
                    "[green]✓ Saved[/green]"
                )

                break

        self.console.print()

        self.console.rule(
            "[bold green]Review Complete"
        )

    def _print_song(
        self,
        index,
        total,
        song,
        candidates,
    ):

        self.console.clear()

        self.console.rule(
            f"[bold cyan]Review {index}/{total}"
        )

        self.console.print(
            f"[dim]{song['path']}[/dim]"
        )

        self.console.print()

        artist = (
            song["artist"]
            or "Unknown Artist"
        )

        title = (
            song["title"]
            or clean_title(
                song["filename"].rsplit(".", 1)[0]
            )
        )

        album = (
            song["album"]
            or "-"
        )

        duration = "-"

        if song["duration"]:

            minutes = int(
                song["duration"] // 60
            )

            seconds = int(
                song["duration"] % 60
            )

            duration = (
                f"{minutes}:{seconds:02}"
            )

        self.console.print()

        self.console.print(
            "[bold yellow]LOCAL SONG[/bold yellow]"
        )

        self.console.print(
            f"🎵  [bold]{title}[/bold]"
        )

        self.console.print(
            f"👤  {artist}"
        )

        self.console.print(
            f"💿  {album}"
        )

        self.console.print(
            f"⏱   {duration}"
        )

        self.console.print()

        self.console.rule(
            "[green]Candidates[/green]"
        )

        for i, candidate in enumerate(
            candidates,
            start=1,
        ):

            confidence = (
                candidate["confidence"]
            )

            if confidence >= 95:

                color = "green"

                stars = "⭐⭐⭐⭐⭐"

            elif confidence >= 90:

                color = "yellow"

                stars = "⭐⭐⭐⭐"

            elif confidence >= 80:

                color = "cyan"

                stars = "⭐⭐⭐"

            elif confidence >= 70:

                color = "magenta"

                stars = "⭐⭐"

            else:

                color = "red"

                stars = "⭐"

            duration = "-"

            if candidate[
                "duration_seconds"
            ]:

                minutes = (
                    candidate[
                        "duration_seconds"
                    ]
                    // 60
                )

                seconds = (
                    candidate[
                        "duration_seconds"
                    ]
                    % 60
                )

                duration = (
                    f"{minutes}:{seconds:02}"
                )

            prefix = (
                "⭐"
                if candidate["selected"]
                else " "
            )

            self.console.print(
                f"[bold {color}]{prefix} {i}) {stars} {confidence:.2f}%[/bold {color}]"
            )

            self.console.print(
                f"    🎵 {candidate['title']}"
            )

            if candidate.get("type"):

                self.console.print(
                    f"    📀 {candidate['type']}"
                )

            self.console.print(
                f"    👤 {candidate['artist'] or '-'}"
            )

            self.console.print(
                f"    💿 {candidate['album'] or '-'}"
            )

            self.console.print(
                f"    ⏱  {duration}"
            )

            self.console.print()