"""Local Edge importer. No AI or browser credential export."""
import csv
import json
import os
import re
import sqlite3
import subprocess
import time
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

from mma.database.db import get_connection
from mma.providers.youtube_music_provider import ServiceError
from mma.services.migration import save_membership
from mma.services.web_import import backup

ALIASES = {"Desi Pop \u2022 Non-Film Songs": "Desi Pop \u2022 Non-Film"}
PLAYLIST_ID = re.compile(r"PL[a-zA-Z0-9_-]+")
VIDEO_ID = re.compile(r"[a-zA-Z0-9_-]{11}")


class Edge:
    def request(self, action, **kwargs):
        if os.name != "nt":
            raise ServiceError("Edge import requires Windows and Microsoft Edge.")
        script = Path(__file__).parents[1] / "providers" / "edge.ps1"
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script)],
                input=json.dumps(dict(action=action, **kwargs)) + "\n",
                capture_output=True, text=True, encoding="utf-8", timeout=180,
                creationflags=subprocess.CREATE_NO_WINDOW, check=True,
            )
            data = json.loads(result.stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            raise ServiceError("Edge helper failed or timed out. Check Edge and preview again.") from None
        if not isinstance(data, dict):
            raise ServiceError("Unrecognized browser response.")
        if "error" in data:
            raise ServiceError(data["error"])
        return data

    def library(self):
        return self.request("library")["items"]

    def tracks(self, target, name):
        for attempt in range(3):
            try:
                data = self.request("tracks", id=target, name=name)
                videos = data["videos"]
                if not isinstance(videos, list) or len(videos) != data["total"] or not all(
                        VIDEO_ID.fullmatch(v) for v in videos):
                    raise ServiceError("Could not account for every playlist entry.")
                return videos
            except ServiceError as exc:
                if attempt == 2 or "Page not ready" not in str(exc):
                    raise
                time.sleep(5 * 2**attempt)

    def create(self, name):
        return self.request("create", name=name)["id"]

    def add(self, target, name, video, count):
        if not self.request("add", id=target, name=name, video=video, count=count).get("submitted"):
            raise ServiceError("Save not confirmed. Preview again.")


def assignments(db):
    groups = defaultdict(list)
    for name, video in db.execute("""
        SELECT d.name,d.video_id FROM destinations d
        JOIN youtube_matches m ON d.video_id=m.video_id AND m.selected=1
        JOIN songs s ON s.id=m.song_id AND s.active=1 AND s.review_state=''
        GROUP BY d.name,d.video_id ORDER BY d.name, min(s.id)
    """):
        if not VIDEO_ID.fullmatch(video) or not name.strip() or len(name)>100 or re.search(r"[<>\r\n]", name):
            raise ServiceError("Invalid assigned playlist name or track ID.")
        groups[name].append(video)
    if not groups:
        raise ServiceError("No assigned selections.")
    return dict(groups)


def resolve(db, groups, library):
    linked = dict(db.execute("SELECT name,playlist_id FROM playlists"))
    result = []
    used = set()
    for name, ids in groups.items():
        alternatives = {name.casefold(), ALIASES.get(name, name).casefold()}
        matches = [r for r in library if r["name"].casefold() in alternatives]
        if len(matches)>1:
            raise ServiceError(f"Ambiguous playlist name: {name}. Resolve duplicates first.")
        dest = matches[0] if matches else {"id": None, "name": ALIASES.get(name, name)}
        target = dest["id"]
        if name in linked and (not target or (linked[name] and linked[name] != target)):
            raise ServiceError(f"Missing or changed playlist link for {name}. Check the signed-in account.")
        if target is not None and not PLAYLIST_ID.fullmatch(target):
            raise ServiceError("Invalid playlist ID.")
        if dest["name"].casefold() in used:
            raise ServiceError(f"Two assignments resolve to {dest['name']}. Merge them first.")
        used.add(dest["name"].casefold())
        result.append(dict(local=name, name=dest["name"], id=target, videos=ids))
    return result


def preview(db, browser, update, stop):
    groups = assignments(db)
    plan = resolve(db, groups, browser.library())
    for index, row in enumerate(plan):
        stop()
        update(message=f"Checking {index+1}/{len(plan)} - {row['name']}")
        try:
            row["existing"] = browser.tracks(row["id"], row["name"]) if row["id"] else []
        except ServiceError as exc:
            if not str(exc).startswith("Incomplete playlist read"):
                raise
            row.update(blocked=str(exc), existing=[], missing=[])
            update(done=index+1, total=len(plan))
            continue
        row["missing"] = [v for v in row["videos"] if v not in row["existing"]]
        update(done=index+1, total=len(plan))
    return plan


def check_inputs(db, plan):
    if assignments(db) != {row["local"]: row["videos"] for row in plan}:
        raise ServiceError("Assignments changed. Preview again.")


def apply_plan(db, plan, browser, update, stop, allow_create, log):
    check_inputs(db, plan)
    if any(not row["id"] for row in plan) and not allow_create:
        raise ServiceError("Private playlist creation was not confirmed.")
    live = resolve(db, assignments(db), browser.library())
    if [(x["name"], x["id"]) for x in live] != [(x["name"], x["id"]) for x in plan]:
        raise ServiceError("Library changed. Preview again.")
    backup(db)
    done = 0
    for row in plan:
        if row.get("blocked"):
            continue
        stop()
        check_inputs(db, plan)
        name, target, videos = row["name"], row["id"], row["videos"]
        update(message=f"Checking {name}", target=target)
        if not target:
            # Persist intent before the write. Never repeat an uncertain creation.
            with db:
                db.execute("INSERT INTO playlists VALUES (?, '')", (row["local"],))
            target = browser.create(name)
            if not PLAYLIST_ID.fullmatch(target):
                raise ServiceError("Creation unconfirmed. Inspect the library.")
            with db:
                db.execute("UPDATE playlists SET playlist_id=? WHERE name=?", (target, row["local"]))
        current = browser.tracks(target, name)
        if (set(videos) & set(row["existing"])) - set(current):
            raise ServiceError(f"Previously present tracks disappeared from {name}. Preview again.")
        with db:
            db.execute("INSERT INTO playlists VALUES (?,?) ON CONFLICT(name) DO UPDATE SET playlist_id=excluded.playlist_id",
                       (row["local"], target))
        save_membership(db, target, current)
        missing = [v for v in videos if v not in current]
        for video in videos:
            if video in current:
                log(name, target, video, "already present")
        done += len(videos)-len(missing)
        update(done=done, target=target)
        for start in range(0,len(missing),10):
            batch = missing[start:start+10]
            for offset,video in enumerate(batch):
                stop()
                check_inputs(db, plan)
                update(message=f"{name} - saving {start+offset+1}/{len(missing)}")
                log(name, target, video, "attempt")
                browser.add(target, name, video, len(current)+offset)
                log(name, target, video, "submitted")
                time.sleep(1)
            update(message=f"Verifying {name}")
            refreshed = browser.tracks(target, name)
            save_membership(db, target, refreshed)
            for video in batch:
                log(name, target, video, "verified" if video in refreshed else "unconfirmed")
            if not set(current+batch).issubset(refreshed) or len(refreshed)!=len(current)+len(batch):
                raise ServiceError(f"Unexpected membership in {name}. Preview again to resume.")
            current = refreshed
            done += len(batch)
            update(done=done)
    check_inputs(db, plan)


def run_batch(config, job, plan, allow_create, stop, browser=None):
    browser = browser or Edge()
    folder = Path(config.reports_path)
    folder.mkdir(parents=True, exist_ok=True)
    mode = "import" if plan else "preview"
    path = folder / f"edge-{mode}-{datetime.now():%Y%m%d-%H%M%S-%f}.csv"
    with closing(sqlite3.connect(str(config.database_path)+".edge-lock",timeout=0)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise ServiceError("Another Edge import is running.") from None
        with closing(get_connection(config.database_path)) as db, path.open("x",encoding="utf-8-sig",newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["destination","playlist_id","video_id","status","time"])
            job.update(report=str(path))
            def log(name, target, video, status):
                safe = "'"+name if name.lstrip().startswith(("=", "+", "-", "@")) else name
                writer.writerow([safe,target,video,status,datetime.now().isoformat(timespec="seconds")])
                file.flush()
            if plan is None:
                plan = preview(db,browser,job.update,stop)
                for row in plan:
                    for video in row["videos"]:
                        status = "missing" if video in row["missing"] else "already present"
                        log(row["name"], row["id"], video, row.get("blocked", status))
                return plan
            apply_plan(db,plan,browser,job.update,stop,allow_create,log)
