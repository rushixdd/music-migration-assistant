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

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS playlist_imports
    (
        id INTEGER PRIMARY KEY AUTOINCREMENT,

        song_id INTEGER NOT NULL,

        playlist_name TEXT NOT NULL,

        status TEXT NOT NULL,

        imported_at TEXT,

        UNIQUE(song_id, playlist_name),

        FOREIGN KEY(song_id)
        REFERENCES songs(id)
    );
    """)

    if "active" not in {row[1] for row in cursor.execute("PRAGMA table_info(songs)")}:
        cursor.execute("ALTER TABLE songs ADD COLUMN active INTEGER DEFAULT 1")
        # Old confidence values used a different scale. Keep the candidates for review.
        cursor.execute("UPDATE youtube_matches SET confidence=0 WHERE selected=0")
    if "review_state" not in {row[1] for row in cursor.execute("PRAGMA table_info(songs)")}:
        cursor.execute("ALTER TABLE songs ADD COLUMN review_state TEXT NOT NULL DEFAULT ''")
    cursor.execute("""CREATE TABLE IF NOT EXISTS rejected_matches (
        song_id INTEGER, video_id TEXT, PRIMARY KEY(song_id, video_id)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS fingerprints (
        song_id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL,
        title TEXT, artist TEXT, recording TEXT, score REAL, status TEXT
    )""")
    cursor.execute("CREATE INDEX IF NOT EXISTS audio_matches ON fingerprints(fingerprint)")
    if "type" not in {row[1] for row in cursor.execute("PRAGMA table_info(youtube_matches)")}:
        cursor.execute("ALTER TABLE youtube_matches ADD COLUMN type TEXT")
    cursor.execute("CREATE INDEX IF NOT EXISTS matches_song ON youtube_matches(song_id)")
    cursor.execute("""CREATE TABLE IF NOT EXISTS playlists (
        name TEXT PRIMARY KEY, playlist_id TEXT NOT NULL
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS destinations (
        video_id TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(video_id,name)
    )""")
    cursor.execute("""CREATE TABLE IF NOT EXISTS playlist_checks (
        playlist_id TEXT NOT NULL, video_id TEXT NOT NULL, checked_at TEXT NOT NULL,
        PRIMARY KEY(playlist_id,video_id)
    )""")
    conn.commit()

    conn.close()