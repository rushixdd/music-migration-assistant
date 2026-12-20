import secrets
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Event, Lock, Thread

from mma.services.migration import selected_tracks
from mma.database.db import get_connection
from mma.providers.youtube_music_provider import ServiceError
from mma.services.playlist_service import export_playlist


def backup(db):
    folder = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / f"review-{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    with closing(sqlite3.connect(dest)) as copy:
        db.backup(copy)
        if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ServiceError("Backup verification failed.")
    return str(dest)


class ImportJob:
    def __init__(self, path):
        self.path = path
        self.lock = Lock()
        self.edge_plan = None
        self.edge_stop = Event()
        self.preview = None
        self.state = {"phase": "idle"}

    def prepare(self, db, name, assigned_only=False):
        name = name.strip()
        if not 1 <= len(name) <= 100 or any(c in name for c in "<>"):
            raise ValueError
        saved = db.execute("SELECT playlist_id FROM playlists WHERE name=?", (name,)).fetchone()
        if saved and not saved[0]:
            raise ServiceError("Creation unconfirmed. Check YouTube and reconnect with music playlist --playlist-id.")
        target = saved[0] if saved else None
        videos = selected_tracks(db, name, assigned_only)
        if not videos:
            if assigned_only:
                raise ServiceError("No tracks assigned to this exact playlist name.")
            raise ServiceError("Select at least one track first.")
        token = secrets.token_urlsafe()
        with self.lock:
            self.preview = (token, name, list(videos), target, assigned_only)
        return dict(token=token, name=name, target=target, videos=list(videos.values()))

    def start(self, token):
        with self.lock:
            if self.state["phase"] == "running" or not self.preview or token != self.preview[0]:
                raise ServiceError("Import busy or preview expired. Preview again.")
            self.edge_plan = None
            _, name, videos, target, assigned_only = self.preview
            self.preview = None
            self.state = dict(phase="running", name=name, target=target, done=0,
                              total=len(videos), message="Backing up and checking account...")
            Thread(target=self.run, args=(name, videos, target, assigned_only), daemon=True).start()

    def update(self, **values):
        with self.lock:
            self.state = {**self.state, **values}

    def run(self, name, videos, target, assigned_only=False):
        def progress(playlist, done):
            self.update(target=playlist, done=done,
                        message="Verifying playlist..." if done == len(videos) else "Adding missing videos...")

        try:
            with closing(get_connection(self.path)) as db:
                backup(db)
            export_playlist(name, apply=True, database=self.path, expected=(videos, target), progress=progress, assigned_only=assigned_only)
            self.update(phase="complete", message="Playlist verified.")
        except ServiceError as exc:
            self.update(phase="error", message=str(exc))
        except Exception:
            self.update(phase="error", message="Import stopped. Check the database and preview again.")

    def edge(self, config, body):
        action = body["action"]
        with self.lock:
            if action == "pause":
                self.edge_stop.set()
                return
            if self.state["phase"] == "running":
                raise ServiceError("Another import or preview is running.")
            plan = None
            create = body.get("create") is True
            if action == "apply":
                if not self.edge_plan or self.edge_plan[0] != body.get("token"):
                    raise ServiceError("Preview expired. Check Edge again.")
                plan = self.edge_plan[1]
                if not create and any(not row["id"] for row in plan):
                    raise ServiceError("Confirm creation of the missing private playlists first.")
            elif action != "preview":
                raise ValueError
            self.edge_plan = self.preview = None
            self.edge_stop.clear()
            total = sum(len(r["videos"]) for r in plan if not r.get("blocked")) if plan else 0
            self.state = dict(phase="running", name="Edge import" if plan else "Edge preview",
                              edge=True, done=0, total=total, message="Checking signed-in Edge library...")
            Thread(target=self.run_edge, args=(config,plan,create), daemon=True).start()

    def run_edge(self, config, plan, create):
        from mma.services.edge_import import run_batch
        def stop():
            if self.edge_stop.is_set():
                raise ServiceError("Paused. Run a fresh preview to resume.")
        try:
            rows = run_batch(config, self, plan, create, stop)
            if rows is None:
                self.update(phase="complete",message=f"Import verified. {sum(bool(r.get('blocked')) for r in plan)} playlists skipped due to incomplete reads.")
                return
            token = secrets.token_urlsafe()
            summary = [dict(name=r["name"], local=r["local"], id=r["id"],
                            blocked=r.get("blocked"), assigned=len(r["videos"]), missing=len(r["missing"])) for r in rows]
            with self.lock:
                self.edge_plan = (token,rows)
                self.state = {**self.state, "phase":"ready","token":token,"rows":summary,
                              "message":"Read-only preview complete. Review all destinations before importing."}
        except ServiceError as exc:
            self.update(phase="error",message=str(exc))
        except Exception as exc:
            self.update(phase="error",message=f"Stopped ({type(exc).__name__}). Check Edge and run preview again.")
