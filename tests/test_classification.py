import json
import sqlite3
import unittest
from unittest.mock import patch

from mma.services.classification import approve, decade, preview


class Classification(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE songs(id,filename,album,year,genre,title,active,review_state);
            CREATE TABLE youtube_matches(song_id,video_id,title,album,artist,type,selected);
            CREATE TABLE destinations(video_id,name,PRIMARY KEY(video_id,name));
            CREATE TABLE playlists(name,playlist_id);
            CREATE TABLE playlist_checks(playlist_id,video_id,checked_at);
            INSERT INTO songs VALUES(1,'A.mp3','Film (2012)',2012,'Bollywood','A',1,'');
            INSERT INTO songs VALUES(2,'B.mp3','Film',2012,'Bollywood','A',1,'');
            INSERT INTO youtube_matches VALUES(1,'a','A','Film','Singer','song',1);
            INSERT INTO youtube_matches VALUES(2,'a','A','Film','Singer','song',1);
        """)
        cache = patch("mma.services.classification.read_cache", side_effect=lambda p:
                      {"a":2012} if p.name=="catalog-years.json" else {})
        cache.start()
        self.addCleanup(cache.stop)

    def test_copies_and_manual_override(self):
        item, = preview(self.db)["items"]
        self.assertEqual(item["level"],"High")
        self.assertEqual(item["picks"],[decade(2012)])
        self.assertEqual(len(item["files"]),2)
        approve(self.db,{"a":dict(names=["Custom","Other"],original=item["picks"],level="High")})
        self.assertFalse(preview(self.db)["items"])
        with self.assertRaises(ValueError):
            approve(self.db,{"a":dict(names=["Overwrite"],original=item["picks"],level="High")})
        self.assertEqual(self.db.execute("SELECT count(*) FROM destinations").fetchone()[0],2)

    def test_early_decades(self):
        for start in (1950, 1960):
            expected = f"{start}s Bollywood Songs ({start}\u2013{start+9})"
            for year in (start, start+9):
                self.db.execute("UPDATE songs SET year=?,album='Film'", (year,))
                with patch("mma.services.classification.read_cache", side_effect=lambda p:
                           {"a":year} if p.name=="catalog-years.json" else {}):
                    result = preview(self.db)
                    self.assertIn(expected, result["names"])
                    self.assertEqual(result["items"][0]["picks"], [expected])
                    self.assertEqual(result["items"][0]["level"], "High")

    def test_non_film_examples_override_bollywood_tags(self):
        for video in ("R7JjuceJzFY", "xoWjZvAkD1M", "C_sz8xoZgbo"):
            self.db.execute("UPDATE youtube_matches SET video_id=?", (video,))
            item, = preview(self.db)["items"]
            self.assertEqual(item["picks"], ["Desi Pop \u2022 Non-Film Songs"])

    def test_before_1950(self):
        self.db.execute("UPDATE songs SET year=1949,album='Film'")
        with patch("mma.services.classification.read_cache", return_value={}):
            result = preview(self.db)
            self.assertNotIn(decade(1940), result["names"])
            self.assertFalse(result["items"][0]["picks"])

    def test_conflict_and_remix(self):
        self.db.execute("UPDATE songs SET year=1998 WHERE id=2")
        item, = preview(self.db)["items"]
        self.assertFalse(item["picks"])
        self.db.execute("UPDATE youtube_matches SET title='A Remix'")
        item, = preview(self.db)["items"]
        self.assertEqual(item["level"],"Review")
        self.assertEqual(item["picks"],["Bollywood Remix"])

    def test_stale_rolls_back_all(self):
        pick = dict(names=["New"],original=[decade(2012)],level="High")
        with self.assertRaises(ValueError):
            approve(self.db,{"a":pick,"missing":pick})
        self.assertFalse(self.db.execute("SELECT * FROM destinations").fetchall())

    def test_retiring_source(self):
        with patch("mma.services.classification.examples",return_value=(
                {"a":{"Original bollywood songs","Truck driver core","rare gems"}},set(),3)):
            self.db.execute("UPDATE songs SET genre=NULL")
            self.assertEqual(preview(self.db)["items"][0]["picks"],[decade(2012)])
