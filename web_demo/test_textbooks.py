"""Integration tests for the practice routes with a private temporary SQLite file."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
from types import SimpleNamespace
import unittest

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

from parts import textbook_progress, textbooks

URL = "/api/textbooks"
USER = {"X-Test-User": "1"}
OTHER = {"X-Test-User": "2"}


class TextbookTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "practice.db"
        with self.connection() as db:
            db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
            db.execute("INSERT INTO users VALUES (1), (2)")
            db.execute("""
                CREATE TABLE attempts (
                    id INTEGER PRIMARY KEY, user_id INTEGER, activity_type TEXT,
                    duration_seconds INTEGER, score INTEGER, max_score INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(id, user_id)
                )""")
            db.execute("CREATE TABLE lesson_attempts (attempt_id INTEGER PRIMARY KEY, user_id INTEGER)")
        self.backend = SimpleNamespace(
            get_connection=self.connection, AttemptCreate=SimpleNamespace,
            record_attempt=self.record_attempt, _summary=self.summary,
            stats=lambda user: {"today": datetime.now(timezone.utc).date().isoformat(),
                                "activities": {}, "overall": {}},
        )
        self.bank = textbooks.load_bank()
        self.interest = next(iter(self.bank["B1"].values()))["interest"]
        self.profiles = {i: {"english_level": "B1", "interests": [self.interest]} for i in (1, 2)}
        self.client = self.worker()

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def record_attempt(payload, user, transaction):
        with transaction as db:
            cursor = db.execute("""
                INSERT INTO attempts(user_id, activity_type, score, max_score, duration_seconds)
                VALUES(?,?,?,?,?)
            """, (user["id"], payload.activity_type, payload.score, payload.max_score,
                  payload.duration_seconds))
            return {"id": cursor.lastrowid}

    @staticmethod
    def summary(rows, today):
        return dict(count=sum(r["attempts_count"] for r in rows),
                    total_seconds=sum(r["total_seconds"] for r in rows))

    def worker(self):
        def current_user(x_test_user: int = Header(None)):
            with self.connection() as db:
                if not db.execute("SELECT id FROM users WHERE id=?", (x_test_user,)).fetchone():
                    raise HTTPException(401)
            return x_test_user

        app = FastAPI()
        data = SimpleNamespace(backend=self.backend,
                               get_profile=self.profiles.__getitem__)
        textbooks.install(app, current_user, data)
        client = TestClient(app)
        self.addCleanup(client.close)
        return client

    def preview(self, level=None, user=USER):
        response = self.client.get(URL, headers=user, params={"level": level} if level else {})
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["cache-control"])
        return response.json()

    def start(self, level="B1", review=False, user=USER, status=200):
        response = self.client.post(URL + "/next", headers=user, json=dict(level=level, review=review))
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def answer(self, state, correct=True, user=USER, status=200):
        level, task = state["level"], state["task"]
        source = self.bank[level][task["id"]]
        choice = (source["answer"] + int(not correct)) % len(source["choices"])
        body = dict(level=level, id=task["id"], attempt=task["attempt"], choice=choice)
        response = self.client.post(URL + "/answer", headers=user, json=body)
        self.assertEqual(response.status_code, status, response.text)
        out = response.json()
        if status == 200:
            self.assertEqual(out["task"]["id"], task["id"])
            self.assertEqual(out["result"], dict(correct=correct, answer=source["answer"], why=source["why"]))
        return out

    def test_old_bookmark_pending_and_recorded_history(self):
        with self.connection() as db:
            db.execute("CREATE TABLE textbook_practice(user_id,level,task,choice)")
            db.execute("INSERT INTO textbook_practice VALUES (1,'B1','b1-01',NULL),(1,'B1','mlb-058',2)")
            db.execute("""INSERT INTO attempts(user_id,activity_type,score,max_score,duration_seconds)
                          VALUES(1,'grammar',1,1,25)""")
            db.execute("""INSERT INTO textbook_attempts VALUES(last_insert_rowid(),1,'B1','mlb-058','old',0)""")
        old = self.client.get(URL + "?level=B1&exercise=mlb-058", headers=USER).json()
        self.assertTrue(old["retired"])
        self.assertEqual(old["completed"], 0)
        self.assertIn(old["task"]["id"], self.bank["B1"])
        state = self.start()
        self.assertEqual(self.answer(state)["completed"], 1)
        with self.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM textbook_practice").fetchone()[0], 2)
        report = textbook_progress.report(self.backend, 1, self.bank)["sources"]["textbook"]
        self.assertEqual(report["overall"]["count"], 2)
        self.assertEqual(sum(row["completed"] for row in report["levels"]), 1)

    def test_profile_preview_resume_and_switch(self):
        initial = self.preview()
        self.assertEqual(initial["level"], "B1")
        self.assertFalse(initial["assigned"])
        self.assertNotIn("attempt", initial["task"])
        self.assertEqual(self.bank["B1"][initial["task"]["id"]]["interest"], self.interest)
        self.assertEqual(self.preview(), initial)
        assigned = self.start()
        self.assertTrue(assigned["task"]["attempt"])
        self.assertEqual(assigned["task"]["id"], initial["task"]["id"])
        self.assertEqual(self.start("C2")["profile_level"], "B1")
        self.client = self.worker()
        self.assertEqual(self.preview(), assigned)
        self.assertEqual(self.start(), assigned)
        self.assertEqual(self.answer(assigned)["completed"], 1)
        self.assertEqual(self.preview("C2")["completed"], 0)
        self.profiles[2] = {}
        self.assertEqual(self.preview(user=OTHER)["level"], "A1")

    def test_menu_preview_switch_and_read_only_history(self):
        def preview(key):
            return self.client.get(URL, headers=USER, params={"level": "B1", "exercise": key}).json()

        def select(key, replace=None, status=200):
            result = self.client.post(URL + "/next", headers=USER, json={
                "level": "B1", "id": key, "replace_attempt": replace})
            self.assertEqual(result.status_code, status, result.text)
            return result.json()

        first = self.preview()
        menu = first["exercises"]
        self.assertEqual(len(menu), first["total"])
        self.assertTrue(all(not t["done"] and not {"answer", "choice", "why", "attempt"} & t.keys()
                            for t in menu))
        a, b, c = [row["id"] for row in menu[:3]]
        self.assertEqual(preview(a)["task"]["id"], a)
        self.assertEqual(self.preview(), first)
        select("c1-01", status=422)
        initial = select(a)
        self.assertEqual(select(a), initial)
        other = preview(b)
        stale = other["replace_attempt"]
        self.assertEqual(stale, initial["task"]["attempt"])
        self.assertEqual(self.preview(), initial)
        select(b, status=409)
        chosen = select(b, stale)
        select(c, stale, status=409)
        self.assertEqual(self.preview(), chosen)
        self.answer(initial, status=409)
        checked = self.answer(chosen, correct=False)
        self.assertEqual(checked["completed"], 1)
        self.assertEqual([x["id"] for x in checked["exercises"] if x["done"]], [b])
        select(b, status=409)
        ongoing = select(c)
        past = preview(b)
        self.assertNotIn("attempt", past["task"])
        self.assertEqual(past["result"], checked["result"])
        self.assertNotEqual(past["result"]["answer"], past["choice"])
        self.assertEqual(self.preview(), ongoing)
        self.assertIsNone(self.client.get(URL, params={"level": "B1", "exercise": b},
                                          headers=OTHER).json()["result"])
        with self.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM textbook_attempts").fetchone()[0], 1)

    def test_all_levels_without_repeats_or_answer_leaks(self):
        for level in ("A1", "A2", "B1", "B2", "C1", "C2"):
            with self.subTest(level=level):
                tasks = self.bank[level]
                remaining, recent = set(tasks), []
                self.assertTrue(remaining)
                while remaining:
                    preview, state = self.preview(level), self.start(level)
                    for out in (preview, state):
                        self.assertIsNone(out["result"])
                        self.assertFalse({"answer", "why", "reference"} & out["task"].keys())
                        self.assertEqual(out["total"], len(tasks))
                        self.assertEqual(out["completed"], len(tasks) - len(remaining))
                    key = state["task"]["id"]
                    self.assertEqual(preview["task"]["id"], key)
                    self.assertIn(key, remaining)
                    interest = tasks[key]["interest"]
                    if any(tasks[k]["interest"] not in recent for k in remaining):
                        self.assertNotIn(interest, recent)
                    recent = [interest] + recent[:2]
                    remaining.remove(key)
                    result = self.answer(state)
                    self.assertEqual(result["completed"], len(tasks) - len(remaining))
                    self.assertEqual(result["mistakes"], 0)
                for out in (self.preview(level), self.start(level), self.start(level, review=True)):
                    self.assertIsNone(out["task"])

    def test_review_only_after_completion_and_stale_answers(self):
        self.start(review=True, status=409)
        mistakes = []
        total = len(self.bank["B1"])
        for i in range(total):
            state = self.start()
            if i < 2:
                mistakes.append(state)
            result = self.answer(state, correct=i >= 2)
            self.assertEqual(result["mistakes"], len(mistakes))
            if i < total - 1:
                self.start(review=True, status=409)
        self.assertIsNone(self.start()["task"])
        first = self.start(review=True)
        self.assertTrue(first["review"])
        self.assertEqual(self.preview(), first)
        self.assertEqual(first["task"]["id"], mistakes[0]["task"]["id"])
        self.assertNotEqual(first["task"]["attempt"], mistakes[0]["task"]["attempt"])
        self.answer(mistakes[0], correct=False, status=409)
        self.assertEqual(self.answer(first, correct=False)["mistakes"], len(mistakes))
        for index, old in enumerate(mistakes[1:] + mistakes[:1]):
            state = self.start(review=True)
            self.assertEqual(state["task"]["id"], old["task"]["id"])
            result = self.answer(state)
            self.assertEqual(result["mistakes"], len(mistakes) - index - 1)
            self.assertEqual(result["completed"], total)
        self.assertIsNone(self.start(review=True)["task"])
        report = textbook_progress.report(self.backend, 1, self.bank)["sources"]["textbook"]
        self.assertEqual(report["overall"]["count"], total + 3)
        self.assertEqual(report["legacy_completed"], 0)
        level = next(row for row in report["levels"] if row["level"] == "B1")
        self.assertEqual(level["completed"], total)
        self.assertEqual(level["mistakes"], 0)

    def test_progress_sources_history_and_retries(self):
        state = self.start()
        task = state["task"]
        source = self.bank["B1"][task["id"]]
        body = dict(level="B1", id=task["id"], attempt=task["attempt"],
                    choice=source["answer"], duration_seconds=19)
        for _ in range(2):
            r = self.client.post(URL + "/answer", headers=USER, json=body)
            self.assertEqual(r.status_code, 200)
        with self.connection() as db:
            db.execute("""INSERT INTO book_practice(user_id,level,task,attempt,review,choice,correct)
                          VALUES(1,'A1',?,'old',0,1,1)""", (next(iter(self.bank["A1"])),))
            db.execute("""INSERT INTO attempts(user_id,activity_type,score,max_score,duration_seconds)
                          VALUES(1,'grammar',0,1,7)""")
            db.execute("INSERT INTO lesson_attempts VALUES(last_insert_rowid(),1)")
            db.execute("""INSERT INTO attempts(user_id,activity_type,score,max_score,duration_seconds)
                          VALUES(1,'grammar',1,1,37)""")
        sources = textbook_progress.report(self.backend, 1, self.bank)["sources"]
        self.assertEqual(sources["personal"]["overall"], {"count": 1, "total_seconds": 7})
        book = sources["textbook"]
        self.assertEqual(book["overall"], {"count": 1, "total_seconds": 19})
        self.assertEqual(book["activities"][source["activity"]], book["overall"])
        self.assertEqual(book["daily"][0]["score_sum"], 100)
        self.assertEqual(book["legacy_completed"], 1)
        self.assertEqual(sum(r["completed"] for r in book["levels"]), 2)
        for other in textbook_progress.report(self.backend, 2, self.bank)["sources"].values():
            self.assertEqual(other["overall"]["count"], 0)
            self.assertEqual(other["daily"], [])

    def test_failed_progress_write_can_be_retried(self):
        state = self.start()
        with self.connection() as db:
            db.execute("""CREATE TRIGGER reject_source BEFORE INSERT ON textbook_attempts
                          BEGIN SELECT RAISE(ABORT, 'write failed'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.answer(state)
        self.assertEqual(self.preview(), state)
        with self.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 0)
            db.execute("DROP TRIGGER reject_source")
        self.assertEqual(self.answer(state)["completed"], 1)

    def test_user_isolation_and_validation(self):
        state = self.start()
        task = state["task"]
        body = dict(level="B1", id=task["id"], attempt=task["attempt"], choice=0)
        for headers in ({}, {"X-Test-User": "999"}):
            self.assertEqual(self.client.get(URL, headers=headers).status_code, 401)
            self.assertEqual(self.client.post(URL + "/next", headers=headers, json={"level":"B1"}).status_code, 401)
            self.assertEqual(self.client.post(URL + "/answer", headers=headers, json=body).status_code, 401)
        self.assertEqual(self.client.get(URL + "?level=Z9", headers=USER).status_code, 422)
        for extra in ({"choice": True}, {"choice": -1}, {"choice": len(task["choices"])}, {"uid": 2}, {"attempt": ""},
                      {"duration_seconds": -1}, {"duration_seconds": True}, {"duration_seconds": 3601}):
            response = self.client.post(URL + "/answer", headers=USER, json={**body, **extra})
            self.assertEqual(response.status_code, 422)
        self.answer(state, user=OTHER, status=409)
        other = self.start(user=OTHER)
        self.assertNotEqual(task["attempt"], other["task"]["attempt"])
        self.answer(state, user=OTHER, status=409)
        self.answer(state)
        self.assertEqual(self.preview(user=OTHER), other)

    def test_concurrent_workers_and_idempotent_response(self):
        clients = [self.client, self.worker()]
        barrier = Barrier(2)

        def post(i, route, payload):
            barrier.wait(timeout=5)
            return clients[i].post(URL + route, headers=USER, json=payload)

        with ThreadPoolExecutor(max_workers=2) as pool:
            starts = list(pool.map(lambda i: post(i, "/next", {"level":"B1"}), range(2)))
            self.assertEqual([r.status_code for r in starts], [200, 200])
            self.assertEqual(starts[0].json(), starts[1].json())
            task = starts[0].json()["task"]
            bodies = [dict(level="B1", id=task["id"], attempt=task["attempt"], choice=i) for i in range(2)]
            results = list(pool.map(lambda i: post(i, "/answer", bodies[i]), range(2)))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        winner = next(i for i, r in enumerate(results) if r.status_code == 200)
        retry = self.client.post(URL + "/answer", headers=USER, json=bodies[winner])
        self.assertEqual(retry.json(), results[winner].json())
        self.assertEqual(self.preview()["completed"], 1)
        with self.connection() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM textbook_attempts").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
