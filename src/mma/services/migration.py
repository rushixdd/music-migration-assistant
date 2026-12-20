from datetime import datetime, timezone


def destinations(db):
    result = {}
    for video, name, checked in db.execute("""
        SELECT d.video_id,d.name,c.checked_at FROM destinations d
        LEFT JOIN playlists p ON p.name=d.name
        LEFT JOIN playlist_checks c ON c.playlist_id=p.playlist_id AND c.video_id=d.video_id
        ORDER BY d.name COLLATE NOCASE
    """):
        result.setdefault(video, []).append(dict(name=name, checked=checked))
    return result


def save_membership(db, playlist_id, videos):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db:
        db.execute("DELETE FROM playlist_checks WHERE playlist_id=?", (playlist_id,))
        db.executemany("INSERT INTO playlist_checks VALUES (?,?,?)",
                       ((playlist_id, video, timestamp) for video in set(videos) if video))


def selected_tracks(db, name, assigned_only):
    rows = db.execute("""
        SELECT m.video_id, m.title, m.artist, m.type FROM youtube_matches m
        JOIN songs s ON s.id=m.song_id WHERE s.active=1 AND m.selected=1
        AND (?=0 OR EXISTS (SELECT 1 FROM destinations d
            WHERE d.video_id=m.video_id AND d.name=?)) ORDER BY s.id
    """, (int(assigned_only), name))
    videos = {}
    for video, title, artist, kind in rows:
        videos.setdefault(video, [title, artist, kind])
    return videos
