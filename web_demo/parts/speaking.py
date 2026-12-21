"""Интервью ЕГЭ и диалог первого урока."""
from functools import lru_cache
from pathlib import Path
import re

BANK = Path(__file__).resolve().parents[2] / "Audio" / "Speaking" / "task_41"

# Короткие подписи для выбора темы. Сами вопросы читаем из файлов Андрея.
TOPICS = {
    10723: "Спорт в регионе", 10724: "Хобби", 10725: "Дружба",
    10726: "Экстремальный спорт", 10727: "Школа", 10728: "Жизнь в городе",
    10729: "Семья и поездки", 10730: "Здоровый образ жизни", 10731: "Путешествия",
    10732: "Загрязнение среды", 10733: "Высшее образование", 10734: "Летние каникулы",
    10735: "Технологии в учёбе", 10736: "Праздники", 10737: "Выбор профессии",
    10738: "Наука и изобретения", 10739: "Музыка", 10740: "Кино",
    10741: "Искусство", 10742: "Английский язык", 11398: "Завтрак в семье",
    12202: "Спорт и форма", 12204: "Поход в музей", 12205: "Иностранные языки",
    12206: "Праздничные традиции", 12207: "Времена года", 12208: "Транспорт",
    12209: "Животные", 12210: "Живопись", 12211: "Чтение", 12212: "Покупки",
    13078: "Изучение языков", 13246: "Спорт и форма", 13346: "Школьные экскурсии",
    13463: "Профессия и семья", 13464: "История", 13465: "Волонтёрство",
    13466: "Забота о здоровье", 13467: "Семейные традиции", 13468: "Туризм в регионе",
    13596: "Культурное наследие", 13795: "Природа и переработка отходов",
    13925: "Музеи и школьники", 14042: "Поэзия", 14177: "Одежда и мода",
    14322: "Социальные сети", 14416: "Планы на будущее", 14709: "Летняя подработка",
    14764: "Дом и район", 14982: "Городские парки", 15251: "Любимый завтрак",
    15451: "Питание и перекусы",
}


def load_interviews(folder: Path) -> dict:
    by_id = {}
    for path in folder.glob("*.txt"):
        match = re.fullmatch(r"([1-9][0-9]*)_([1-5])", path.stem)
        if not match:
            continue
        variant, number = map(int, match.groups())
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        # У одной реплики бывает две части. На них даётся один ответ.
        line = text.partition("Interviewer:")[2].replace("\u2060", "")
        question = " ".join(line.split())
        if question:
            by_id.setdefault(variant, {})[number] = question

    return {
        variant: {
            "id": variant,
            "title": TOPICS.get(variant, "Интервью"),
            "questions": [questions[n] for n in range(1, 6)],
        }
        for variant, questions in sorted(by_id.items()) if len(questions) == 5
    }


@lru_cache(maxsize=1)
def interviews() -> dict:
    return load_interviews(BANK)


def for_voice(question: str) -> str:
    """VITS-LJS пропускает цифры и слова вне американского словаря."""
    words = {
        "favourite": "favorite", "neighbourhood": "neighborhood", "10": "ten",
        "English's": "English is",  # Окончание притяжательной формы звучит как /ɪz/.
        "parents's": "parents",
    }
    text = question.replace("’", "'").replace("—", ",")
    return re.sub(r"\b[\w']+\b", lambda m: words.get(m[0], m[0]), text)


def get_prompt(user_id):
    """Здесь можно подобрать ситуацию для текущего урока ученика."""
    return {
        "situation": "Разговор на улице",
        "instruction": (
            "Ты в Лондоне и ищешь вокзал. Прохожий предлагает помощь. "
            "Ответь ему вслух и спроси дорогу."
        ),
        "line": "Hi there! Can I help you?",
        "example": "Yes, please! How do I get to the station?",
    }
