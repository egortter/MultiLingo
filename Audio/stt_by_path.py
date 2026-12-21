import sys
from script_zipgs import create_recognizer, transcribe

_recognizer = None


def stt_by_path(audio_path: str) -> dict:
    global _recognizer
    if _recognizer is None:
        _recognizer = create_recognizer(num_threads=2)

    clean_path = audio_path.strip().strip('"').strip("'")
    return transcribe(clean_path, recognizer=_recognizer)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        file_path = sys.argv[1]
    else:
        file_path = input("Введите путь к аудиофайлу (или перетащите его сюда): ")

    try:
        res = stt_by_path(file_path)
        print(res["status"])
        print("Текст:", res["text"])
    except Exception as e:
        print(f"Ошибка: {e}")
        sys.exit(1)
