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
