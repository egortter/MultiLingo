"""Offline release tests. Never call systemd or change a real deployment."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, call
from urllib.error import HTTPError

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

    def test_speaking_release_files(self):
        folder = "Audio/sherpa-onnx-zipformer-gigaspeech-2023-12-12"
        paths = {"Audio/stt_by_path.py", "Audio/script_zipgs.py", f"{folder}/tokens.txt", f"{folder}/test_wavs/1221-135766-0002.wav"}
        paths.update(f"{folder}/{p}-epoch-30-avg-1.int8.onnx" for p in ("encoder", "decoder", "joiner"))
        self.assertTrue(paths <= fetch_site.AUDIO)
        self.assertTrue(fetch_site.selected("Audio/script_tts.py"))
        self.assertFalse(fetch_site.selected("Audio/script_stt.py"))
        self.assertFalse(any("whisper" in path or "epoch-99" in path for path in fetch_site.AUDIO))

    def test_selection(self):
        self.assertTrue(fetch_site.selected("web_demo/static/src/header.js"))
        for path in ["web_demo/.env", "web_demo/../bad.py", "web_demo/data/private.json",
                     "dictionary.db", "cloud_ru/app.py", "deploy/update.py", "Audio/audio/log.wav"]:
            self.assertFalse(fetch_site.selected(path))


class AccountDeploymentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = self.root / "site.env"
        self.site = self.root / "release"
        self.site.mkdir()
        swap = patch.multiple(update, SITE_ENV=self.env, ROOT=self.root, LIVE=self.root / "current",
                              RELEASES=self.root)
        swap.start()
        self.addCleanup(swap.stop)

    def test_flag_is_separate_from_private_configuration(self):
        self.env.write_text("OTHER=private-value\nMULTILINGO_AUTH_ENABLED=1\n")
        with patch.object(update, "isolated") as isolate:
            update.test(self.site)
        for args, kwargs in isolate.call_args_list:
            props = " ".join(args[0])
            self.assertIn("MULTILINGO_AUTH_ENABLED=1", props)
            self.assertIn("MULTILINGO_DB_PATH=/tmp/test.sqlite3", props)
            self.assertIn("InaccessiblePaths=-/etc/multilingo-web", props)
            self.assertNotIn("private-value", props)
        self.assertTrue((self.site / ".auth-enabled").is_file())

    def test_no_approval_when_disabled_or_checks_fail(self):
        with patch.object(update, "isolated") as isolate:
            update.test(self.site)
            self.assertIn("MULTILINGO_AUTH_ENABLED=0", " ".join(isolate.call_args.args[0]))
            self.env.write_text("MULTILINGO_AUTH_ENABLED=1\n")
            isolate.side_effect = [None, RuntimeError("no account API")]
            with self.assertRaises(RuntimeError):
                update.test(self.site)
        self.assertFalse((self.site / ".auth-enabled").exists())

    def test_account_probe_requires_anonymous_rejection(self):
        (self.site / ".auth-enabled").touch()
        with patch.object(update, "run"), patch.object(update.time, "sleep"), \
                patch.object(update.LOCAL, "open") as probe:
            health = b'{"revision":"release","accounts":true}'
            probe.side_effect = [BytesIO(health), BytesIO(b"{}"), BytesIO(health),
                                 HTTPError("session", 401, "anonymous", {}, BytesIO())]
            update.activate("release")
        self.assertEqual([args[0].split(":8080")[-1] for args, _ in probe.call_args_list],
                         ["/healthz", "/api/auth/session"] * 2)
