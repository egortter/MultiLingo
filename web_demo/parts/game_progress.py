"""Checked puzzles and per-word review from the learner's own game cards."""
from collections import OrderedDict
from dataclasses import dataclass
from math import ceil
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field

from parts import games


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Submission(StrictModel):
    round_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{32}$")
    duration_seconds: int = Field(ge=0, le=3600)


class Miss(StrictModel):
    index: int = Field(ge=0, le=14)
    letter: str = Field(pattern=r"^[a-z]$")


class CrosswordSubmission(Submission):
    answers: list[Annotated[str, Field(pattern=r"^[a-z]{2,15}$")]] = Field(min_length=1, max_length=15)
    first_answers: list[Miss | None] = Field(min_length=1, max_length=15)


class WordPosition(StrictModel):
    row: int = Field(ge=0, le=11)
    col: int = Field(ge=0, le=11)
    direction: Literal["across", "down"]
    length: int = Field(ge=3, le=12)


class Grid(StrictModel):
    rows: list[Annotated[str, Field(pattern=r"^[A-Z]{8,12}$")]] = Field(min_length=8, max_length=12)
    words: list[WordPosition] = Field(min_length=1, max_length=14)


Path = Annotated[list[Annotated[int, Field(ge=0, le=143)]], Field(min_length=2, max_length=2)]


class FillwordSubmission(Submission):
    paths: list[Path] = Field(min_length=1, max_length=14)


def _require(valid):
    if not valid:
        raise HTTPException(422, "Check the puzzle and try again.")


def grid_paths(grid, cards, hidden):
    """Derive targets from the board. A miss in random filler has no target word."""
    size = len(grid.rows)
    _require(size in (8, 10, 12) and all(len(row) == size for row in grid.rows))
    _require(len(grid.words) <= {8: 6, 10: 10, 12: 14}[size])
    available = {(card.get("word") or "").strip().lower() for card in cards
                 if (card.get("translation") or "").strip() not in ("", "-")}
    available.difference_update(hidden)
    paths = set()
    for pos in grid.words:
        down = pos.direction == "down"
        _require(pos.row < size and pos.col < size and
                 (pos.row if down else pos.col) + pos.length <= size)
        word = "".join(grid.rows[pos.row + i if down else pos.row][pos.col if down else pos.col + i]
                       for i in range(pos.length)).lower()
        _require(word in available)
        available.remove(word)
        start = pos.row * size + pos.col
        paths.add((start, start + (pos.length - 1) * (size if down else 1)))
    return frozenset(paths)


@dataclass
class Puzzle:
    started: float
    targets: tuple | frozenset
    personal: bool
    progress: games.RoundProgress


# Same single-worker lifetime and retry semantics as the other two games.
_ROUNDS = OrderedDict()
_LOCK = Lock()
TTL = 3600
MAX_ROUNDS = 512


def _issue(uid, kind, targets, personal):
    token = token_urlsafe(24)
    with _LOCK:
        now = monotonic()
        while _ROUNDS and (len(_ROUNDS) >= MAX_ROUNDS or next(iter(_ROUNDS.values())).started <= now - TTL):
            _ROUNDS.popitem(last=False)
        _ROUNDS[uid, kind, token] = Puzzle(now, targets, personal, games.RoundProgress())
    return token


def _lookup(uid, kind, attempt):
    with _LOCK:
        puzzle = _ROUNDS.get((uid, kind, attempt.round_id))
    if not puzzle or (elapsed := monotonic() - puzzle.started) >= TTL:
        raise HTTPException(410, "Start a new puzzle.")
    return puzzle, min(attempt.duration_seconds, ceil(elapsed))


def crossword_round(uid, payload):
    targets = tuple((w["word"], w["translation"]) for w in payload["words"])
    token = _issue(uid, "crossword", targets, payload["source"] == "personal")
    return {**payload, "round_id": token}


def install(app, current_user, data, vocabulary):
    @app.post("/api/games/crossword/check")
    def check_crossword(attempt: CrosswordSubmission, user_id: int = Depends(current_user)):
        puzzle, seconds = _lookup(user_id, "crossword", attempt)
        _require(len(attempt.answers) == len(attempt.first_answers) == len(puzzle.targets))
        missed = []
        for (word, translation), answer, miss in zip(puzzle.targets, attempt.answers, attempt.first_answers):
            _require(word == answer)
            if miss:
                _require(miss.index < len(word) and miss.letter != word[miss.index])
                if puzzle.personal:
                    missed.append((word, translation))
        puzzle.progress.record(data.save_activity, user_id, "minigame_crossword", seconds, missed)
        return {"saved": True}

    @app.post("/api/games/fillword")
    def fillword(grid: Grid, response: Response, user_id: int = Depends(current_user)):
        response.headers["Cache-Control"] = "private, no-store"
        targets = grid_paths(grid, vocabulary.get_words(user_id)["cards"], vocabulary.hidden_words(user_id))
        return {"round_id": _issue(user_id, "fillword", targets, True)}

    @app.post("/api/games/fillword/check")
    def check_fillword(attempt: FillwordSubmission, user_id: int = Depends(current_user)):
        puzzle, seconds = _lookup(user_id, "fillword", attempt)
        _require(len(attempt.paths) == len(puzzle.targets)
                 and {tuple(path) for path in attempt.paths} == puzzle.targets)
        puzzle.progress.record(data.save_activity, user_id, "minigame_fillword", seconds)
        return {"saved": True}


def attach_mistakes(db, user_id, activities, hidden):
    """Show at most five distinct visible words per game, most recent first."""
    if not any(k.startswith("minigame_") for k in activities):
        return
    rows = db.execute("""
        SELECT a.activity_type, o.item_key, MAX(a.id) AS latest
        FROM attempts a JOIN observations o ON o.attempt_id=a.id AND o.user_id=a.user_id
        WHERE a.user_id=? AND a.activity_type IN
            ('minigame_crossword', 'minigame_wordblast', 'minigame_snake')
          AND o.item_type='word' AND o.is_correct=0
        GROUP BY a.activity_type, o.item_key ORDER BY latest DESC, o.item_key
    """, (user_id,))
    for activity, word, _ in rows:
        if activity in activities and word.casefold() not in hidden:
            words = activities[activity].setdefault("recent_mistakes", [])
            if len(words) < 5:
                words.append(word)
