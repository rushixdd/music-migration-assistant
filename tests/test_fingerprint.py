import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mma.database.db import get_connection, initialize_database
from mma.providers.youtube_music_provider import ServiceError
from mma.repositories.match_repository import MatchRepository
from mma.services.fingerprint_service import audio_groups, identify, lookup


def recording(title, score):
    return {"score": score, "recordings": [{"id": title, "title": title,
                                            "artists": [{"name": "Band"}]}]}


class Fingerprints(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "songs.db"
        initialize_database(path)
        self.db = self.enterContext(closing(get_connection(path)))
        for i, duration in enumerate([180, 182, 190, 182], 1):
            self.db.execute("INSERT INTO songs(id,path,duration) VALUES (?,?,?)",
                            (i, str(i), duration))
            self.db.execute("INSERT INTO fingerprints(song_id,fingerprint) VALUES (?,?)",
                            (i, "same" if i < 4 else "different"))
        self.db.commit()

    def test_concurrent_selection(self):
        repo = MatchRepository(self.db)
        self.db.execute("INSERT INTO youtube_matches(song_id,video_id,selected) VALUES (1,'manual',1)")
        self.db.commit()
        self.assertFalse(repo.save_candidates(1, [{"video_id": "late"}]))
        self.assertEqual(repo.get_candidates(1)[0]["video_id"], "manual")

    def test_duration_guard(self):
        matches = audio_groups(self.db)
        self.assertEqual(matches[1], [2])
        self.assertFalse(matches.get(3))
        self.assertFalse(matches.get(4))

    def test_ambiguous(self):
        data = {"status": "ok", "results": [recording("One", .99), recording("Two", .98)]}
        self.assertEqual(identify(data)[0], "uncertain")
        data["results"] = [recording("One", .85)]
        self.assertEqual(identify(data)[0], "uncertain")

    @patch("mma.services.fingerprint_service.time.sleep")
    @patch("requests.Session.post")
    def test_lookup_scope_and_cache(self, post, sleep):
        self.db.execute("INSERT INTO youtube_matches(song_id,video_id,selected) VALUES (1,'v',1)")
        self.db.execute("UPDATE songs SET review_state='Skipped' WHERE id=2")
        self.db.execute("UPDATE songs SET active=0 WHERE id=3")
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"status":"ok","results":[recording("Song", .98)]}
        lookup(self.db, "test")
        lookup(self.db, "test")
        post.assert_called_once()
        self.assertEqual(post.call_args.kwargs["data"]["fingerprint"], "different")
        self.assertEqual(self.db.execute("SELECT title FROM fingerprints WHERE song_id=4").fetchone()[0], "Song")

    @patch("mma.services.fingerprint_service.time.sleep")
    @patch("requests.Session.post")
    def test_rate_limit(self, post, sleep):
        post.return_value.status_code = 429
        with self.assertRaises(ServiceError):
            lookup(self.db, "test")
        post.assert_called_once()
        self.assertEqual(self.db.execute("SELECT count(status) FROM fingerprints").fetchone()[0], 0)
