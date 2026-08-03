import sqlite3


class MatchRepository:

    def __init__(self, connection: sqlite3.Connection):

        self.connection = connection

    def delete_by_song(self, song_id: int):

        self.connection.execute(
            """
            DELETE FROM youtube_matches
            WHERE song_id = ?
            """,
            (song_id,),
        )

        self.connection.commit()

    def save_candidates(
        self,
        song_id: int,
        candidates: list[dict],
    ):

        self.delete_by_song(song_id)

        cursor = self.connection.cursor()

        for candidate in candidates:

            video_id = candidate.get("video_id")

            if not video_id:
                continue

            cursor.execute(
                """
                INSERT INTO youtube_matches
                (
                    song_id,
                    video_id,
                    title,
                    artist,
                    album,
                    duration_seconds,
                    confidence,
                    selected
                )
                VALUES
                (
                    ?, ?, ?, ?, ?, ?, ?, 0
                )
                """,
                (
                    song_id,
                    video_id,
                    candidate.get("title"),
                    candidate.get("artist"),
                    candidate.get("album"),
                    candidate.get("duration_seconds"),
                    candidate.get("confidence", 0),
                ),
            )

        self.connection.commit()

    def get_candidates(self, song_id: int):

        cursor = self.connection.execute(
            """
            SELECT *
            FROM youtube_matches
            WHERE song_id = ?
            ORDER BY confidence DESC
            """,
            (song_id,),
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]

    def has_candidates(self, song_id: int):

        cursor = self.connection.execute(
            """
            SELECT COUNT(*)
            FROM youtube_matches
            WHERE song_id = ?
            """,
            (song_id,),
        )

        return cursor.fetchone()[0] > 0

    def get_unmatched_song_ids(self):

        cursor = self.connection.execute(
            """
            SELECT id
            FROM songs
            WHERE id NOT IN
            (
                SELECT DISTINCT song_id
                FROM youtube_matches
            )
            """
        )

        return [row[0] for row in cursor.fetchall()]

    def select_candidate(
        self,
        song_id: int,
        video_id: str,
    ):

        self.connection.execute(
            """
            UPDATE youtube_matches
            SET selected = 0
            WHERE song_id = ?
            """,
            (song_id,),
        )

        self.connection.execute(
            """
            UPDATE youtube_matches
            SET selected = 1
            WHERE song_id = ?
            AND video_id = ?
            """,
            (
                song_id,
                video_id,
            ),
        )

        self.connection.commit()

    def get_selected(self):

        cursor = self.connection.execute(
            """
            SELECT *
            FROM youtube_matches
            WHERE selected = 1
            """
        )

        return cursor.fetchall()

    def auto_select(
        self,
        threshold: float = 80,
    ):

        cursor = self.connection.cursor()

        song_ids = cursor.execute(
            """
            SELECT DISTINCT song_id
            FROM youtube_matches
            """
        ).fetchall()

        selected = 0

        review = 0

        for row in song_ids:

            song_id = row[0]

            candidates = cursor.execute(
                """
                SELECT id, confidence
                FROM youtube_matches
                WHERE song_id=?
                ORDER BY confidence DESC
                """,
                (song_id,),
            ).fetchall()

            if not candidates:
                continue

            best = candidates[0]

            cursor.execute(
                """
                UPDATE youtube_matches
                SET selected=0
                WHERE song_id=?
                """,
                (song_id,),
            )

            if best["confidence"] >= threshold:

                cursor.execute(
                    """
                    UPDATE youtube_matches
                    SET selected=1
                    WHERE id=?
                    """,
                    (best["id"],),
                )

                selected += 1

            else:

                review += 1

        self.connection.commit()

        return selected, review
    
    def get_review_songs(
        self,
        threshold: float = 85,
    ):

        cursor = self.connection.execute(
            """
            SELECT
                s.*
            FROM songs s
            JOIN
            (
                SELECT
                    song_id,
                    MAX(confidence) AS best
                FROM youtube_matches
                GROUP BY song_id
            ) m
            ON s.id = m.song_id
            WHERE m.best < ?
            ORDER BY s.artist, s.title
            """,
            (threshold,),
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]