import sqlite3


class MatchRepository:

    def __init__(self, connection: sqlite3.Connection):

        self.connection = connection

    def save_candidates(
        self,
        song_id: int,
        candidates: list[dict],
    ):

        # A reviewer may have saved a decision while the search was in flight.
        if not self.connection.in_transaction:
            self.connection.execute("BEGIN IMMEDIATE")
        if not self.connection.execute("""
            SELECT 1 FROM songs WHERE id=? AND active=1 AND review_state=''
            AND NOT EXISTS (SELECT 1 FROM youtube_matches WHERE song_id=? AND selected=1)
        """, (song_id, song_id)).fetchone():
            self.connection.commit()
            return False
        self.connection.execute("DELETE FROM youtube_matches WHERE song_id=?", (song_id,))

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
                    type,
                    selected
                )
                VALUES
                (
                    ?, ?, ?, ?, ?, ?, ?, ?, 0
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
                    candidate.get("type"),
                ),
            )

        self.connection.commit()
        return True

    def get_candidates(self, song_id: int):

        cursor = self.connection.execute(
            """
            SELECT *
            FROM youtube_matches
            WHERE song_id = ? AND NOT EXISTS (SELECT 1 FROM rejected_matches r WHERE r.song_id=youtube_matches.song_id AND r.video_id=youtube_matches.video_id)
            ORDER BY CASE WHEN type='song' THEN 0 ELSE 1 END, confidence DESC, id
            """,
            (song_id,),
        )

        return [
            dict(row)
            for row in cursor.fetchall()
        ]

    def select_candidate(
        self,
        song_id: int,
        video_id: str | None,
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

    def auto_select(self, threshold=95):
        selected = 0
        songs = self.get_review_songs()
        with self.connection:
            for song in songs:
                rows = self.get_candidates(song["id"])
                if not rows or rows[0]["type"] != "song" or rows[0]["confidence"] < max(80, threshold):
                    continue
                if len(rows) > 1 and rows[1]["type"] == "song" and rows[0]["confidence"] - rows[1]["confidence"] < 3:
                    continue
                self.connection.execute("UPDATE youtube_matches SET selected=1 WHERE id=?", (rows[0]["id"],))
                selected += 1
        return selected, len(songs) - selected

    def get_review_songs(self):
        return [dict(row) for row in self.connection.execute("""
            SELECT * FROM songs s WHERE active=1 AND review_state='' AND NOT EXISTS (
                SELECT 1 FROM youtube_matches m WHERE m.song_id=s.id AND selected=1
            ) ORDER BY artist,title
        """)]
