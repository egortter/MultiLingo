import uuid
import json
import logging
import random
from datetime import datetime, timezone

from app.db import get_connection
from cloud_ru import ask
from lessons.words import choose_the_correct_word, find_the_odd_word, make_pairs
from lessons.grammar import correct_the_mistake, choose_the_correct_sentence
from lessons.reading import choose_the_best_headline, choose_the_correct_statements
from lessons.writing import translate_sentence, write_about_topic

logger = logging.getLogger(__name__)


class LessonBuilder:
    def __init__(self, user_id: int):
        self.user_id = user_id
        self.context = self._load_context()
        self.vocab_topic = None
        self.grammar_topic = None
        self.words = []
        self.level = self.context["level"]

    def _load_context(self) -> dict:
        """Загружает базовую информацию о пользователе."""
        with get_connection() as conn:
            user = conn.execute(
                "SELECT english_level, learning_goal FROM users WHERE id = ?",
                (self.user_id,)
            ).fetchone()
            interests = conn.execute(
                "SELECT name FROM interests WHERE user_id = ? ORDER BY priority DESC LIMIT 3",
                (self.user_id,)
            ).fetchall()
        return {
            "level": user["english_level"] if user else "A2",
            "goal": user["learning_goal"] if user else "general English",
            "interests": [row["name"] for row in interests]
        }

    def _select_topic(self, focus: str) -> str:
        """Выбирает тему урока."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with get_connection() as conn:
            item_type = "topic" if focus == "vocabulary" else "grammar"
            topic_row = conn.execute(
                """SELECT item_key FROM goals 
                   WHERE user_id = ? AND item_type = ? AND status IN ('learning', 'needs_review')
                     AND (next_review_at IS NULL OR next_review_at <= ?)
                   ORDER BY priority ASC LIMIT 1""",
                (self.user_id, item_type, now_iso)
            ).fetchone()
            if topic_row:
                return topic_row["item_key"]
            if self.context["interests"]:
                return self._generate_topic_from_interests(focus)
            return "daily_life" if focus == "vocabulary" else "present_simple"

    def _generate_topic_from_interests(self, focus: str) -> str:
        """Генерирует тему урока на основе интересов пользователя."""
        interests_str = ", ".join(self.context["interests"])
        if focus == "vocabulary":
            prompt = f"""
            Пользователь изучает английский на уровне {self.context['level']}.
            Его интересы: {interests_str}.
            Предложи ОДНУ конкретную тему для урока словаря.
            Верни ТОЛЬКО название темы на английском (например, "kitchen", "travel").
            """
        else:
            prompt = f"""
            Пользователь изучает английский на уровне {self.context['level']}.
            Его интересы: {interests_str}.
            Предложи ОДНУ конкретную грамматическую тему для уровня {self.context['level']}.
            Верни ТОЛЬКО название темы на английском (например, "past_simple", "present_continuous").
            """
        try:
            topic = ask(prompt).strip().lower().replace(" ", "_")
            return topic
        except Exception:
            return "daily_life" if focus == "vocabulary" else "present_simple"

    def _select_words(self, topic: str) -> list[dict]:
        """
        Выбирает слова для урока:
        - 5 слов, связанных с темой (из due_words + догенерированные)
        - 2 слова НЕ по теме, если они есть в due_words (для интервального повторения)
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        
        with get_connection() as conn:
            due_words = conn.execute(
                """SELECT item_key, display FROM goals 
                WHERE user_id = ? AND item_type = 'word' 
                    AND status IN ('needs_review', 'learning')
                    AND (next_review_at IS NULL OR next_review_at <= ?)
                ORDER BY priority ASC, wrong_count DESC""",
                (self.user_id, now_iso)
            ).fetchall()
            due_words_list = [dict(row) for row in due_words]

        if len(due_words_list) < 3:
            return self._generate_words_for_topic(topic, count=7)

        related_words, unrelated_words = self._classify_words_by_topic(due_words_list, topic)

        topic_related = related_words[:5]
        if len(topic_related) < 5:
            needed = 5 - len(topic_related)
            existing_keys = {w["item_key"] for w in topic_related}
            new_words = self._generate_words_for_topic(topic, count=needed + 2)
            for w in new_words:
                if w["item_key"] not in existing_keys:
                    topic_related.append(w)
                    existing_keys.add(w["item_key"])
                    if len(topic_related) >= 5:
                        break

        topic_unrelated = unrelated_words[:2]

        all_words = topic_related + topic_unrelated
        random.shuffle(all_words)
        return all_words[:7]

    def _classify_words_by_topic(self, words: list[dict], topic: str) -> tuple[list[dict], list[dict]]:
        """Разделяет слова на связанные с темой и не связанные."""
        word_keys = [w["item_key"] for w in words]

        prompt = f"""
        Тема урока: "{topic}".
        Слова для повторения: {', '.join(word_keys)}.
        Раздели эти слова на две группы:
        1. Связанные с темой "{topic}" (по смыслу, контексту, использованию)
        2. Не связанные с темой "{topic}"
        Верни JSON:
        {{
          "related": ["word1", "word2", ...],
          "unrelated": ["word3", "word4", ...]
        }}
        """

        try:
            result = json.loads(ask(prompt))
            related_keys = set(result.get("related", []))
            unrelated_keys = set(result.get("unrelated", []))

            related_words = [w for w in words if w["item_key"] in related_keys]
            unrelated_words = [w for w in words if w["item_key"] in unrelated_keys]

            logger.info(f"Classified: {len(related_words)} related, {len(unrelated_words)} unrelated")
            return related_words, unrelated_words
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"LLM classification failed: {e}")
            return [], words

    def _generate_words_for_topic(self, topic: str, count: int, exclude_keys: set[str] | None = None) -> list[dict]:
        """Генерирует новые слова для темы через LLM."""
        if exclude_keys is None:
            exclude_keys = set()

        prompt = f"""
        Сгенерируй {count} слов для уровня {self.context['level']} по теме "{topic}".
        Верни JSON:
        [
          {{"item_key": "word1", "display": "перевод1"}},
          {{"item_key": "word2", "display": "перевод2"}}
        ]
        """

        for attempt in range(2):
            try:
                words = json.loads(ask(prompt))

                filtered = [w for w in words if w.get("item_key") not in exclude_keys]
                return filtered[:count]
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"Word generation attempt {attempt + 1} failed: {e}")
                if attempt == 0:
                    continue
                return []

    def build_lesson(self) -> dict:
        """Собирает полный урок со всеми типами заданий."""
        lesson_id = f"lesson_{uuid.uuid4().hex[:8]}"

        self.vocab_topic = self._select_topic(focus="vocabulary")
        self.grammar_topic = self._select_topic(focus="grammar")

        logger.info(f"Lesson topics: vocab='{self.vocab_topic}', grammar='{self.grammar_topic}'")

        self.words = self._select_words(self.vocab_topic)

        if not self.words:
            return {"lesson_id": lesson_id, "exercises": []}

        exercises = []

        vocab_ex1 = choose_the_correct_word(self.words, self.level, self.vocab_topic)
        if vocab_ex1:
            exercises.append(vocab_ex1)

        vocab_ex2 = find_the_odd_word(self.words, self.level, self.vocab_topic)
        if vocab_ex2:
            exercises.append(vocab_ex2)

        vocab_ex3 = make_pairs(self.words, self.level, self.vocab_topic)
        if vocab_ex3:
            exercises.append(vocab_ex3)

        grammar_ex1 = correct_the_mistake(self.level, self.grammar_topic)
        if grammar_ex1:
            exercises.append(grammar_ex1)

        grammar_ex2 = choose_the_correct_sentence(self.level, self.grammar_topic)
        if grammar_ex2:
            exercises.append(grammar_ex2)

        reading_ex1 = choose_the_best_headline(self.words, self.level, self.vocab_topic)
        if reading_ex1:
            exercises.append(reading_ex1)

        reading_ex2 = choose_the_correct_statements(self.words, self.level, self.vocab_topic)
        if reading_ex2:
            exercises.append(reading_ex2)

        writing_ex1 = translate_sentence(self.level, self.vocab_topic)
        if writing_ex1:
            exercises.append(writing_ex1)

        writing_ex2 = write_about_topic(self.level, self.vocab_topic, self.context["goal"])
        if writing_ex2:
            exercises.append(writing_ex2)

        return {
            "lesson_id": lesson_id,
            "vocab_topic": self.vocab_topic,
            "grammar_topic": self.grammar_topic,
            "level": self.level,
            "words": [{"word": w["item_key"], "translation": w["display"]} for w in self.words],
            "exercises": exercises
        }