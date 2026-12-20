import json
import re
from contextlib import closing
from pathlib import Path

from mma.config import load_config
from mma.database.db import get_connection
from mma.providers.youtube_music_provider import YoutubeMusicProvider, call


def read_cache(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}


def refresh_catalog():
    config = load_config()
    path = Path(config.database_path).parent / "catalog-years.json"
    years = read_cache(path)
    with closing(get_connection(config.database_path)) as db, closing(YoutubeMusicProvider()) as provider:
        ids = [r[0] for r in db.execute("""
            SELECT DISTINCT m.video_id FROM youtube_matches m JOIN songs s ON s.id=m.song_id
            WHERE selected AND active AND m.type='song'
        """) if r[0] not in years]
        for start in range(0, len(ids), 80):
            batch = ids[start:start+80]
            data = call(provider.client._send_request, "music/get_queue", {"videoIds":batch}, read=True)
            for entry in data.get("queueDatas", []):
                item = entry.get("content", {}).get("playlistPanelVideoRenderer", {})
                video = item.get("videoId")
                runs = item.get("longBylineText", {}).get("runs") or []
                if video in batch and runs and re.fullmatch(r"(19|20)\d{2}", runs[-1].get("text","")):
                    years[video] = int(runs[-1]["text"])
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(years), encoding="utf8")
            temp.replace(path)
    print(f"Catalog years cached: {len(years)}")
