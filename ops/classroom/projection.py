"""Fixed MultiLingo teaching snapshot. No client SQL or parameters reach this connection."""
from contextlib import closing
import sqlite3

MAX_ROWS = 10_000

# lesson:1 through lesson:999999, with no suffixes, whitespace or extra digits.
_LESSON = """{key} COLLATE BINARY = 'lesson:' || CAST(substr({key},8) AS INTEGER)
             AND CAST(substr({key},8) AS INTEGER) BETWEEN 1 AND 999999"""
_ATTEMPT = _LESSON.format(key="a.activity_type") + " AND a.max_score=1 AND a.score IN (0,1)"
_QUERIES = {
    "users": """
        SELECT id, CASE WHEN learning_goal COLLATE BINARY IN ('travel','study','friends','work')
                        THEN learning_goal END AS learning_goal
        FROM main.users ORDER BY id""",
    "web_profiles": """
        SELECT user_id, CASE WHEN occupation COLLATE BINARY IN ('school','college','work','other')
                             THEN occupation END AS occupation
        FROM main.web_profiles ORDER BY user_id""",
    "interests": """
        SELECT id, user_id, name AS category FROM main.interests
        WHERE name COLLATE BINARY IN ('music','film','science','games','sport','arts') ORDER BY id""",
    "attempts": f"""
        SELECT a.id, a.user_id, a.activity_type, a.score, a.max_score
        FROM main.attempts a WHERE {_ATTEMPT} ORDER BY a.id""",
    "observations": f"""
        SELECT o.id, o.user_id, o.attempt_id, a.activity_type AS item_key, o.is_correct
        FROM main.observations o JOIN main.attempts a ON a.id=o.attempt_id AND a.user_id=o.user_id
        WHERE {_ATTEMPT} AND o.item_key COLLATE BINARY=a.activity_type
          AND o.item_type='topic' AND o.is_correct IN (0,1) ORDER BY o.id""",
    "goals": f"""
        SELECT id, user_id, item_key, attempts_count, correct_count, wrong_count, status
        FROM main.goals WHERE {_LESSON.format(key="item_key")} AND item_type='topic'
          AND status COLLATE BINARY IN ('learning','needs_review','mastered') ORDER BY id""",
}


def export(source: sqlite3.Connection) -> dict[str, dict]:
    """One consistent read. Oversize or malformed numeric data fails the entire snapshot."""
    result = {"sessions": {"columns": ["user_id", "session_count"], "rows": []}}
    remaining = MAX_ROWS
    source.execute("SAVEPOINT ml_projection")
    try:
        for table, sql in _QUERIES.items():
            with closing(source.execute(sql + " LIMIT ?", (remaining + 1,))) as cursor:
                columns = [column[0] for column in cursor.description]
                numbers = [i for i, name in enumerate(columns)
                           if name == "id" or name.endswith(("_id", "_count"))]
                rows = []
                for row in cursor:
                    if not remaining:
                        raise ValueError("Too many rows in teaching snapshot")
                    if any(type(row[i]) is not int or row[i] < 0 for i in numbers):
                        raise ValueError("Invalid id or count in teaching snapshot")
                    rows.append(list(row))
                    remaining -= 1
                result[table] = {"columns": columns, "rows": rows}
    finally:
        source.execute("RELEASE ml_projection")
    return result
