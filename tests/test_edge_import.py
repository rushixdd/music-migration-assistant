import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from mma.config import AppConfig
from mma.database.db import initialize_database, get_connection
from mma.services.edge_import import ServiceError, run_batch
from mma.services.web_import import ImportJob


class EdgeTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        path = str(folder / "test.db")
        initialize_database(path)
        self.config = AppConfig(database_path=path, reports_path=str(folder))
        self.job = ImportJob(path)
        self.db = self.enterContext(closing(get_connection(path)))
        self.first, self.second = "abcdefghijk", "12345678901"
        with self.db:
            for i, video in enumerate([self.first, self.second, self.first], 1):
                self.db.execute("INSERT INTO songs(path,title,filename) VALUES (?, 't','f')", (str(i),))
                self.db.execute("INSERT INTO youtube_matches(song_id,video_id,selected,confidence) VALUES (?,?,1,90)", (i, video))
                self.db.execute("INSERT OR IGNORE INTO destinations VALUES (?, 'Mix')", (video,))
        self.edge = Mock()
        self.items = [{"id":"PLtest", "name":"Mix"}]
        self.edge.library.return_value = self.items
        self.remote = [self.first]
        self.edge.tracks.side_effect = lambda *_: self.remote.copy()
        self.enterContext(patch("mma.services.edge_import.time.sleep"))

    def batch(self, plan=None, create=False):
        return run_batch(self.config, self.job, plan, create, lambda: None, self.edge)

    def test_resume_after_lost_response(self):
        plan = self.batch()
        self.assertEqual(plan[0]["missing"], [self.second])
        self.edge.add.assert_not_called()

        def save(target, name, video, count):
            self.assertEqual(count, len(self.remote))
            self.remote.append(video)
            raise ServiceError("disconnected")

        self.edge.add.side_effect = save
        with self.assertRaisesRegex(ServiceError, "disconnected"):
            self.batch(plan)
        self.batch(self.batch())
        self.edge.add.assert_called_once()
        self.assertEqual(self.db.execute("SELECT count(*) FROM playlist_checks").fetchone()[0], 2)

    def test_confirmation_and_pause(self):
        self.items.clear()
        plan = self.batch()
        self.job.edge_plan = ("expected", plan)
        with self.assertRaisesRegex(ServiceError, "expired"):
            self.job.edge(self.config, dict(action="apply", token="wrong", create=True))
        with self.assertRaisesRegex(ServiceError, "Confirm creation"):
            self.job.edge(self.config, dict(action="apply", token="expected"))
        self.job.edge(self.config, dict(action="pause"))
        with patch("mma.services.edge_import.Edge", return_value=self.edge):
            self.job.run_edge(self.config, plan, True)
        self.assertIn("Paused", self.job.state["message"])
        self.edge.create.assert_not_called()

    def test_recover_created_playlist_after_interruption(self):
        with self.db:
            self.db.execute("INSERT INTO playlists VALUES ('Mix', '')")
        self.remote.append(self.second)
        self.batch(self.batch())
        self.edge.create.assert_not_called()
        self.assertEqual(self.db.execute("SELECT playlist_id FROM playlists").fetchone()[0], "PLtest")

    def test_creation(self):
        self.items.clear()
        plan = self.batch()
        with self.assertRaisesRegex(ServiceError, "not confirmed"):
            self.batch(plan)
        self.edge.create.assert_not_called()
        self.remote.clear()
        self.edge.create.return_value = "PLnew"
        self.edge.add.side_effect = lambda t, n, v, c: self.remote.append(v)
        self.batch(plan, True)
        self.assertEqual(self.remote, [self.first, self.second])
        self.edge.create.assert_called_once_with("Mix")

    def test_stale_and_ambiguous(self):
        plan = self.batch()
        self.items.append({"id":"PLother", "name":"mix"})
        with self.assertRaisesRegex(ServiceError, "Ambiguous"):
            self.batch()
        with self.db:
            self.db.execute("DELETE FROM destinations WHERE video_id=?", (self.first,))
        with self.assertRaisesRegex(ServiceError, "Assignments changed"):
            self.batch(plan)
        self.edge.add.assert_not_called()

    def test_incomplete_read_and_false_success(self):
        self.edge.tracks.side_effect = ServiceError("Incomplete playlist read (1 of 2)")
        plan = self.batch()
        self.assertTrue(plan[0]["blocked"])
        self.batch(plan)
        self.edge.add.assert_not_called()
        self.edge.tracks.side_effect = lambda *_: self.remote.copy()
        with self.assertRaisesRegex(ServiceError, "Unexpected membership"):
            self.batch(self.batch())
