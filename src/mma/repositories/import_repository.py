import sqlite3
from datetime import datetime


class ImportRepository:

    def __init__(
        self,
        connection: sqlite3.Connection,
    ):

        self.connection = connection

    def is_imported(
        self,
        song_id: int,
        playlist_name: str,
    ) -> bool:

        cursor = self.connection.execute(
            """
            SELECT 1
            FROM playlist_imports
            WHERE song_id = ?
              AND playlist_name = ?
              AND status = 'IMPORTED'
            LIMIT 1
            """,
            (
                song_id,
                playlist_name,
            ),
        )

        return cursor.fetchone() is not None

    def mark_imported(
        self,
        song_id: int,
        playlist_name: str,
    ):

        self.connection.execute(
            """
            INSERT INTO playlist_imports
            (
                song_id,
                playlist_name,
                status,
                imported_at
            )
            VALUES
            (
                ?, ?, 'IMPORTED', ?
            )
            ON CONFLICT(song_id, playlist_name)
            DO UPDATE SET
                status = excluded.status,
                imported_at = excluded.imported_at
            """,
            (
                song_id,
                playlist_name,
                datetime.now().isoformat(),
            ),
        )

        self.connection.commit()

    def mark_failed(
        self,
        song_id: int,
        playlist_name: str,
    ):

        self.connection.execute(
            """
            INSERT INTO playlist_imports
            (
                song_id,
                playlist_name,
                status,
                imported_at
            )
            VALUES
            (
                ?, ?, 'FAILED', NULL
            )
            ON CONFLICT(song_id, playlist_name)
            DO UPDATE SET
                status = excluded.status,
                imported_at = excluded.imported_at
            """,
            (
                song_id,
                playlist_name,
            ),
        )

        self.connection.commit()

    def mark_skipped(
        self,
        song_id: int,
        playlist_name: str,
    ):

        self.connection.execute(
            """
            INSERT INTO playlist_imports
            (
                song_id,
                playlist_name,
                status,
                imported_at
            )
            VALUES
            (
                ?, ?, 'SKIPPED', NULL
            )
            ON CONFLICT(song_id, playlist_name)
            DO UPDATE SET
                status = excluded.status,
                imported_at = excluded.imported_at
            """,
            (
                song_id,
                playlist_name,
            ),
        )

        self.connection.commit()

    def get_imported_count(
        self,
        playlist_name: str,
    ) -> int:

        cursor = self.connection.execute(
            """
            SELECT COUNT(*)
            FROM playlist_imports
            WHERE playlist_name = ?
              AND status = 'IMPORTED'
            """,
            (playlist_name,),
        )

        return cursor.fetchone()[0]

    def get_failed_count(
        self,
        playlist_name: str,
    ) -> int:

        cursor = self.connection.execute(
            """
            SELECT COUNT(*)
            FROM playlist_imports
            WHERE playlist_name = ?
              AND status = 'FAILED'
            """,
            (playlist_name,),
        )

        return cursor.fetchone()[0]

    def get_skipped_count(
        self,
        playlist_name: str,
    ) -> int:

        cursor = self.connection.execute(
            """
            SELECT COUNT(*)
            FROM playlist_imports
            WHERE playlist_name = ?
              AND status = 'SKIPPED'
            """,
            (playlist_name,),
        )

        return cursor.fetchone()[0]

    def reset_playlist(
        self,
        playlist_name: str,
    ):

        self.connection.execute(
            """
            DELETE
            FROM playlist_imports
            WHERE playlist_name = ?
            """,
            (playlist_name,),
        )

        self.connection.commit()