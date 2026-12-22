from wordblast_loader import get_words_for_wordblast

def start_wordblast(level_id=1):
    words = get_words_for_wordblast("vocabulary", level_id=level_id, count=5)
    if words is None:
        return
    for w in words:
        print(w)

if __name__ == "__main__":
    start_wordblast(1)