def get_words(user_id):
    """Здесь можно получить личный словарь по user_id."""
    return {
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
