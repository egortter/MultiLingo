"""Профиль, интересы и результаты в схеме API Тимофея."""

FORM_INTERESTS = {"music", "film", "science", "games", "sport", "arts"}
PROFILE_FIELDS = ("display_name", "native_language", "english_level", "learning_goal", "study_frequency")


class AccountData:
    def __init__(self, backend):
        self.backend = backend

    def get_profile(self, user_id):
        # get_profile работает с уже загруженным пользователем. В ответ формы
        # попадают только разрешённые поля, независимо от расширения схемы.
        with self.backend.get_connection() as db:
            row = db.execute("""
                SELECT display_name, native_language, english_level, learning_goal, study_frequency
                FROM users WHERE id = ?
            """, (user_id,)).fetchone()
        profile = self.backend.get_profile(user=dict(row))
        interests = self.backend.get_interests(user={"id": user_id})
        if (not interests and not profile["learning_goal"] and not profile["study_frequency"]
                and not profile["native_language"] and profile["english_level"] == "A1"
                and profile["display_name"] in ("Learner", "")):
            return {}
        result = {field: profile[field] for field in PROFILE_FIELDS}
        result["goal"] = result.pop("learning_goal") or None
        result["interests"] = sorted(i["name"].lower() for i in interests
                                     if i["name"].lower() in FORM_INTERESTS)
        return result

    def save_profile(self, user_id, profile):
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

    def save_activity(self, user_id, activity_type, duration_seconds, score=None, max_score=None, *, observations=()):
        payload = self.backend.AttemptCreate(
            activity_type=activity_type, duration_seconds=duration_seconds, score=score,
            max_score=max_score, observations=list(observations),
        )
        return self.backend.create_attempt(payload, user={"id": user_id})["id"]

    def save_attempt(self, user_id, exercise_id, is_correct):
        # Результат уже проверен course.check_answer. Цель обновит API Тимофея.
        key = f"lesson:{exercise_id}"
        payload = self.backend.AttemptCreate(
            activity_type=key, score=int(is_correct), max_score=1,
            observations=[{
                "item_type": "topic", "key": key,
                "display": f"Задание {exercise_id}", "is_correct": is_correct,
            }],
        )
        return self.backend.create_attempt(payload, user={"id": user_id})["id"]

    def solved_exercises(self, user_id):
        with self.backend.get_connection() as db:
            rows = db.execute("""
                SELECT DISTINCT activity_type FROM attempts
                WHERE user_id = ? AND score = 1 AND activity_type GLOB 'lesson:[0-9]*'
            """, (user_id,)).fetchall()
        ids = (row["activity_type"].removeprefix("lesson:") for row in rows)
        return {int(key) for key in ids if key.isdecimal()}

    def get_progress(self, user_id):
        with self.backend.get_connection() as db:
            row = db.execute("""
                SELECT COUNT(*) AS attempts,
                       COUNT(CASE WHEN score = 1 THEN 1 END) AS correct,
                       COUNT(DISTINCT CASE WHEN score = 1 THEN activity_type END) AS solved
                FROM attempts WHERE user_id = ? AND activity_type GLOB 'lesson:[0-9]*'
            """, (user_id,)).fetchone()
        return dict(row)
