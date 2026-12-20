from contextlib import closing

import typer

from mma.services.migration import save_membership, selected_tracks
from mma.config import load_config
from mma.database.db import get_connection, initialize_database
from mma.providers.youtube_music_provider import ServiceError, Session, authenticated, call


def members(client, playlist_id):
    data = call(client.get_playlist, playlist_id, limit=None, read=True)
    if not isinstance(data.get("tracks"), list) or data.get("owned") is not True:
        raise ServiceError("Cannot read this playlist or verify ownership.")
    return {track.get("videoId") for track in data["tracks"] if track.get("isAvailable") is not False}


def export_playlist(name, apply=False, playlist_id=None, *, database=None, progress=None, expected=None, assigned_only=False):
    name = name.strip()
    if not name or "<" in name or ">" in name:
        raise typer.BadParameter("Provide a valid playlist name.")
    path = database or load_config().database_path
    initialize_database(path)
    with closing(get_connection(path)) as db:
        videos = selected_tracks(db, name, assigned_only)
        saved = db.execute("SELECT playlist_id FROM playlists WHERE name=?", (name,)).fetchone()
        if saved and saved[0] and playlist_id and saved[0] != playlist_id:
            raise ServiceError("This name is already linked to another playlist.")
        target = playlist_id or (saved and saved[0])
        if expected is not None and expected != (list(videos), target):
            raise ServiceError("Selections or destination changed. Preview again.")
        typer.echo(f"{name} ({target or 'new private playlist'}), {len(videos)} unique selections")
        if not apply or not videos:
            for video, (title, artist, _) in videos.items():
                typer.echo(f"{video}  {artist or '?'} - {title}")
            typer.echo("No YouTube changes made.")
            return

        with Session() as session:
            client = authenticated(session)
            if target:
                existing = members(client, target)
                save_membership(db, target, existing)
            else:
                if saved:
                    raise ServiceError("Previous creation is unconfirmed. Check YouTube and supply --playlist-id.")
                # Reserve the name before sending a non-idempotent request.
                with db:
                    if not db.execute("INSERT OR IGNORE INTO playlists VALUES (?, '')", (name,)).rowcount:
                        raise ServiceError("Playlist creation already started.")
                target = call(client.create_playlist, name, "Music Migration Assistant", privacy_status="PRIVATE")
                if not isinstance(target, str) or not target:
                    raise ServiceError("Creation unconfirmed. Check YouTube before resuming.")
                existing = set()
            typer.echo(f"https://music.youtube.com/playlist?list={target}")
            with db:
                db.execute("INSERT OR REPLACE INTO playlists VALUES (?, ?)", (name, target))
            pending = [video for video in videos if video not in existing]
            if progress:
                progress(target, len(videos)-len(pending))
            for start in range(0, len(pending), 50):
                batch = pending[start:start+50]
                result = call(client.add_playlist_items, target, videoIds=batch, duplicates=True)
                if not isinstance(result, dict) or result.get("status") != "STATUS_SUCCEEDED":
                    raise ServiceError("Playlist update unconfirmed. Rerun to check membership.")
                if progress:
                    progress(target, len(videos)-len(pending)+start+len(batch))
            if pending:
                confirmed = members(client, target)
                save_membership(db, target, confirmed)
                missing = set(videos) - confirmed
                if missing:
                    raise ServiceError(f"{len(missing)} selections remain unverified. Check availability and rerun.")
            typer.echo(f"Verified {len(videos)} selections, {len(videos)-len(pending)} already present.")
