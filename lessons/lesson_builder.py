import json
import logging
import random
from datetime import datetime, timezone

from app.db import get_connection
from cloud_ru import ask
from vocabulary.db_Vocabulary import get_conn as get_vocabulary_connection, init as init_vocabulary_db
from vocabulary.words import add_word
from lessons.words import choose_the_correct_word, make_pairs
from lessons.grammar import correct_the_mistake, choose_the_correct_sentence
from lessons.lesson_history import choose_fresh_grammar, choose_fresh_topic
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
            if user is None:
                raise ValueError("Ученик не найден")
            interests = conn.execute(
                "SELECT name FROM interests WHERE user_id = ? ORDER BY priority DESC LIMIT 3",
                (self.user_id,)
            ).fetchall()
            lesson_rows = conn.execute(
                "SELECT vocab_topic, grammar_topic FROM lessons WHERE user_id = ? ORDER BY started_at DESC, id DESC LIMIT 30",
                (self.user_id,)
            ).fetchall()

        previous_vocab_topics = []
        previous_grammar_topics = []
        for row in lesson_rows:
            if row["vocab_topic"]:
                previous_vocab_topics.append(row["vocab_topic"])
            if row["grammar_topic"]:
                previous_grammar_topics.append(row["grammar_topic"])

        return {
            "level": user["english_level"],
            "goal": user["learning_goal"],
            "interests": [row["name"] for row in interests],
            "previous_vocab_topics": previous_vocab_topics,
            "previous_grammar_topics": previous_grammar_topics,
        }

    def _select_vocab_topic(self) -> str:
        previous_topics_str = ", ".join(self.context["previous_vocab_topics"])
        interests_str = ", ".join(self.context["interests"])

        prompt = f"""
        Твоя задача — выбрать тему для следующего урока английского языка.

        Данные пользователя:
        - Уровень английского: {self.level}.
        - Темы последних уроков: {previous_topics_str}.
        - Интересы пользователя: {interests_str}.

        Требования к выбору темы:

        1. Выбирай тему, сложность которой соответствует уровню английского пользователя.
        2. Учитывай не только название темы, но и сложность лексики, грамматики и идей, необходимых для полноценного обсуждения.
        3. Предпочитай темы, которые позволяют вести естественный разговор о знакомых ситуациях, личном опыте, повседневной жизни, увлечениях и общедоступных явлениях.
        4. Избегай узкоспециализированных, академических и профессиональных тем, если для их обсуждения требуется значительное количество специальной терминологии или глубокие фоновые знания.
        5. Учитывай интересы пользователя, но не позволяй им преобладать над соответствием темы языковому уровню. Если интерес связан со сложной областью, выбирай простую и доступную подтему, а не профессиональный или академический аспект этой области.
        6. Перед окончательным выбором мысленно проверь: сможет ли пользователь с указанным уровнем достаточно свободно обсуждать эту тему, выражать своё мнение, приводить примеры и рассказывать о личном опыте, не прибегая к большому количеству незнакомой специальной лексики?
        7. Не повторяй темы предыдущих уроков и не выбирай темы, которые практически дублируют уже изученные.
        8. Если среди интересов нет подходящей темы, выбери другую интересную тему, соответствующую уровню пользователя.

        Формат ответа:

        Верни только название одной конкретной темы на английском языке. Название должно быть коротким и понятным. Без пояснений, кавычек, нумерации и дополнительных комментариев. (например, "hobby", "daily life", "sport", или более конкретное "winter sports", "classic music")
        """

        try:
            topic = ask(prompt).strip()
        except Exception as exc:
            logger.warning("Topic generation failed: %s", exc)
            topic = ""
        return choose_fresh_topic(
            topic, self.context["previous_vocab_topics"], self.context["interests"]
        )

    def _select_grammar_topic(self, focus: str = "grammar") -> str:
        with get_connection() as conn:
            topic_row = conn.execute(
                """
                SELECT topic
                FROM grammar_progress
                WHERE user_id = ?
                  AND next_review_at IS NOT NULL
                  AND datetime(next_review_at) <= datetime('now')
                ORDER BY datetime(next_review_at) ASC,
                         mastery_score ASC,
                         last_practiced_at ASC
                LIMIT 1
                """,
                (self.user_id,)
            ).fetchone()

            if topic_row is None:
                topic_row = conn.execute(
                    """
                    SELECT topic
                    FROM grammar_progress
                    WHERE user_id = ?
                      AND mastery_score < 0.8
                      AND next_review_at IS NULL
                    ORDER BY mastery_score ASC,
                             consecutive_correct ASC,
                             last_practiced_at ASC
                    LIMIT 1
                    """,
                    (self.user_id,)
                ).fetchone()

        if topic_row is not None and topic_row["topic"]:
            return topic_row["topic"].strip().lower().replace(" ", "_")

        previous_topics_str = ", ".join(self.context["previous_grammar_topics"])

        prompt = f"""
        Твоя задача — выбрать грамматическую тему для следующего урока английского языка.

        Данные пользователя:
        - Уровень английского: {self.level}.
        - Уже изученные грамматические темы: {previous_topics_str}.

        Требования к выбору темы:

        1. Выбирай грамматическую тему, соответствующую уровню английского пользователя.
        2. Учитывай сложность грамматической конструкции, её применение и необходимые предварительные знания.
        3. Предпочитай темы, которые логично продолжают изучение грамматики и помогают постепенно расширять знания пользователя.
        4. Не выбирай темы, которые предполагают знание ещё не изученных грамматических конструкций более высокого уровня.
        5. Не повторяй уже изученные темы. Избегай также тем, которые являются частями, вариациями или другими формулировками уже изученных конструкций, если они не предполагают существенного углубления знаний.
        6. Стремись к разнообразию грамматических тем, не концентрируйся постоянно на одной группе конструкций.
        7. Если пользователь ещё не изучил многие базовые грамматические конструкции своего уровня, отдавай им приоритет перед более редкими или узкоспециализированными темами.

        Перед окончательным выбором мысленно проверь:
        - Соответствует ли тема уровню пользователя?
        - Не повторяет ли она уже изученный материал?
        - Есть ли у пользователя необходимые предварительные знания?

        Формат ответа:

        Верни только название одной конкретной грамматической темы на английском языке. Без пояснений, кавычек, нумерации и дополнительных комментариев. (например, "present simple", "conditionals", "modal verbs")
        """

        try:
            topic = ask(prompt).strip()
        except Exception as exc:
            logger.warning("Grammar topic generation failed: %s", exc)
            topic = ""
        return choose_fresh_grammar(topic, self.context["previous_grammar_topics"], self.level)

    def _get_card(self, word: str) -> dict | None:
        conn = get_vocabulary_connection()
        try:
            row = conn.execute(
                """
                SELECT word, meaning, translation, frequency_rank, easy_factor
                FROM cards
                WHERE user_id = ? AND lower(word) = lower(?)
                LIMIT 1
                """,
                (self.user_id, word)
            ).fetchone()
            if row is None:
                return None

            return {
                "word": row[0],
                "meaning": row[1],
                "translation": row[2],
                "frequency_rank": row[3],
                "easy_factor": row[4] if row[4] is not None else 2.5,
            }
        finally:
            conn.close()

    def _select_words(self, topic: str) -> list[dict]:
        """До пяти карточек для повтора, остальные слова берём из связей и по теме."""
        init_vocabulary_db(self.user_id)
        selected = []
        selected_keys = set()

        conn = get_vocabulary_connection()
        try:
            due_rows = conn.execute(
                """
                SELECT word, meaning, translation, frequency_rank, easy_factor
                FROM cards
                WHERE user_id = ?
                ORDER BY easy_factor, id
                LIMIT 5
                """,
                (self.user_id, )
            ).fetchall()

            for row in due_rows:
                word = str(row[0]).strip().lower()
                if not word or word in selected_keys:
                    continue
                selected.append({
                    "word": word,
                    "meaning": row[1],
                    "translation": row[2],
                    "frequency_rank": row[3],
                    "easy_factor": row[4],
                    "is_new": False,
                })
                selected_keys.add(word)

            needed = 7 - len(selected)
            if needed > 0:
                related_rows = conn.execute(
                    """
                    SELECT r.word, r.meaning, r.translation, r.frequency_rank
                    FROM relatives AS r
                    LEFT JOIN cards AS c
                      ON c.user_id = r.user_id AND c.word = r.word
                    WHERE r.user_id = ? AND c.id IS NULL
                    ORDER BY r.frequency_rank DESC
                    LIMIT ?
                    """,
                    (self.user_id, needed)
                ).fetchall()
        finally:
            conn.close()

        for row in related_rows if needed > 0 else []:
            word = str(row[0]).strip().lower()
            if not word or word in selected_keys:
                continue

            add_word(
                word,
                self.user_id,
                row[1] or "-",
                row[2] or "-",
                row[3] if row[3] is not None else "-"
            )
            card = self._get_card(word)
            if card:
                card["is_new"] = True
                selected.append(card)
                selected_keys.add(word)

        needed = 7 - len(selected)
        if needed > 0:
            generated = self._generate_words_for_topic(
                topic,
                count=needed,
                exclude_keys=selected_keys
            )

            for word in generated:
                if word in selected_keys:
                    continue

                add_word(word, self.user_id)

                card = self._get_card(word)
                if card:
                    card["is_new"] = True
                    selected.append(card)
                    selected_keys.add(word)

        random.shuffle(selected)
        # Лексика и чтение используют тот же формат, что и цели в API.
        return [
            {"item_key": card["word"], "display": card["translation"] or card["meaning"] or card["word"]}
            for card in selected[:7]
        ]

    def _generate_words_for_topic(self, topic: str, count: int, exclude_keys: set[str]) -> list[str]:
        prompt = f"""
        Сгенерируй {count} отдельных английских слов уровня {self.level}
        по теме "{topic}".

        Не используй следующие слова: {", ".join(exclude_keys)}.

        Верни только JSON-массив строк, например:
        ["journey", "suitcase", "destination"]
        Не добавляй переводы, определения или другие поля.
        """

        try:
            raw = ask(prompt)
            data = json.loads(raw)
            if not isinstance(data, list):
                raise ValueError("Ожидался JSON-массив слов")

            words = []
            seen = {word.lower() for word in exclude_keys}
            for item in data:
                if not isinstance(item, str):
                    continue
                word = item.strip().lower()
                if word and word not in seen:
                    words.append(word)
                    seen.add(word)
            return words[:count]

        except Exception as e:
            logger.warning(
                f"Word generation failed: {e}"
            )
            return []

    def build_lesson(self) -> dict:
        """Собирает полный урок со всеми типами заданий."""
        # Один экземпляр может собирать несколько уроков подряд.
        self.context = self._load_context()
        self.level = self.context["level"]
        started_at = datetime.now(timezone.utc).isoformat()

        self.vocab_topic = self._select_vocab_topic()
        self.grammar_topic = self._select_grammar_topic()

        logger.info(f"Lesson topics: vocab='{self.vocab_topic}', grammar='{self.grammar_topic}'")

        self.words = self._select_words(self.vocab_topic)

        if not self.words:
            return {"lesson_id": None, "exercises": []}

        # Как и на сайте, пропускаем отдельные неудачные задания, но не
        # показываем и не сохраняем занятие с одной задачей или одним разделом.
        sections = [
            [
                choose_the_correct_word(self.words, self.level, self.vocab_topic),
                make_pairs(self.words, self.level, self.vocab_topic),
            ],
            [
                correct_the_mistake(self.level, self.grammar_topic),
                choose_the_correct_sentence(self.level, self.grammar_topic),
            ],
            [
                choose_the_best_headline(self.words, self.level, self.vocab_topic),
                choose_the_correct_statements(self.words, self.level, self.vocab_topic),
            ],
            [
                translate_sentence(self.level, self.vocab_topic),
                write_about_topic(self.level, self.vocab_topic, self.context["goal"]),
            ],
        ]
        exercises = [task for section in sections for task in section if task]
        if len(exercises) < 4 or sum(any(section) for section in sections) < 2:
            return {"lesson_id": None, "exercises": []}

        words = [{"word": w["item_key"], "translation": w["display"]} for w in self.words]
        # Все внешние запросы завершены. Записываем готовое занятие одной транзакцией.
        with get_connection() as conn:
            lesson_id = conn.execute(
                """INSERT INTO lessons
                   (user_id, vocab_topic, grammar_topic, words_used, exercises, started_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    self.user_id, self.vocab_topic, self.grammar_topic,
                    json.dumps(words, ensure_ascii=False, allow_nan=False),
                    json.dumps(exercises, ensure_ascii=False, allow_nan=False),
                    started_at,
                ),
            ).lastrowid

        return {
            "id": lesson_id,
            "lesson_id": f"lesson_{lesson_id}",
            "vocab_topic": self.vocab_topic,
            "grammar_topic": self.grammar_topic,
            "level": self.level,
            "words": words,
            "exercises": exercises,
        }
