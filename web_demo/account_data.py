"""Адаптер анкеты и результатов уроков для базы аккаунтов."""

# В базе могут быть и другие интересы. Меняем только флажки нашей анкеты.
FORM_INTERESTS = {"music", "film", "science", "games", "sport", "arts"}


class AccountData:
    def __init__(self, backend):
        self.backend = backend

    def init_db(self):
        # Вызывается после backend.init_db(). Строка появляется при сохранении анкеты.
        with self.backend.get_connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS web_profiles (
                    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                    occupation TEXT,
                    hobbies TEXT NOT NULL DEFAULT ''
                )
            """)

    def get_profile(self, user_id):
        with self.backend.get_connection() as db:
            rows = db.execute("""
                SELECT u.learning_goal, p.occupation, p.hobbies, lower(i.name) AS interest
                FROM web_profiles p
                JOIN users u ON u.id = p.user_id
                LEFT JOIN interests i ON i.user_id = p.user_id
                WHERE p.user_id = ? ORDER BY i.id
            """, (user_id,)).fetchall()
        if not rows:
            return {}
        first = rows[0]
        return {
            "goal": first["learning_goal"] or None,
            "occupation": first["occupation"],
            "hobbies": first["hobbies"],
            "interests": [r["interest"] for r in rows if r["interest"] in FORM_INTERESTS],
        }

    def save_profile(self, user_id, profile):
        selected = profile.get("interests", [])
        # Все три изменения фиксируются одной транзакцией get_connection().
        with self.backend.get_connection() as db:
            db.execute("""
                UPDATE users SET learning_goal = ?,
                    updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                WHERE id = ?
            """, (profile.get("goal") or "", user_id))
            db.execute("""
                INSERT INTO web_profiles(user_id, occupation, hobbies) VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    occupation = excluded.occupation, hobbies = excluded.hobbies
            """, (user_id, profile.get("occupation"), profile.get("hobbies", "")))
            db.executemany(
                "DELETE FROM interests WHERE user_id = ? AND name = ? COLLATE NOCASE",
                [(user_id, name) for name in FORM_INTERESTS.difference(selected)],
            )
            db.executemany(
                "INSERT INTO interests(user_id, name) VALUES (?, ?) ON CONFLICT DO NOTHING",
                [(user_id, name) for name in selected if name in FORM_INTERESTS],
            )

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

    def get_progress(self, user_id):
        with self.backend.get_connection() as db:
            row = db.execute("""
                SELECT COUNT(*) AS attempts,
                       COUNT(CASE WHEN score = 1 THEN 1 END) AS correct,
                       COUNT(DISTINCT CASE WHEN score = 1 THEN activity_type END) AS solved
                FROM attempts WHERE user_id = ? AND activity_type GLOB 'lesson:[0-9]*'
            """, (user_id,)).fetchone()
        return dict(row)
