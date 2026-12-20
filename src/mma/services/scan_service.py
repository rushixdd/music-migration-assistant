from contextlib import closing
from datetime import datetime
from pathlib import Path

import typer
from mutagen import MutagenError

from mma.config import load_config
from mma.database.db import get_connection, initialize_database
from mma.repositories.song_repository import SongRepository
from mma.scanner.metadata import read_metadata
from mma.scanner.scanner import discover_music


class ScanService:
    def run(self):
        config = load_config()
        library = Path(config.library_path).expanduser()
        if not config.library_path.strip() or not library.is_dir():
            typer.echo("Invalid library directory. Run music setup.", err=True)
            raise typer.Exit(1)

        initialize_database(config.database_path)
        scanned = skipped = failed = 0
        with closing(get_connection(config.database_path)) as db, db:
            repo = SongRepository(db)
            db.execute("UPDATE songs SET active=0")
            for path in discover_music(library):
                try:
                    stat = path.stat()
                    old = repo.get_existing(path)
                    modified = datetime.fromtimestamp(stat.st_mtime).isoformat()
                    unchanged = old and old["size"] == stat.st_size and old["last_modified"] == modified
                    if unchanged and old["title"] and old["artist"] and old["title"] != old["artist"]:
                        db.execute("UPDATE songs SET active=1 WHERE id=?", (old["id"],))
                        skipped += 1
                        continue
                    song = read_metadata(path)
                except (OSError, MutagenError, ValueError) as exc:
                    typer.echo(f"Skipped {path} ({type(exc).__name__})", err=True)
                    failed += 1
                    continue
                if old and (not unchanged or old["title"] != song.title or old["artist"] != song.artist):
                    db.execute("UPDATE songs SET review_state='' WHERE id=?", (old["id"],))
                    db.execute("DELETE FROM fingerprints WHERE song_id=?", (old["id"],))
                    db.execute("DELETE FROM rejected_matches WHERE song_id=?", (old["id"],))
                    db.execute("DELETE FROM youtube_matches WHERE song_id=?", (old["id"],))
                repo.save(song)
                scanned += 1
        typer.echo(f"Scanned {scanned}, unchanged {skipped}, failed {failed}")
