import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mma.database.db import initialize_database
from mma.services.web_import import ImportJob


class Resume(unittest.TestCase):
    @patch("mma.services.playlist_service.authenticated")
    def test_resume(self, auth):
        path = str(Path(self.enterContext(TemporaryDirectory())) / "test.db")
        initialize_database(path)
        videos = [str(i) for i in range(51)]
        with closing(sqlite3.connect(path)) as db:
            for i in videos:
                db.execute("INSERT INTO songs(id,path) VALUES (?,?)", (i,i))
                db.execute("INSERT INTO youtube_matches(song_id,video_id,selected) VALUES (?,?,1)", (i,i))
            db.commit()
        job = ImportJob(path)
        job.run("Test", videos[:-1], None)
        self.assertEqual(job.state["phase"], "error")
        auth.assert_not_called()
        client = auth.return_value
        client.create_playlist.return_value = "PLtest"
        ok = {"status":"STATUS_SUCCEEDED"}
        client.add_playlist_items.side_effect = [ok, {}, ok]
        job.run("Test", videos, None)
        self.assertEqual(job.state["phase"], "error")
        self.assertEqual(job.state["done"], 50)
        client.get_playlist.side_effect = [
            {"owned":True, "tracks":[{"videoId":v} for v in videos[:n]]} for n in (50,51)
        ]
        job.run("Test", videos, "PLtest")
        self.assertEqual(job.state["phase"], "complete")
        client.add_playlist_items.assert_called_with("PLtest", videoIds=["50"], duplicates=True)
        client.create_playlist.assert_called_once()
