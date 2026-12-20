def get_round(user_id):
    """Здесь можно выбрать пять слов из словаря ученика и убрать по одной букве."""
    return {
        "pairs": [
            {"masked": "sta_ion", "meaning": "вокзал"},
            {"masked": "ti_ket", "meaning": "билет"},
            {"masked": "bri_ge", "meaning": "мост"},
            {"masked": "st_eet", "meaning": "улица"},
            {"masked": "mus_um", "meaning": "музей"},
        ],
        "letters": ["r", "d", "t", "e", "c"],
        "clue": "A small, furry pet that says “meow”.",
    }
