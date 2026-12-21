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


class InterviewFilesTest(unittest.TestCase):
    def test_select_only_interview_questions(self):
        for number in range(1, 6):
            self.assertTrue(fetch_site.selected(f"Audio/Speaking/task_41/10723_{number}.txt"))
        for path in ("0_2.txt", "10723_6.txt", "10723_0.txt", "10723_1.wav", "10723_2.txt.py",
                     "10723_1_ans.txt", "../10723_3.txt", "nested/10723_4.txt"):
            self.assertFalse(fetch_site.selected("Audio/Speaking/task_41/" + path), path)
        self.assertFalse(fetch_site.selected("Audio/Speaking/task_42/10723_1.txt"))

    def test_fetch_questions_alongside_site(self):
        site = {name: b"app" for name in fetch_site.AUDIO}
        question = "Audio/Speaking/task_41/10723_3.txt"
        site.update({"web_demo/app.py": b"app", "web_demo/static/index.html": b"app", question: b"q"})
        for size in (220, 0, 65537):
            sizes = f"app 10\nq {size}\n".encode()
            with patch.object(fetch_site, "tree_files", return_value=site) as tree, \
                    patch.object(fetch_site, "git", side_effect=[b"", b"", sizes]):
                if size == 220:
                    self.assertIn(question, fetch_site.files(Path("repo"), "a" * 40))
                    self.assertIn("Audio/Speaking/task_41/", tree.call_args.args)
                else:
                    with self.assertRaisesRegex(RuntimeError, "interview file size"):
                        fetch_site.files(Path("repo"), "a" * 40)


class ListeningFilesTest(unittest.TestCase):
    def setUp(self):
        self.site = {name: b"app" for name in fetch_site.AUDIO}
        self.site.update({"web_demo/app.py": b"app", "web_demo/static/index.html": b"app",
                          "web_demo/parts/listening_bank.py": b"app"})
        self.bank = {}
        for folder in ("task_1", "task_2", "tasks_3_9"):
            self.bank[f"eng_1_9/{folder}/head_{folder}.txt"] = b"txt"
            for suffix in (".mp3", ".txt", "_ans.txt"):
                self.bank[f"eng_1_9/{folder}/92345{suffix}"] = b"mp3" if suffix == ".mp3" else b"txt"

    def files(self, size=2048):
        sizes = f"app 10\ntxt 100\nmp3 {size}\n".encode()
        with patch.object(fetch_site, "tree_files", side_effect=[self.site.copy(), self.bank]), \
                patch.object(fetch_site, "git", side_effect=[b"", b"", sizes]):
            return fetch_site.files(Path("repo"), "a" * 40)

    def test_only_complete_bank_for_listening_release(self):
        self.assertTrue(all(fetch_site.selected(name) for name in self.bank))
        self.assertEqual(self.files(), self.site | self.bank)
        del self.site["web_demo/parts/listening_bank.py"]
        self.assertEqual(self.files(), self.site)

    def test_moved_bank_keeps_reader_paths(self):
        old = self.bank
        self.bank = {path.replace("eng_1_9/", "Audio/Listening/"): oid for path, oid in old.items()}
        self.assertTrue(all(fetch_site.selected(name) for name in self.bank))
        self.assertEqual(self.files(), self.site | old)
        self.assertFalse(fetch_site.selected("Audio/Listening/task_1/extra.py"))
        self.assertFalse(fetch_site.selected("web_demo/static/Audio/Listening/task_1/1.txt"))
        del self.bank["Audio/Listening/task_2/92345_ans.txt"]
        with self.assertRaisesRegex(RuntimeError, "incomplete listening"):
            self.files()

    def test_hosted_sections_request_the_bank_before_overlay(self):
        del self.site["web_demo/parts/listening_bank.py"]
        with patch.object(fetch_site, "LIVE_SECTIONS") as sections:
            sections.is_file.return_value = True
            self.assertEqual(self.files(), self.site | self.bank)

    @patch.object(fetch_site, "git")
    @patch.object(fetch_site, "LIVE_SECTIONS")
    def test_overlay_checks_ownership_and_stops_on_conflict(self, overlay, git):
        site = Path("site")
        overlay.is_file.return_value = False
        fetch_site.retain_live_sections(site)
        overlay.is_file.return_value = True
        overlay.is_symlink.return_value = False
        info = overlay.lstat.return_value
        for info.st_uid, info.st_mode in ((1, 0o644), (0, 0o666)):
            with self.assertRaisesRegex(RuntimeError, "untrusted"):
                fetch_site.retain_live_sections(site)
        git.assert_not_called()
        info.st_uid, info.st_mode = 0, 0o644
        git.side_effect = RuntimeError("patch conflict")
        with self.assertRaisesRegex(RuntimeError, "patch conflict"):
            fetch_site.retain_live_sections(site)
        git.assert_called_once_with("-C", "site", "apply", "--include=web_demo/*", str(overlay))

    def test_forbidden_paths(self):
        for name in ("eng_1_9/task_2/head_task_1.txt", "eng_1_9/task_3/123.mp3",
                     "eng_1_9/task_1/../123.txt", "eng_1_9/task_2/test_ans.txt",
                     "eng_1_9/task_2/1_ans.mp3", "eng_1_9/tasks_3_9/12.mp3.py",
                     "web_demo/static/123_ans.txt", "web_demo/static/eng_1_9/task_1/123.txt"):
            self.assertFalse(fetch_site.selected(name), name)

    def test_missing_or_oversized_file(self):
        for size in (0, 32 * fetch_site.MB + 1):
            with self.assertRaisesRegex(RuntimeError, "listening file size"):
                self.files(size)
        for missing in list(self.bank):
            oid = self.bank.pop(missing)
            with self.subTest(path=missing), self.assertRaisesRegex(RuntimeError, "listening"):
                self.files()
            self.bank[missing] = oid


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

    def test_dictionary_socket_only_for_host_preflight(self):
        (self.root / "live-sections.patch").touch()
        (self.site / "web_demo").mkdir()
        (self.site / "web_demo/dictionary_service.py").touch()
        with patch.object(update, "isolated") as isolate:
            update.test(self.site)
        unit_tests, preflight = isolate.call_args_list
        self.assertNotIn("User=multilingo-web", unit_tests.args[0])
        self.assertIn("User=multilingo-web", preflight.args[0])
        self.assertIn("Environment=MULTILINGO_WORDS_SOCKET=/run/multilingo-words/words.sock",
                      preflight.args[0])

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
