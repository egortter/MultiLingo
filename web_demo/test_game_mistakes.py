"""Only a confirmed learner-owned target can create a review goal."""
from unittest import TestCase
from unittest.mock import ANY, Mock, patch

from parts import games, snake_check


class ReviewTests(TestCase):
    def snake(self, source, moves):
        save = Mock()
        payload = {"source": source, "words": [
            {"word": "train", "definition": "поезд", "bank": list("xtrain")}]}
        with patch.object(snake_check.random, "sample", return_value=[
                (6, 6), (2, 1), (5, 1), (8, 1), (11, 1), (14, 1)]):
            token = snake_check.issue(1, payload)["round_id"]
        for _ in range(2):
            snake_check.check(1, token, moves, save_activity=save)
        save.assert_called_once()
        return save

    def test_letter_writes_one_error_and_wall_or_demo_write_none(self):
        for source, moves in [("demo", "rr"), ("personal", "uuuuuuu")]:
            self.snake(source, moves).assert_called_once_with(1, "minigame_snake", ANY)
        self.snake("personal", "rr").assert_called_once_with(1, "minigame_snake", ANY, observations=[
            dict(item_type="word", key="train", display="поезд", is_correct=False)])

    def test_blast_rejects_non_tiles_and_only_records_first_failed_targets(self):
        for source, first in [("personal", None), ("demo", "ttttt"), ("personal", "taaaa")]:
            save = Mock()
            words = ["apple", "train", "tea", "town", "table"]
            payload = {"source": source, "words": [
                {"en": word, "letter": word[0], "ru": "перевод"} for word in words]}
            with patch.object(games, "wordblast_round", return_value=payload):
                token = games.issue_wordblast(1, [], 1)["round_id"]
            with self.assertRaises(ValueError):
                games.finish_wordblast(1, token, "atttt", 10, save, first_letters="zzzzz")
            save.assert_not_called()
            for _ in range(2):
                games.finish_wordblast(1, token, "atttt", 10, save, first_letters=first)
            if source == "personal" and first:
                save.assert_called_once_with(1, "minigame_wordblast", ANY, observations=[
                    dict(item_type="word", key=w, display="перевод", is_correct=False) for w in words])
            else:
                save.assert_called_once_with(1, "minigame_wordblast", ANY)

    def test_placeholder_definitions_cannot_overwrite_review_text(self):
        cards = [{"word": word, "translation": "-", "meaning": "значение"}
                 for word in ("train", "boat", "ship", "home", "dog")]
        cards.append({"word": "empty", "translation": "-", "meaning": "-"})
        payload = games.snake_round(cards)
        self.assertEqual(payload["source"], "personal")
        self.assertEqual(payload["available"], 5)
        self.assertTrue(all(word["definition"] == "значение" for word in payload["words"]))

    def test_failed_write_can_be_retried(self):
        save = Mock(side_effect=[RuntimeError(), 1])
        progress = games.RoundProgress()
        args = (save, 7, "minigame_crossword", 10, [("boat", "лодка")])
        with self.assertRaises(RuntimeError):
            progress.record(*args)
        progress.record(*args)
        progress.record(*args)
        self.assertEqual(save.call_count, 2)
