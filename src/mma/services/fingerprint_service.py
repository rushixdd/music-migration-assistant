import os
import shutil
import subprocess
import sys
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

import acoustid
import requests
import typer

from mma.config import load_config
from mma.database.db import get_connection, initialize_database
from mma.providers.youtube_music_provider import ServiceError


def fingerprint(song, root):
    path = Path(song["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("File outside the library or missing")
    stat = path.stat()
    if (stat.st_size != song["size"] or
            datetime.fromtimestamp(stat.st_mtime).isoformat() != song["last_modified"]):
        raise ValueError("File changed since scan")
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
         "-i", str(path), "-map", "0:a:0", "-t", "120", "-ac", "2",
         "-f", "chromaprint", "pipe:1"],
        timeout=60, capture_output=True, check=True,
    )
    value = result.stdout.strip().decode("ascii")
    if len(value) < 20:
        raise ValueError("Too little audio")
    return value


def build_cache(db, root):
    rows = db.execute("""
        SELECT s.* FROM songs s LEFT JOIN fingerprints f ON f.song_id=s.id
        WHERE s.active=1 AND s.review_state='' AND f.song_id IS NULL
        ORDER BY s.id
    """).fetchall()
    if rows and not shutil.which("ffmpeg"):
        raise ServiceError("Install FFmpeg with the Chromaprint muxer first.")
    failed = 0
    for number, row in enumerate(rows, 1):
        try:
            value = fingerprint(row, root)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            typer.echo(f"Skipped song {row['id']} ({type(exc).__name__})", err=True)
            failed += 1
            continue
        with db:
            db.execute("""INSERT OR IGNORE INTO fingerprints(song_id,fingerprint)
                SELECT id,? FROM songs WHERE id=? AND size=? AND last_modified=?""",
                (value, row["id"], row["size"], row["last_modified"]))
        if number % 100 == 0:
            typer.echo(f"Processed {number}/{len(rows)}")
    typer.echo(f"Processed {len(rows)} files, failed {failed}")


def audio_groups(db):
    rows = db.execute("""
        SELECT f.song_id, f.fingerprint, s.duration FROM fingerprints f
        JOIN songs s ON s.id=f.song_id WHERE s.active AND s.review_state=''
        AND s.duration>0 ORDER BY s.duration
    """)
    groups = {}
    for row in rows:
        groups.setdefault(row["fingerprint"], []).append((row["song_id"], row["duration"]))
    # Compare each pair directly. Similar duration is not transitive.
    return {key: [other for other, length in group if other != key and abs(seconds-length) <= 3]
            for group in groups.values() if len(group)>1 for key, seconds in group}


def identify(data):
    best = {}
    for score, recording, title, artist in acoustid.parse_lookup_result(data):
        if not title or not artist or not recording:
            continue
        key = (title.strip().casefold(), artist.strip().casefold())
        if key not in best or score > best[key][0]:
            best[key] = (score, recording, title, artist)
    ranked = sorted(best.values(), reverse=True)
    if not ranked:
        return ("no match", None, None, None, None)
    score, recording, title, artist = ranked[0]
    if score < 0.90 or (len(ranked)>1 and score-ranked[1][0] < 0.05):
        return ("uncertain", score, None, None, None)
    return ("identified", score, recording, title, artist)


def lookup(db, key):
    rows = db.execute("""
        SELECT f.song_id, f.fingerprint, s.duration FROM fingerprints f
        JOIN songs s ON f.song_id=s.id WHERE s.active AND s.review_state=''
        AND f.status IS NULL AND s.duration>0 AND NOT EXISTS (
            SELECT 1 FROM youtube_matches WHERE song_id=s.id AND selected=1)
    """).fetchall()
    with requests.Session() as session:
        for row in rows:
            time.sleep(0.4)
            if not db.execute("""
                SELECT 1 FROM songs WHERE id=? AND active=1 AND review_state=''
                AND NOT EXISTS (SELECT 1 FROM youtube_matches WHERE song_id=? AND selected=1)
            """, (row["song_id"], row["song_id"])).fetchone():
                continue
            try:
                response = session.post("https://api.acoustid.org/v2/lookup", data={
                    "client": key, "duration": round(row["duration"]),
                    "fingerprint": row["fingerprint"], "meta": "recordings",
                }, timeout=(5, 25), allow_redirects=False)
                if response.status_code == 429:
                    raise ServiceError("AcoustID rate limit reached. Wait before resuming.")
                response.raise_for_status()
                result = identify(response.json())
            except (requests.RequestException, ValueError, KeyError, TypeError, acoustid.WebServiceError):
                raise ServiceError("AcoustID lookup failed. Check the application key and retry.") from None
            with db:
                db.execute("""UPDATE fingerprints SET status=?,score=?,recording=?,title=?,artist=?
                    WHERE song_id=? AND fingerprint=?""", (*result, row["song_id"], row["fingerprint"]))


def identification(db, song_id):
    row = db.execute("""SELECT title,artist,score,recording FROM fingerprints
        WHERE song_id=? AND status='identified'""", (song_id,)).fetchone()
    return dict(row) if row else None


def run(online=False):
    config = load_config()
    initialize_database(config.database_path)
    with closing(get_connection(config.database_path)) as db:
        build_cache(db, Path(config.library_path).expanduser().resolve())
        peers = audio_groups(db)
        typer.echo(f"Tracks sharing audio fingerprints: {sum(bool(ids) for ids in peers.values())}")
        if online:
            key = os.getenv("ACOUSTID_API_KEY", "").strip()
            if not key and sys.stdin.isatty():
                key = typer.prompt("AcoustID application key", hide_input=True).strip()
            if not key:
                raise ServiceError("Set ACOUSTID_API_KEY locally before using --online.")
            lookup(db, key)
            for row in db.execute("SELECT status,count(*) FROM fingerprints WHERE status IS NOT NULL GROUP BY status"):
                typer.echo(f"{row[0]}: {row[1]}")
