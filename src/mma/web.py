import json
import re
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mma.services.classification import approve, preview
from mma.services.match_service import search_ranked
from mma.services.web_import import ImportJob, backup
from mma.services.migration import destinations
from mma.config import load_config
from mma.services.fingerprint_service import audio_groups, identification
from mma.database.db import get_connection, initialize_database
from mma.scanner.hashing import identical_files
from mma.providers.youtube_music_provider import ServiceError, YoutubeMusicProvider, video_id_from_link
from mma.repositories.match_repository import MatchRepository
from mma.utils.similarity import sort_candidates


class ReviewHandler(BaseHTTPRequestHandler):
    def reply(self, data, status=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self.reply("Forbidden", 403)
        try:
            with closing(get_connection(self.server.config.database_path)) as db:
                if self.command == "POST":
                    if (self.headers.get("Origin") != "http://" + host
                            or self.headers.get("Content-Type") != "application/json"):
                        return self.reply("Forbidden", 403)
                    size = int(self.headers.get("Content-Length", "0"))
                    limit = 1024*1024 if self.path == "/approve" else 4096
                    if not 0 < size <= limit:
                        return self.reply("Invalid request", 400)
                    return self.action(db, json.loads(self.rfile.read(size)))
                if self.path == "/classify":
                    return self.reply(Path(__file__).with_name("classify.html").read_bytes(),
                                      mime="text/html; charset=utf-8")
                if self.path == "/suggestions":
                    return self.reply(preview(db))
                if self.path == "/":
                    return self.reply(Path(__file__).with_name("review.html").read_bytes(),
                                      mime="text/html; charset=utf-8")
                if self.path == "/import-status":
                    return self.reply(self.server.job.state)
                if self.path == "/copies":
                    return self.reply(identical_files(db, self.server.config.library_path))
                if self.path == "/destinations":
                    return self.reply(destinations(db))
                if self.path == "/songs":
                    rows = db.execute("""
                        SELECT s.size,s.review_state,s.id,s.title,s.artist,s.album,s.filename,s.duration,
                               coalesce(max(CASE WHEN m.type='song' THEN m.confidence END), max(m.confidence)) AS best,
                               max(CASE WHEN m.selected=1 THEN m.type END) AS chosen_type,
                               max(CASE WHEN m.selected=1 THEN m.video_id END) AS chosen
                        FROM songs s LEFT JOIN youtube_matches m ON s.id=m.song_id AND NOT EXISTS (SELECT 1 FROM rejected_matches r WHERE r.song_id=m.song_id AND r.video_id=m.video_id)
                        WHERE s.active=1 GROUP BY s.id ORDER BY s.title COLLATE NOCASE,s.id
                    """)
                    peers = audio_groups(db)
                    return self.reply([dict(row, peers=peers.get(row["id"], [])) for row in rows])
                match = re.fullmatch(r"/(matches|audio)/(\d+)", self.path)
                if match:
                    song_id = int(match[2])
                    if match[1] == "matches":
                        rejected = [r[0] for r in db.execute(
                            "SELECT video_id FROM rejected_matches WHERE song_id=?", (song_id,))]
                        return self.reply(dict(rows=MatchRepository(db).get_candidates(song_id),
                                               rejected=rejected, identity=identification(db, song_id)))
                    return self.audio(db, song_id)
                self.reply("Not found", 404)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except (ValueError, TypeError, KeyError, OverflowError):
            self.reply("Invalid request", 400)
        except ServiceError as exc:
            self.reply(str(exc), 502)
        except sqlite3.Error:
            self.reply("Database unavailable. Run music scan or retry.", 503)

    do_POST = do_GET

    def action(self, db, body):
        if self.path == "/edge":
            self.server.job.edge(self.server.config, body)
            return self.reply(True)
        if self.path == "/approve":
            choices = body["choices"]
            if not isinstance(choices, dict) or not choices:
                return self.reply("Choose at least one track.", 400)
            try:
                backup(db)
                approve(db, choices)
            except OSError:
                return self.reply("Could not create backup. No assignments saved.", 500)
            except ValueError:
                return self.reply("Invalid or outdated suggestions. Reload before saving.", 409)
            return self.reply({"saved": len(choices)})
        if self.path == "/backup":
            try:
                return self.reply(backup(db))
            except OSError:
                return self.reply("Cannot write backup. Check disk space and permissions.", 500)
        if self.path == "/preview":
            return self.reply(self.server.job.prepare(db, str(body["name"]), body.get("assignedOnly") is True))
        if self.path == "/import":
            self.server.job.start(body["token"])
            return self.reply(True)
        song_id = int(body["song"])
        if self.path in ("/select", "/reject", "/assign"):
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM songs WHERE active=1 AND id=?", (song_id,)).fetchone()
        if not row:
            return self.reply("Track unavailable", 404)
        if self.path == "/assign":
            name = str(body["name"]).strip()
            video = body["video"]
            if not name or len(name)>100 or any(c in name for c in "<>"):
                return self.reply("Invalid playlist name.", 400)
            if not db.execute("SELECT 1 FROM youtube_matches WHERE song_id=? AND video_id=? AND selected=1",
                              (song_id, video)).fetchone():
                return self.reply("Selection changed. Reload the page.", 409)
            if body.get("remove") is True:
                db.execute("DELETE FROM destinations WHERE video_id=? AND name=?", (video, name))
            else:
                db.execute("INSERT OR IGNORE INTO destinations VALUES (?,?)", (video, name))
            db.commit()
            return self.reply(destinations(db))
        repo = MatchRepository(db)
        if self.path == "/link":
            video = video_id_from_link(str(body["link"]))
            if not video:
                return self.reply("Paste a YouTube video link, not a playlist or channel.", 400)
            with closing(YoutubeMusicProvider()) as provider:
                candidate = provider.lookup(video)
            return self.reply(sort_candidates(dict(row), [candidate]))
        if self.path == "/search":
            query = str(body["query"]).strip()
            if not query or len(query) > 250:
                return self.reply("Enter a shorter search query.", 400)
            with closing(YoutubeMusicProvider()) as provider:
                song = dict(row)
                info = identification(db, song_id)
                if info:
                    song.update(title=info["title"], artist=info["artist"])
                results = search_ranked(provider, song, query)
            return self.reply(results)
        if self.path == "/reject":
            video = body["video"]
            if video is None:
                db.execute("DELETE FROM rejected_matches WHERE song_id=?", (song_id,))
            else:
                if not re.fullmatch(r"[\w-]{11}", video, re.ASCII):
                    return self.reply("Invalid video", 400)
                if db.execute("SELECT 1 FROM youtube_matches WHERE song_id=? AND video_id=? AND selected=1",
                              (song_id, video)).fetchone():
                    return self.reply("Clear the selection first.", 409)
                db.execute("INSERT OR IGNORE INTO rejected_matches VALUES (?,?)", (song_id, video))
            db.commit()
            return self.reply(True)
        if self.path != "/select":
            return self.reply("Not found", 404)
        rows = repo.get_candidates(song_id)
        current = next((r["video_id"] for r in rows if r["selected"]), None)
        if current != body["previous"]:
            return self.reply("Selection changed. Reload this page.", 409)
        video = body["video"]
        state = body.get("state", "")
        if state not in ("", "Skipped", "Rejected", "Unavailable") or (state and video is not None):
            return self.reply("Invalid review state", 400)
        if row["review_state"] != body.get("previousState", ""):
            return self.reply("Review status changed. Reload this page.", 409)
        db.execute("UPDATE songs SET review_state=? WHERE id=?", (state, song_id))
        if db.execute("SELECT 1 FROM rejected_matches WHERE song_id=? AND video_id=?", (song_id, video)).fetchone():
            return self.reply("Restore rejected suggestions first.", 409)
        if video is not None and not any(r["video_id"] == video for r in rows):
            candidate = body["candidate"]
            if not re.fullmatch(r"[\w-]{11}", video, re.ASCII) or candidate["video_id"] != video:
                return self.reply("Invalid video", 400)
            ranked = sort_candidates(dict(row), [candidate])[0]
            db.execute("""INSERT INTO youtube_matches
                (song_id,video_id,title,artist,album,duration_seconds,confidence,type)
                VALUES (?,?,?,?,?,?,?,?)""", (song_id, video, ranked["title"], ranked.get("artist"),
                ranked.get("album"), ranked.get("duration_seconds"), ranked["confidence"], ranked.get("type")))
        repo.select_candidate(song_id, video)
        self.reply(True)

    def audio(self, db, song_id):
        row = db.execute("SELECT path FROM songs WHERE id=? AND active=1", (song_id,)).fetchone()
        if not row:
            return self.reply("Missing track", 404)
        path = Path(row["path"]).resolve()
        root = Path(self.server.config.library_path).expanduser().resolve()
        if not path.is_relative_to(root) or path.suffix.lower() != ".mp3" or not path.is_file():
            return self.reply("Audio unavailable", 404)
        size = path.stat().st_size
        span = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        start = int(span[1]) if span else 0
        end = min(size - 1, int(span[2])) if span and span[2] else size - 1
        if start > end:
            return self.reply("Invalid range", 416)
        with path.open("rb") as audio:
            self.send_response(206 if span else 200)
            if span:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(end-start+1))
            self.end_headers()
            audio.seek(start)
            while audio.tell() <= end:
                chunk = audio.read(min(65536, end-audio.tell()+1))
                if not chunk:
                    break
                self.wfile.write(chunk)


def serve(port):
    with ThreadingHTTPServer(("127.0.0.1", port), ReviewHandler) as server:
        server.config = load_config()
        initialize_database(server.config.database_path)
        server.job = ImportJob(server.config.database_path)
        print(f"Review at http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
        server.serve_forever()
