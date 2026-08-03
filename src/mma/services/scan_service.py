from pathlib import Path
from time import perf_counter

from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)

from mma.config import load_config
from mma.database.db import get_connection
from mma.repositories.song_repository import SongRepository
from mma.scanner.metadata import read_metadata
from mma.scanner.scanner import discover_music

console = Console()


class ScanService:

    def run(self):

        start = perf_counter()

        config = load_config()

        library = Path(config.library_path)

        if not library.exists():
            console.print("[red]Library does not exist[/red]")
            return

        files = list(discover_music(library))

        connection = get_connection(config.database_path)

        repository = SongRepository(connection)

        scanned = 0
        skipped = 0
        artists = 0
        albums = 0
        unknown = 0

        console.print(f"\nScanning [cyan]{library}[/cyan]\n")

        with Progress(
            SpinnerColumn(),
            TextColumn("{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            TimeElapsedColumn(),
        ) as progress:

            task = progress.add_task(
                "Scanning...",
                total=len(files),
            )

            for file in files:

                stat = file.stat()

                existing = repository.get_existing(str(file))

                if existing:

                    db_size = existing["size"]
                    db_modified = existing["last_modified"]

                    if (
                        db_size == stat.st_size
                        and db_modified == str(
                            read_metadata(file).last_modified.isoformat()
                        )
                    ):
                        skipped += 1
                        progress.advance(task)
                        continue

                song = read_metadata(file)

                repository.save(song)

                scanned += 1

                if song.artist:
                    artists += 1
                else:
                    unknown += 1

                if song.album:
                    albums += 1

                progress.advance(task)

        repository.commit()

        connection.close()

        elapsed = perf_counter() - start

        console.rule("[green]Scan Complete[/green]")

        console.print(f"Files Found      : {len(files)}")
        console.print(f"Scanned          : {scanned}")
        console.print(f"Skipped          : {skipped}")
        console.print(f"Artist Tagged    : {artists}")
        console.print(f"Album Tagged     : {albums}")
        console.print(f"Unknown Artist   : {unknown}")
        console.print(f"Elapsed          : {elapsed:.2f} sec")