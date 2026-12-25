"""Выбор темы без доступа к сети и данным других учеников. История от новых к старым."""
import re

# Различия в написании не должны превращать повтор в новую тему.
_ALIASES = {
    "gaming": "games", "video_gaming": "games", "computer_games": "games",
    "video_games": "games", "video_game": "games", "playing_video_games": "games",
    "sports": "sport", "travelling": "travel", "traveling": "travel",
    "movies": "film", "films": "film", "cinema": "film",
    "daily_routine": "daily_life", "daily_routines": "daily_life",
    "everyday_life": "daily_life", "simple_past": "past_simple",
    "simple_present": "present_simple", "present_progressive": "present_continuous",
}
_SITUATIONS = {
    "travel": ("at_the_airport", "asking_for_directions", "a_train_journey"),
    "music": ("a_live_concert", "learning_an_instrument", "a_favourite_song"),
    "film": ("at_the_cinema", "a_film_review", "favourite_characters"),
    "science": ("the_night_sky", "a_science_museum", "weather_forecasts"),
    "games": ("board_games", "a_team_challenge", "planning_a_game_night"),
    "sport": ("a_team_practice", "a_bike_ride", "a_school_tournament"),
    "arts": ("a_gallery_visit", "taking_photos", "drawing_a_portrait"),
}
_EVERYDAY = ("at_the_cafe", "weekend_plans", "shopping_for_clothes", "a_day_at_school",
             "getting_around_town", "making_dinner", "a_trip_to_the_park", "meeting_friends")
_RULES = {
    "A1": ("present_simple", "plural_nouns", "there_is_and_there_are", "possessive_adjectives"),
    "A2": ("past_simple", "comparatives", "present_continuous", "countable_and_uncountable_nouns"),
    "B1": ("present_perfect", "first_conditional", "past_continuous", "relative_clauses"),
    "B2": ("reported_speech", "third_conditional", "passive_voice", "past_perfect"),
    "C1": ("inversion", "mixed_conditionals", "participle_clauses", "modal_perfects"),
    "C2": ("cleft_sentences", "ellipsis", "substitution", "advanced_inversion"),
}


def _key(value):
    return re.sub(r"[^a-z]+", "_", (value or "").casefold()).strip("_")


def _family(value):
    key = _key(value)
    return _ALIASES.get(key, key)


def _select(proposed, previous, choices):
    recent = [_family(topic) for topic in previous[:30]]
    primary = _key(proposed)
    if primary and len(primary) <= 59 and _family(primary) not in recent[:3]:
        return primary
    # Вариант модели повторился. Из подходящих сюжетов берём тот, которого
    # дольше всего не было. При равенстве сохраняем порядок интересов.
    def distance(choice):
        family = _family(choice)
        return recent.index(family) if family in recent else len(recent)
    return max(choices, key=distance)


def choose_fresh_topic(proposed: str, previous: list[str], interests: list[str]) -> str:
    themes = [_SITUATIONS[name] for name in interests if name in _SITUATIONS]
    suggested = [topic for group in zip(*themes) for topic in group]
    return _select(proposed, previous, [*suggested, *_EVERYDAY])


def choose_fresh_grammar(proposed: str, previous: list[str], level: str) -> str:
    """Применять только к новому материалу. Назначенное повторение приоритетнее."""
    return _select(proposed, previous, _RULES.get(level, _RULES["A2"]))
