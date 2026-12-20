"""Offline release tests. Never call systemd or change a real deployment."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call

import fetch_site
import update


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        self.old = "1" * 40
        self.new = "2" * 40
        releases = root / "releases"
        self.live = releases / self.old
        self.live.mkdir(parents=True)
        (root / "current").symlink_to(self.live)
        src = root / "candidate/web_demo/static"
        (src / "src").mkdir(parents=True)
        (src / "speaking.html").write_text('<div class="record">')
        (src / "src/speaking.js").write_text("Речь распознаётся на этом компьютере.")
        (root / "candidate/Audio").mkdir()
        for key, value in dict(ROOT=root, RELEASES=releases, LIVE=root / "current", CACHE=root).items():
            self.replace(key, value)
        self.activate = self.replace("activate")
        self.test_site = self.replace("test")
        self.replace("run", side_effect=AssertionError("unexpected external command"))

    def replace(self, *args, **kwargs):
        change = patch.object(update, *args, **kwargs)
        self.addCleanup(change.stop)
        return change.start()

    def test_bad_release_never_activated(self):
        self.test_site.side_effect = RuntimeError("failed")
        with self.assertRaises(RuntimeError):
            update.deploy(self.old, self.new)
        self.activate.assert_not_called()
        self.assertEqual(update.LIVE.resolve(), self.live)

    def test_rollback_on_failed_probe(self):
        self.activate.side_effect = [RuntimeError("failed"), None]
        with self.assertRaises(RuntimeError):
            update.deploy(self.old, self.new)
        self.assertEqual(self.activate.call_args_list, [call(self.new), call(self.old)])
        self.assertEqual((self.root / "checked").read_text(), f"{self.old} {self.new}")

    def test_docs_only_preserve_sessions(self):
        update.snapshot(self.live)
        (self.root / "candidate/web_demo/README.md").write_text("Docs")
        update.deploy(self.old, self.new)
        self.activate.assert_not_called()

    def test_release_keeps_previous_and_updates_notice(self):
        update.deploy(self.old, self.new)
        self.test_site.assert_called_once()
        self.activate.assert_called_once_with(self.new)
        self.assertTrue(self.live.is_dir())
        site = update.RELEASES / self.new / "web_demo/static"
        self.assertIn("учебный сервер", (site / "speaking.html").read_text())
        self.assertNotIn("этом компьютере", (site / "src/speaking.js").read_text())

    def test_no_links(self):
        (self.root / "candidate/link").symlink_to(self.live)
        with self.assertRaises(RuntimeError):
            update.deploy(self.old, self.new)
        self.activate.assert_not_called()

    def test_selection(self):
        self.assertTrue(fetch_site.selected("web_demo/static/src/header.js"))
        for path in ["web_demo/.env", "web_demo/../bad.py", "web_demo/data/private.json",
                     "dictionary.db", "cloud_ru/app.py", "deploy/update.py", "Audio/audio/log.wav"]:
            self.assertFalse(fetch_site.selected(path))
