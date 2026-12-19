"""Проверки без сети, реального ключа и запросов к модели."""
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from . import CloudError, ask, client, examples
from .__main__ import EXAMPLES


def catalog(**prices):
    return {"data": [{"id": client.MODEL, "metadata": prices}]}


FREE = catalog(prompt_tokens_cost=0, generated_tokens_cost=0)


@patch("cloud_ru.access.configured", new=lambda: False)
class ClientTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {"CLOUD_RU_API_KEY": "test-only"})
        env.start()
        self.addCleanup(env.stop)

    @patch.object(client, "_read_json")
    def test_request(self, read):
        read.side_effect = [FREE, {"choices": [{"message": {"content": " билет "}}]}]
        self.assertEqual(ask("Translate ticket"), "билет")
        prices, chat = [call.args[0] for call in read.call_args_list]
        self.assertEqual(prices.get_method(), "GET")
        self.assertEqual(prices.full_url, client.BASE_URL + "/models")
        self.assertFalse(prices.has_header("Authorization"))
        self.assertEqual(chat.get_method(), "POST")
        self.assertEqual(chat.full_url, client.BASE_URL + "/chat/completions")
        self.assertEqual(chat.get_header("Authorization"), "Bearer test-only")
        body = json.loads(chat.data)
        self.assertEqual(body["model"], client.MODEL)
        self.assertEqual(body["messages"], [{"role": "user", "content": "Translate ticket"}])

    @patch.object(client, "_read_json")
    def test_no_generation_when_price_is_uncertain(self, read):
        for response in [
            catalog(prompt_tokens_cost=1, generated_tokens_cost=0),
            catalog(prompt_tokens_cost=0, generated_tokens_cost=0.1),
            catalog(prompt_tokens_cost=0),
            catalog(prompt_tokens_cost=False, generated_tokens_cost=0),
            {"data": FREE["data"] * 2}, {"data": []}, {},
        ]:
            with self.subTest(response=response):
                read.reset_mock()
                read.return_value = response
                with self.assertRaises(CloudError):
                    ask("test")
                read.assert_called_once()
                self.assertEqual(read.call_args.args[0].get_method(), "GET")

    @patch.object(client, "_read_json")
    def test_empty_input_or_missing_key(self, read):
        with self.assertRaises(ValueError):
            ask("  ")
        del os.environ["CLOUD_RU_API_KEY"]
        with self.assertRaises(CloudError):
            ask("test")
        read.assert_not_called()

    @patch.object(client, "build_opener")
    def test_network_errors_do_not_expose_details(self, opener):
        for error in [HTTPError("", 401, "test-only", {}, None), TimeoutError("test-only")]:
            opener.return_value.open.side_effect = error
            with self.assertRaises(CloudError) as caught:
                ask("test")
            self.assertNotIn("test-only", str(caught.exception))

    @patch.object(client, "_read_json")
    def test_malformed_reply(self, read):
        read.side_effect = [FREE, {"choices": []}]
        with self.assertRaises(CloudError):
            ask("test")


class ExamplesTest(unittest.TestCase):
    @patch.object(examples, "ask")
    def test_all_examples(self, model):
        for name, run in EXAMPLES.items():
            with self.subTest(name=name):
                model.reset_mock()
                model.return_value = json.dumps(examples.SAMPLE) if name == "exercise" else "OK"
                self.assertEqual(run(), examples.SAMPLE if name == "exercise" else "OK")
                model.assert_called_once()

    @patch.object(examples, "ask")
    def test_invalid_exercises(self, model):
        for invalid in ["not JSON", "{}", json.dumps(dict(examples.SAMPLE, answer="by")),
                        json.dumps(dict(examples.SAMPLE, explanations={}))]:
            model.return_value = invalid
            with self.assertRaises(CloudError):
                examples.exercise("Travel", ["station"])

    @patch.object(examples, "ask")
    def test_check_answer_offline(self, model):
        task = examples.SAMPLE
        self.assertTrue(examples.check_answer(task, "to")[0])
        self.assertEqual(examples.check_answer(task, "at"), (False, task["explanations"]["at"]))
        with self.assertRaises(ValueError):
            examples.check_answer(task, "by")
        model.assert_not_called()


@patch.dict(os.environ, {}, clear=True)
class GroupTest(unittest.TestCase):
    @patch("cloud_ru.access.configured", return_value=True)
    @patch("cloud_ru.access.request", return_value="река")
    @patch.object(client, "_read_json")
    def test_group_example(self, direct, send, configured):
        self.assertEqual(examples.translate("river", "The river is wide."), "река")
        send.assert_called_once()
        direct.assert_not_called()
        self.assertNotIn("CLOUD_RU_API_KEY", os.environ)

    @patch("cloud_ru.access.request")
    @patch.object(client, "generate", return_value="OK")
    def test_own_key_has_priority(self, generate, send):
        os.environ["CLOUD_RU_API_KEY"] = "test-only"
        self.assertEqual(ask("test"), "OK")
        generate.assert_called_once_with("test", "test-only")
        send.assert_not_called()

    @patch("cloud_ru.access.configured", return_value=True)
    @patch("cloud_ru.access.request", side_effect=CloudError("Unavailable"))
    @patch("getpass.getpass")
    def test_failure_never_prompts_for_personal_key(self, getpass, send, configured):
        from .__main__ import main
        with patch("sys.argv", ["cloud_ru"]), self.assertRaises(CloudError):
            main()
        getpass.assert_not_called()

    def test_redirect_is_an_error(self):
        from unittest.mock import MagicMock
        from . import access
        connection = MagicMock()
        connection.getresponse.return_value.status = 307
        with patch.object(access, "_connection", return_value=(connection, "x" * 40)):
            with self.assertRaises(CloudError):
                access.request("test")
        connection.request.assert_called_once()
        connection.close.assert_called_once()

    def test_missing_file(self):
        from tempfile import TemporaryDirectory
        from . import access
        with TemporaryDirectory() as folder:
            os.environ["MULTILINGO_ACCESS_FILE"] = os.path.join(folder, "absent.access")
            self.assertFalse(access.configured())
            with self.assertRaises(CloudError):
                ask("test")


@patch.dict(os.environ, {}, clear=True)
class OnboardingTest(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from . import access
        self.access = access
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = self.root / "cloud_ru" / "multilingo.access"
        self.profile.parent.mkdir()
        stub = patch.object(access, "PROFILE", self.profile)
        stub.start()
        self.addCleanup(stub.stop)

    def test_precedence(self):
        root_file = self.root / self.profile.name
        root_file.write_text("{}")
        self.assertEqual(self.access.profile_path(), root_file)
        self.profile.write_text("{}")
        self.assertEqual(self.access.profile_path(), self.profile)
        os.environ["MULTILINGO_ACCESS_FILE"] = str(root_file)
        self.assertEqual(self.access.profile_path(), root_file)

    def test_zip_stays_in_memory(self):
        from zipfile import ZipFile, ZIP_DEFLATED
        filename = self.root / "MultiLingo-Access.zip"
        with ZipFile(filename, "w", ZIP_DEFLATED) as z:
            z.writestr("cloud_ru/multilingo.access", "example")
        self.assertTrue(self.access.configured())
        self.assertEqual(self.access._read_profile(self.access.profile_path()), "example")
        self.assertFalse(self.profile.exists())

    def test_wrong_archive_never_extracts(self):
        from zipfile import ZipFile
        for path, data in [("../other", "x"), ("cloud_ru/multilingo.access", "x" * 17000)]:
            with ZipFile(self.root / "MultiLingo-Access.zip", "w") as z:
                z.writestr(path, data)
            with self.assertRaisesRegex(CloudError, "исходным файлом"):
                self.access.request()
        self.assertFalse(self.profile.exists())

    @patch("getpass.getpass")
    def test_missing_file_never_prompts(self, getpass):
        from .__main__ import main
        for argv in [["cloud_ru"], ["cloud_ru", "--status"]]:
            with patch("sys.argv", argv), self.assertRaisesRegex(CloudError, "Заполнять его не нужно"):
                main()
        getpass.assert_not_called()

    @patch("getpass.getpass", return_value="test-only")
    @patch.object(client, "generate", return_value="ok")
    def test_direct_is_explicit(self, generate, getpass):
        from .__main__ import main
        with patch("sys.argv", ["cloud_ru", "--direct", "--prompt", "test"]), patch("builtins.print"):
            main()
        getpass.assert_called_once()
        generate.assert_called_once_with("test", "test-only")
