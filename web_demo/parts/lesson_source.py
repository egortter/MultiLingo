"""Сгенерировано ops/export_lessons.py из lessons и cloud_ru/endpoint.py."""
import json
import logging
import random
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

HOST = "158.160.223.40"
PORT = 8443
CA_CERT = """-----BEGIN CERTIFICATE-----
MIIELjCCApagAwIBAgIUEYGFcR74DnYBKJkKvTNRrOwvZ14wDQYJKoZIhvcNAQEL
BQAwHTEbMBkGA1UEAwwSTXVsdGlMaW5nbyBUZXN0IENBMB4XDTI2MTIxOTA4MDAz
M1oXDTI4MTIxODA4MDAzM1owHTEbMBkGA1UEAwwSTXVsdGlMaW5nbyBUZXN0IENB
MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAsd36iWItXhUOINKKh/I4
VqEximHhd5BZ9w9B91wORRe8dCfdgaVa19IflR0Usl68IxmaK319TPp7+xbrwFQf
THDuhtY2VEIEN09xM47zsWopRcem7XgAe1YjpAVXe0AjE919DCc53EaFub0okbOU
LBNXmAgyygZp3YM5gcidO4mw9Eng6cVbhD1DkCKDcwAS3hVpC2cWUZioeMrpf23F
6PEuos7kTGncoKve29cwszbrXxfe9YfCLPTl4nxVrRqmCthLe0FglNzTXxWzewCi
n1zZpnIbec/9Bal4U4wuvkO7l4YoH8AnDrE/pzOTgvlXlqGMyni0W3BkF1OPkt9X
bpz8YRx7Xaf/x0YM/sAR7HisQIQcnkPV9wxuxXiXTBII6N0UeyUYebSr1q0bqrYX
4eAdfH2xj2t4E9Ynkfp9XLgRp4up2IRNhoNebWNqUcj1l5HOdLbYDnPlDyEvFJ20
FW0Suz8NQ1JNKkJmf9/IqqnN06d/dwoz4zagE5/UkKo1AgMBAAGjZjBkMB8GA1Ud
IwQYMBaAFLW2VfKoDfEAx0beCO93xljg24B4MBIGA1UdEwEB/wQIMAYBAf8CAQAw
DgYDVR0PAQH/BAQDAgEGMB0GA1UdDgQWBBS1tlXyqA3xAMdG3gjvd8ZY4NuAeDAN
BgkqhkiG9w0BAQsFAAOCAYEAevWqi0luw3/70WF5YtwvN7V6whvLxahaf9L18NTx
WV1Vrxaf6ETOEoDLmfzsaWoLmiRmWrxBJ+9kNnj2DwcNttEZAkb9hXZ/8gMCm1sx
MBCAWlzMgD3ma/7Q2B+nkSxFITCpHZlE15Ti8wA1CFpkf07bkwOY2+kKb0QhzD7h
owpus3PDRnKyO8qx5Jy23G7v+vSSMhuF2Rg4OeC9fBPRG0Bon33EdOp3DbK08L9c
oBnpUfSZIaplkfZ5/AAqkVYMgsl7+UQF+ZWEwkhffGuHKk5vgMoAMJxGGjPMYhA/
wM0Hg2Y3mqZAxAmk83FLJOepV6yNW+ApGe6rdXU0GBX0AhNj+sTGXausafTIV6R7
Gc4mlnqKhwUCTjgLo6ygCEKUF/LuL5gM+kanZr1RJZKh+uJ01AT4ZOXr0elf9gJq
2cFVKCGQiKzXr0FmKbZrHMLDYVkqBPy5+0/wYk7L3DYsXo6HrcyxNL6Kd1YADSC8
0Yiv6kLVfXnQ4+HYqtWSERQR
-----END CERTIFICATE-----
"""


def build(user_id, get_connection, ask, safe_task):
    @safe_task
    def choose_the_correct_word(words: list[dict], level: str, topic: str) -> dict | None:
        """Упражнение: выбрать правильное слово на место пропуска."""
        if not words or len(words) < 3:
            return None

        word_keys = [w["item_key"] for w in words]
        word_meanings = {w["item_key"]: w["display"] for w in words}

        prompt = (
            f"Сделай упражнение по английскому для уровня {level}. "
            f"Тема: {topic}. "
            f"Из этих слов выбери ОДНО как целевое: {word_keys}. "
            f"Их переводы: {word_meanings}. "
            f"Напиши предложение с пропуском вместо целевого слова. "
            f"Выбери из оставшихся слов два таких, которые ученик мог бы "
            f"ошибочно вставить вместо целевого, но так, чтобы они точно не подходили. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"sentence (должно быть записано с пропуском ___), "
            f"translation (перевод предложения на русский), "
            f"words (список из правильного слова и двух неправильных, записанных в случайном порядке), "
            f"meanings (перевод каждого слова в том же порядке, что и в words), "
            f"answer (индекс правильного слова в списке words), "
            f"target_word (целевое слово, которое ты выбрал)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("choose_the_correct_word: LLM вернула не JSON")
            return None

        response["item_type"] = "word"
        response["item_key"] = response.get("target_word", word_keys[0])
        response["display"] = word_meanings.get(response["item_key"], "")

        return {"type": "choose_the_correct_word", "data": response}

    @safe_task
    def find_the_odd_word(words: list[dict], level: str, topic: str) -> dict | None:
        """Упражнение: найти лишнее слово."""
        if not words or len(words) < 4:
            return None

        word_keys = [w["item_key"] for w in words]
        word_meanings = {w["item_key"]: w["display"] for w in words}

        prompt = (
            f"Сделай упражнение по английскому для уровня {level}. "
            f"Тема урока: {topic}. "
            f"Из этих слов: {word_keys} (переводы: {word_meanings}) "
            f"выбери три таких, которые связаны с темой {topic}, "
            f"и одно, которое с ней НЕ связано. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"words (список из 4 слов в случайном порядке), "
            f"translation (перевод каждого слова в том же порядке, что и в words), "
            f"answer (индекс лишнего слова), "
            f"explanation (почему это слово лишнее, на русском)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("find_the_odd_word: LLM вернула не JSON")
            return None

        # item_key — лишнее слово, его и надо отслеживать в goals
        try:
            odd_word = response["words"][response["answer"]]
        except (KeyError, IndexError):
            odd_word = ""

        response["item_type"] = "word"
        response["item_key"] = odd_word
        response["display"] = word_meanings.get(odd_word, "")

        return {"type": "find_the_odd_word", "data": response}

    @safe_task
    def make_pairs(words: list[dict], level: str, topic: str) -> dict | None:
        """Упражнение: сопоставить слова и их переводы.

        Возвращает список item_keys, потому что в этом упражнении
        пользователь работает сразу с несколькими словами.
        """
        if not words or len(words) < 4:
            return None

        word_pool = {w["item_key"]: w["display"] for w in words}

        prompt = (
            f"Сделай упражнение по английскому для уровня {level}. "
            f"Тема: {topic}. "
            f"Из этих слов и их переводов: {word_pool} "
            f"выбери 4-5 слов и составь упражнение на сопоставление. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"words (список выбранных слов в случайном порядке), "
            f"translation (переводы в случайном порядке, не связанном с words), "
            f"answer (список индексов, где для каждой позиции из words указан "
            f"индекс правильного перевода из translation)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("make_pairs: LLM вернула не JSON")
            return None

        if len(response["words"]) != len(response["answer"]):
            logger.warning("make_pairs: длина words и answer не совпадает")
            return None

        response["item_type"] = "word"
        response["item_keys"] = response["words"]
        response["word_to_translation"] = {
            response["words"][i]: response["translation"][response["answer"][i]]
            for i in range(len(response["words"]))
        }

        return {"type": "make_pairs", "data": response}

    @safe_task
    def correct_the_mistake(level: str, grammar_topic: str) -> dict | None:
        """Упражнение: исправить грамматическую ошибку в предложении."""
        prompt = (
            f"Сделай упражнение по английской грамматике для уровня {level}. "
            f"Тема: {grammar_topic}. "
            f"Напиши предложение с ОДНОЙ грамматической ошибкой, связанной с темой. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"sentence_with_error (предложение с ошибкой), "
            f"correct_sentence (правильное предложение), "
            f"translation (перевод правильного предложения на русский), "
            f"error_explanation (объяснение ошибки на русском)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("correct_the_mistake: LLM вернула не JSON")
            return None

        response["item_type"] = "grammar"
        response["item_key"] = grammar_topic

        return {"type": "correct_the_mistake", "data": response}

    @safe_task
    def choose_the_correct_sentence(level: str, grammar_topic: str) -> dict | None:
        """Упражнение: выбрать грамматически правильное предложение из трёх."""
        prompt = (
            f"Сделай упражнение по английской грамматике для уровня {level}. "
            f"Тема: {grammar_topic}. "
            f"Напиши три самостоятельных предложения на английском на тему {grammar_topic}: "
            f"одно грамматически правильное и два с типичными ошибками по этой теме "
            f"(ошибки должны быть реалистичными для ученика уровня {level}, "
            f"а не опечатками). "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"sentences (список из 3 предложений в случайном порядке), "
            f"translation (перевод правильного предложения на русский), "
            f"answer (индекс правильного предложения в списке sentences), "
            f"explanation (краткое объяснение на русском, почему остальные два предложения неверны)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("choose_the_correct_sentence: LLM вернула не JSON")
            return None

        response["item_type"] = "grammar"
        response["item_key"] = grammar_topic

        return {"type": "choose_the_correct_sentence", "data": response}

    @safe_task
    def choose_the_best_headline(words: list[dict], level: str, topic: str) -> dict | None:
        """Упражнение: выбрать лучший заголовок для текста."""
        if not words or len(words) < 3:
            return None

        word_keys = [w["item_key"] for w in words]

        prompt = (
            f"Сделай упражнение по английскому для уровня {level}. "
            f"Тема: {topic}. "
            f"Напиши короткий текст (40-60 слов) на английском, "
            f"используя слова: {', '.join(word_keys)}. "
            f"Придумай 4 возможных заголовка к тексту, но правильный только один. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"text (текст на английском), "
            f"translation (перевод текста на русский), "
            f"headlines (список из 4 заголовков в случайном порядке), "
            f"correct_headline_index (индекс правильного заголовка в списке headlines)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("choose_the_best_headline: LLM вернула не JSON")
            return None

        response["item_type"] = "topic"
        response["item_key"] = topic

        return {"type": "choose_the_best_headline", "data": response}

    @safe_task
    def choose_the_correct_statements(words: list[dict], level: str, topic: str) -> dict | None:
        """Упражнение: отметить все верные утверждения о тексте."""
        if not words or len(words) < 3:
            return None

        word_keys = [w["item_key"] for w in words]

        prompt = (
            f"Сделай упражнение по английскому для уровня {level}. "
            f"Тема: {topic}. "
            f"Напиши короткий текст (40-60 слов) на английском, "
            f"используя слова: {', '.join(word_keys)}. "
            f"Напиши 5 утверждений о тексте, где правильными будут только 2-3. "
            f"Верни ответ в формате JSON, где есть следующие ключи: "
            f"text (текст на английском), "
            f"translation (перевод текста на русский), "
            f"statements (список из 5 утверждений в случайном порядке), "
            f"answers (список из 5 значений 0 или 1, где 1 означает, "
            f"что соответствующее утверждение верно, в том же порядке, что и statements)."
        )

        try:
            response = json.loads(ask(prompt))
        except json.JSONDecodeError:
            logger.warning("choose_the_correct_statements: LLM вернула не JSON")
            return None

        response["item_type"] = "topic"
        response["item_key"] = topic

        return {"type": "choose_the_correct_statements", "data": response}

    @safe_task
    def translate_sentence(level: str, topic: str) -> dict | None:
        """Упражнение: перевести предложение на английский."""
        prompt = f"""
        Сделай упражнение по английскому для уровня {level}.
        Тема: {topic}.

        Напиши предложение на русском языке, связанное с темой "{topic}".

        Верни JSON:
        {{
          "russian_sentence": "предложение на русском",
          "correct_english": "правильный перевод на английский",
        }}
        """
        try:
            data = json.loads(ask(prompt))
            data["item_type"] = "topic"
            data["item_key"] = topic
            return {"type": "translate_sentence", "data": data}
        except json.JSONDecodeError:
            return None

    @safe_task
    def write_about_topic(level: str, topic: str, goal: str) -> dict | None:
        """Упражнение: написать короткий текст по теме."""
        prompt = f"""
        Сделай упражнение по английскому для уровня {level}.
        Тема: {topic}.
        Цель пользователя: {goal}.

        Придумай задание: написать 20-40 слов на тему "{topic}".

        Верни JSON:
        {{
          "task": "описание задания на русском",
          "example_text": "пример текста на английском (20-40 слов)",
        }}
        """
        try:
            data = json.loads(ask(prompt))
            data["item_type"] = "topic"
            data["item_key"] = topic
            return {"type": "write_about_topic", "data": data}
        except json.JSONDecodeError:
            return None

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

    return LessonBuilder(user_id).build_lesson()
