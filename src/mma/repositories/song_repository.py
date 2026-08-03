from sqlite3 import Connection
from datetime import datetime
from pathlib import Path

from mma.models.song import Song


class SongRepository:
    def __init__(self, connection: Connection):
        self.connection = connection

    def get_all(self):
        cursor = self.connection.execute(
            """
            SELECT *
            FROM songs
            ORDER BY artist,title
            """
        )

        songs = []

        for row in cursor.fetchall():

            songs.append(
                Song(
                    id=row["id"],
                    path=Path(row["path"]),
                    filename=row["filename"],
                    extension=row["extension"],
                    directory=row["directory"],
                    size=row["size"],
                    last_modified=datetime.fromisoformat(
                        row["last_modified"]
                    ),
                    artist=row["artist"],
                    title=row["title"],
                    album=row["album"],
                    album_artist=row["album_artist"],
                    genre=row["genre"],
                    year=row["year"],
                    track_number=row["track_number"],
                    disc_number=row["disc_number"],
                    comment=row["comment"],
                    duration=row["duration"],
                    bitrate=row["bitrate"],
                    sample_rate=row["sample_rate"],
                    channels=row["channels"],
                    has_embedded_art=bool(
                        row["has_embedded_art"]
                    ),
                )
            )

        return songs
    
    def get_existing(self, path: str):
        cursor = self.connection.execute(
            """
            SELECT size,last_modified
            FROM songs
            WHERE path=?
            """,
            (path,),
        )

        return cursor.fetchone()

    def save(self, song: Song):

        self.connection.execute(
            """
            INSERT OR REPLACE INTO songs
            (
                path,
                filename,
                extension,
                directory,
                size,
                last_modified,
                artist,
                title,
                album,
                album_artist,
                genre,
                year,
                track_number,
                disc_number,
                comment,
                duration,
                bitrate,
                sample_rate,
                channels,
                has_embedded_art
            )
            VALUES
            (
                ?,?,?,?,?,?,
                ?,?,?,?,?,?,
                ?,?,?,?,?,?,
                ?,?
            )
            """,
            (
                str(song.path),
                song.filename,
                song.extension,
                song.directory,
                song.size,
                song.last_modified.isoformat(),
                song.artist,
                song.title,
                song.album,
                song.album_artist,
                song.genre,
                song.year,
                song.track_number,
                song.disc_number,
                song.comment,
                song.duration,
                song.bitrate,
                song.sample_rate,
                song.channels,
                int(song.has_embedded_art),
            ),
        )

    def commit(self):
        self.connection.commit()