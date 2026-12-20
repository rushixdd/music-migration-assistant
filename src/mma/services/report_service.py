import csv
from contextlib import closing
from datetime import datetime
from pathlib import Path

from mma.services.migration import destinations
from mma.config import load_config
from mma.database.db import get_connection


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_report():
    config = load_config()
    folder = Path(config.reports_path)
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / f"matches-{datetime.now():%Y%m%d-%H%M%S-%f}.csv"
    with closing(get_connection(config.database_path)) as db:
        plans = destinations(db)
        rows = db.execute("""
            SELECT CASE WHEN m.selected=1 THEN 'Selected'
                        WHEN s.review_state!='' THEN s.review_state
                        WHEN m.id IS NULL THEN 'No results' ELSE 'Review' END AS status,
                   s.filename, s.artist, s.title, round(s.duration) AS seconds,
                   m.artist AS youtube_artist, m.title AS youtube_title,
                   m.type AS youtube_type, m.duration_seconds AS youtube_seconds, m.confidence,
                   'https://music.youtube.com/watch?v=' || m.video_id AS url, s.path, s.size, CASE WHEN m.selected THEN m.video_id END AS chosen
            FROM songs s LEFT JOIN youtube_matches m ON m.id=(
                SELECT id FROM youtube_matches WHERE song_id=s.id AND NOT EXISTS (SELECT 1 FROM rejected_matches r WHERE r.song_id=youtube_matches.song_id AND r.video_id=youtube_matches.video_id)
                ORDER BY selected DESC, CASE WHEN type='song' THEN 0 ELSE 1 END, confidence DESC, id LIMIT 1
            ) WHERE s.active=1 ORDER BY status, s.filename
        """)
        with path.open("x", newline="", encoding="utf-8-sig") as out:
            writer = csv.writer(out)
            writer.writerow([col[0] for col in rows.description]+["destinations", "membership_checks_utc"])
            for row in rows:
                targets = plans.get(row["chosen"], [])
                names = " | ".join(t["name"] for t in targets)
                checks = " | ".join(f"{t['name']} {t['checked']}" for t in targets if t["checked"])
                writer.writerow([safe_cell(cell) for cell in (*row, names, checks)])
    return path
