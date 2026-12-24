"""Чтение комплектов аудирования Андрея из eng_1_9. Ключи остаются на сервере."""
from dataclasses import dataclass, field
from pathlib import Path
import re


BASE = Path(__file__).resolve().parents[2]
ROOT = BASE / "eng_1_9"
if not ROOT.is_dir():
    ROOT = BASE / "Audio" / "Listening"
BLOCKS = (("1", "task_1"), ("2", "task_2"), ("3-9", "tasks_3_9"))


@dataclass(frozen=True)
class Question:
    text: str
    options: tuple[str, ...]


@dataclass(frozen=True)
class Exercise:
    block: str
    number: str
    instruction: str
    audio: Path
    statements: tuple[str, ...]
    questions: tuple[Question, ...]
    answers: tuple[int, ...] = field(repr=False)


def _read(path: Path) -> str:
    # В исходных текстах есть узкие неразрывные пробелы и невидимые знаки после дефисов.
    text = path.read_text(encoding="utf-8-sig").replace("\u2060", "")
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def _items(lines: list[str], labels: str) -> tuple[str, ...]:
    if len(lines) != len(labels):
        raise ValueError(f"Ожидалось строк с вариантами — {len(labels)}")
    items = []
    for line, label in zip(lines, labels):
        # Во втором задании встречаются обе формы, например A) и A.
        match = re.fullmatch(rf"{label}[.)] (.+)", line)
        if not match:
            raise ValueError(f"Неверная подпись варианта {label}")
        items.append(match[1])
    return tuple(items)


def _parse(block: str, text: str, key: str):
    statements, questions = (), ()
    if block == "3-9":
        groups = [part.splitlines() for part in text.split("\n---\n")]
        digits = key.split("\n---\n")
        if len(groups) != 7 or any(len(lines) != 4 for lines in groups):
            raise ValueError("Ожидалось семь вопросов по три варианта с разделителями ---")
        if len(digits) != 7 or any(len(d) != 1 for d in digits):
            raise ValueError("Ожидалось семь ключей с разделителями ---")
        questions = tuple(Question(lines[0], _items(lines[1:], "123")) for lines in groups)
        key = "".join(digits)
    else:
        lines = text.splitlines()
        if block == "2" and lines and lines[-1].startswith("Запишите в ответ"):
            lines.pop()
        statements = _items(lines, "1234567" if block == "1" else "ABCDEFG")

    if block == "1":
        if not re.fullmatch("[1-7]{6}", key) or len(set(key)) != 6:
            raise ValueError("Для шести говорящих нужны разные номера от 1 до 7")
    elif not re.fullmatch("[1-3]{7}", key):
        raise ValueError("В ключе должно быть семь цифр от 1 до 3")
    return statements, questions, tuple(map(int, key))


def load_bank(root: Path = ROOT) -> dict[str, Exercise]:
    """Собрать комплекты в порядке блоков и номеров. Без материалов вернуть пустой словарь."""
    root = Path(root)
    bank = {}
    for block, name in BLOCKS:
        folder = root / name
        if not folder.is_dir():
            continue
        instruction = _read(folder / f"head_{name}.txt")
        if not instruction:
            raise ValueError(f"Пустая инструкция в {name}")
        numbers = {m[1] for path in folder.iterdir()
                   if (m := re.fullmatch(r"([0-9]+)(?:\.mp3|(?:_ans)?\.txt)", path.name))}
        for number in sorted(numbers, key=int):
            audio = folder / f"{number}.mp3"
            if audio.is_symlink() or not audio.is_file() or not audio.stat().st_size:
                raise ValueError(f"Нет записи {name}/{audio.name}")
            text = _read(folder / f"{number}.txt")
            key = _read(folder / f"{number}_ans.txt")
            try:
                statements, questions, answers = _parse(block, text, key)
            except ValueError as exc:
                raise ValueError(f"{name}/{number} — {exc}") from exc
            bank[f"{block}-{number}"] = Exercise(
                block, number, instruction, audio, statements, questions, answers
            )
    return bank
