import json
import unittest
from unittest.mock import patch

import typer
from typer.testing import CliRunner
from ytmusicapi import setup

from mma.cli import app
from mma.services.auth_service import curl_headers


class CurlTests(unittest.TestCase):
    def test_bash(self):
        text = """curl 'https://music.youtube.com/youtubei/v1/browse?test=1' \\
        -H 'Authorization: fake' -H 'X-Goog-AuthUser: 0' \\
        -b 'a=one; b=two' --data-raw '{"ignore": "private"}'"""
        config = json.loads(setup(headers_raw=curl_headers(text)))
        self.assertEqual(config["cookie"], "a=one; b=two")
        self.assertNotIn("private", str(config))

    def test_chrome_cmd(self):
        text = """curl ^"https://music.youtube.com/youtubei/v1/browse?test=1^&key=2^" ^
          -H ^"authorization: fake^" ^
          -H ^"x-goog-authuser: 0^" ^
          -H ^"cookie: fake=1; test=2^" ^
          --data-raw ^"^{^\\^"test^\\^":true^}^" """
        self.assertIn("cookie: fake=1; test=2", curl_headers(text))

    def test_invalid_origin(self):
        with self.assertRaises(typer.BadParameter):
            curl_headers("curl https://music.youtube.com.example/youtubei/v1/browse")

    @patch("mma.services.auth_service.authenticated")
    @patch("mma.services.auth_service.AUTH_FILE")
    def test_pipe(self, path, verify):
        text = ("curl 'https://music.youtube.com/youtubei/v1/browse' "
                "-H 'authorization: fake' -H 'x-goog-authuser: 0' -b 'demo=secret'")
        runner = CliRunner()
        result = runner.invoke(app, ["authenticate", "--curl"], input=text)
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn("secret", result.output)
        verify.assert_called_once()
        path.with_suffix.return_value.replace.assert_called_once()
        result = runner.invoke(app, ["authenticate", "--curl"], input=text.split(" -b")[0])
        self.assertNotEqual(result.exit_code, 0)
        path.with_suffix.return_value.replace.assert_called_once()
