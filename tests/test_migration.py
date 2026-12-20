import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path

from mma.database.db import initialize_database, get_connection
from mma.services.migration import destinations, selected_tracks, save_membership
from mma.services.web_import import ImportJob
from mma.providers.youtube_music_provider import ServiceError


class Migration(unittest.TestCase):
    def test_scope_and_membership(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "test.db"
        initialize_database(path)
        with closing(get_connection(path)) as db:
            for i, video in enumerate(["a","a","b"], 1):
                db.execute("INSERT INTO songs(id) VALUES (?)", (i,))
                db.execute("INSERT INTO youtube_matches(song_id,video_id,selected) VALUES (?,?,1)", (i,video))
            db.executemany("INSERT INTO destinations VALUES (?,?)", [("a","Rock"),("a","Pop")])
            db.execute("INSERT INTO playlists VALUES ('Rock','PL1')")
            self.assertEqual(list(selected_tracks(db,"Rock",True)), ["a"])
            self.assertEqual(list(selected_tracks(db,"Rock",False)), ["a","b"])
            with self.assertRaises(ServiceError):
                ImportJob(path).prepare(db,"Roc",True)
            save_membership(db,"PL1",["a"])
            self.assertEqual(sum(bool(t["checked"]) for t in destinations(db)["a"]),1)
            save_membership(db,"PL1",[])
            self.assertFalse(any(t["checked"] for t in destinations(db)["a"]))
