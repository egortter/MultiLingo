from cloud_ru import ask

def get_frequency(word):
    ans = ask(f"Оцени целым числом простоту слова {word!r} от 0 до 100 где 100 означает очень просто, 0 очень сложно. Выведи это число и ничего более")

    try:
        return float(ans.split()[0].strip(".,"))
    except (ValueError, IndexError):
        return 0.0
    
def get_meaning(word):
    ans = ask(f"Переведи английское слово {word!r} на русский в самом популярном значении. Верни только перевод, ничего больше.")
    return ans.strip()

def get_sentence(word):
    ans = ask(f"Напиши только одно простое предложение со словом {word!r} и в следующей строке перевод, ничего кроме этого писать не надо")
    
    return ans