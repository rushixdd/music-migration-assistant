import sqlite3
from pathlib import Path


def get_connection(database_path: str) -> sqlite3.Connection:
    db_path = Path(database_path)

    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)

    conn.row_factory = sqlite3.Row

    return conn


def initialize_database(database_path: str):

    conn = get_connection(database_path)

    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS songs
    (
        id INTEGER PRIMARY KEY AUTOINCREMENT,

        path TEXT UNIQUE,

        filename TEXT,

        extension TEXT,

        directory TEXT,

        size INTEGER,

        last_modified TEXT,

        artist TEXT,

        title TEXT,

        album TEXT,

        album_artist TEXT,

        genre TEXT,

        year INTEGER,

        track_number INTEGER,

        disc_number INTEGER,

        comment TEXT,

        duration REAL,

        bitrate INTEGER,

        sample_rate INTEGER,

        channels INTEGER,

        has_embedded_art INTEGER
    );
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS youtube_matches
    (
        id INTEGER PRIMARY KEY AUTOINCREMENT,

        song_id INTEGER NOT NULL,

        video_id TEXT NOT NULL,

        title TEXT,

        artist TEXT,

        album TEXT,

        duration_seconds INTEGER,

        confidence REAL,

        selected INTEGER DEFAULT 0,

        FOREIGN KEY(song_id)
        REFERENCES songs(id)
    );
    """)

    conn.commit()
    conn.close()