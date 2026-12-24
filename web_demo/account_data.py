"""Профиль, интересы и результаты в схеме API Тимофея."""

from parts import avatars, course

# До появления типов заданий номер хранился прямо в attempts.activity_type.
# Теперь он остаётся в наблюдении, чтобы различать задания внутри одного типа.
COURSE_RESULTS = """
    SELECT a.score, COALESCE(o.item_key, a.activity_type) AS exercise
    FROM attempts a
    LEFT JOIN observations o ON o.user_id = a.user_id AND o.attempt_id = a.id
        AND o.item_type = 'topic' AND o.item_key GLOB 'lesson:[0-9]*'
    WHERE a.user_id = ? AND (o.item_key IS NOT NULL OR a.activity_type GLOB 'lesson:[0-9]*')
"""

FORM_INTERESTS = {"music", "film", "science", "games", "sport", "arts"}
PROFILE_FIELDS = ("display_name", "native_language", "english_level", "learning_goal", "study_frequency")


def initialize_practice(db):
    # В attempts нет идентификатора варианта. Храним только лучший результат
    # и номера отвеченных вопросов, не создавая новых целей и попыток.
    db.execute("""
        CREATE TABLE IF NOT EXISTS practice_listening (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exercise_key TEXT NOT NULL,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            PRIMARY KEY (user_id, exercise_key)
        )""")
    db.execute("""
        CREATE TABLE IF NOT EXISTS practice_speaking (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            variant_id INTEGER NOT NULL,
            number INTEGER NOT NULL,
            PRIMARY KEY (user_id, variant_id, number)
        )""")


class AccountData:
    def __init__(self, backend):
        self.backend = backend
        self.on_profile_saved = None

    def get_avatar(self, user_id, level):
        with self.backend.get_connection() as db:
            row = db.execute("SELECT avatar FROM user_avatars WHERE user_id = ?", (user_id,)).fetchone()
        return avatars.visible(row["avatar"], level) if row else {}

    def get_profile(self, user_id):
        # get_profile работает с уже загруженным пользователем. В ответ формы
        # попадают только разрешённые поля, независимо от расширения схемы.
        with self.backend.get_connection() as db:
            row = db.execute("""
                SELECT display_name, native_language, english_level, learning_goal, study_frequency, avatar
                FROM users LEFT JOIN user_avatars ON user_avatars.user_id = users.id
                WHERE users.id = ?
            """, (user_id,)).fetchone()
        avatar = avatars.visible(row["avatar"], row["english_level"])
        profile = self.backend.get_profile(user=dict(row))
        interests = self.backend.get_interests(user={"id": user_id})
        if (not interests and not profile["learning_goal"] and not profile["study_frequency"]
                and not profile["native_language"] and profile["english_level"] == "A1"
                and profile["display_name"] in ("Learner", "")):
            return avatar
        result = {field: profile[field] for field in PROFILE_FIELDS}
        result.update(avatar)
        result["goal"] = result.pop("learning_goal") or None
        result["interests"] = sorted(i["name"].lower() for i in interests
                                     if i["name"].lower() in FORM_INTERESTS)
        return result

    def save_profile(self, user_id, profile):
        if "avatar" in profile:
            level = profile.get("english_level")
            if level is None:
                with self.backend.get_connection() as db:
                    level = db.execute("SELECT english_level FROM users WHERE id = ?", (user_id,)).fetchone()[0]
            avatars.check_choice(profile["avatar"], level)
        owner = {"id": user_id}
        fields = {k: profile[k] for k in PROFILE_FIELDS if k in profile}
        if "goal" in profile:
            fields["learning_goal"] = profile["goal"] or ""
        patch = self.backend.ProfilePatch(**fields)
        replacement = None
        if "interests" in profile:
            # Метод replace_interests заменяет весь список. Сохраняем приоритеты
            # и все темы ученика, которых нет среди кнопок этой формы.
            before = self.backend.get_interests(user=owner)
            selected = set(profile["interests"])
            existing = {i["name"].lower() for i in before}
            if existing.intersection(FORM_INTERESTS) != selected:
                items = [{"name": i["name"], "priority": i["priority"]} for i in before
                         if i["name"].lower() not in FORM_INTERESTS - selected]
                items.extend({"name": name} for name in sorted(selected - existing))
                if len(items) > 100:
                    from fastapi import HTTPException
                    raise HTTPException(422, "Можно сохранить до 100 интересов.")
                replacement = self.backend.InterestsReplace(items=items)
        if fields:
            self.backend.update_profile(patch, user=owner)
        if replacement is not None:
            self.backend.replace_interests(replacement, user=owner)
        if "avatar" in profile:
            with self.backend.get_connection() as db:
                db.execute("""
                    INSERT INTO user_avatars (user_id, avatar) VALUES (?, ?)
                    ON CONFLICT (user_id) DO UPDATE SET avatar = excluded.avatar
                """, (user_id, profile["avatar"]))
        if self.on_profile_saved and (fields or replacement is not None):
            self.on_profile_saved(user_id, profile_saved=True)

    def save_activity(self, user_id, activity_type, duration_seconds, score=None, max_score=None):
        payload = self.backend.AttemptCreate(
            activity_type=activity_type, duration_seconds=duration_seconds, score=score, max_score=max_score,
        )
        return self.backend.create_attempt(payload, user={"id": user_id})["id"]

    def record_listening(self, user_id, key, score, total):
        with self.backend.get_connection() as db:
            db.execute("""
                INSERT INTO practice_listening (user_id, exercise_key, score, total)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (user_id, exercise_key) DO UPDATE
                SET score = excluded.score, total = excluded.total
                WHERE excluded.score > practice_listening.score
            """, (user_id, key, score, total))

    def record_interview_question(self, user_id, variant_id, number):
        with self.backend.get_connection() as db:
            db.execute("""
                INSERT INTO practice_speaking (user_id, variant_id, number) VALUES (?, ?, ?)
                ON CONFLICT (user_id, variant_id, number) DO NOTHING
            """, (user_id, variant_id, number))

    def get_practice_history(self, user_id):
        with self.backend.get_connection() as db:
            listening = {key: {"score": score, "total": total} for key, score, total in db.execute("""
                SELECT exercise_key, score, total FROM practice_listening WHERE user_id = ?
            """, (user_id,))}
            speaking = {}
            for variant, number in db.execute("""
                SELECT variant_id, number FROM practice_speaking
                WHERE user_id = ? ORDER BY variant_id, number
            """, (user_id,)):
                speaking.setdefault(str(variant), []).append(number)
        return {"listening": listening, "speaking": speaking}

    def save_attempt(self, user_id, exercise_id, is_correct, duration_seconds=0):
        # Результат уже проверен course.check_answer. Цель обновит API Тимофея.
        key = f"lesson:{exercise_id}"
        # В старом примере №1 нужно выбрать подходящую фразу.
        activity = ("vocabulary" if exercise_id == course.TASK["exercise_id"]
                    else course.SECTIONS[course.EXERCISES[exercise_id]["section"]].lower())
        payload = self.backend.AttemptCreate(
            activity_type=activity, score=int(is_correct), max_score=1, duration_seconds=duration_seconds,
            observations=[{
                "item_type": "topic", "key": key,
                "display": f"Задание {exercise_id}", "is_correct": is_correct,
            }],
        )
        return self.backend.create_attempt(payload, user={"id": user_id})["id"]

    def solved_exercises(self, user_id):
        with self.backend.get_connection() as db:
            rows = db.execute(f"""
                SELECT DISTINCT exercise FROM ({COURSE_RESULTS}) WHERE score = 1
            """, (user_id,)).fetchall()
        ids = (row["exercise"].removeprefix("lesson:") for row in rows)
        return {int(key) for key in ids if key.isdecimal()}

    def get_progress(self, user_id):
        with self.backend.get_connection() as db:
            row = db.execute(f"""
                SELECT COUNT(*) AS attempts,
                       COUNT(CASE WHEN score = 1 THEN 1 END) AS correct,
                       COUNT(DISTINCT CASE WHEN score = 1 THEN exercise END) AS solved
                FROM ({COURSE_RESULTS})
            """, (user_id,)).fetchone()
        return dict(row)
