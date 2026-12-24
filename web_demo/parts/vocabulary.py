def get_words(user_id):
    """Здесь можно получить личный словарь по user_id."""
    result = {
        "learned": [
            {"word": "station", "meaning": "вокзал, станция"},
            {"word": "ticket", "meaning": "билет"},
            {"word": "bridge", "meaning": "мост"},
            {"word": "street", "meaning": "улица"},
            {"word": "museum", "meaning": "музей"},
        ],
        "upcoming": [
            {"word": "backpack", "meaning": "рюкзак"},
            {"word": "crossroads", "meaning": "перекрёсток"},
        ],
    }
    result["cards"] = [dict(word=c["word"], translation=c["meaning"]) for c in result["learned"]]
    return result


class Unavailable(RuntimeError):
    pass


def hidden_words(user_id):
    return set()
