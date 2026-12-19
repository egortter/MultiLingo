from script_tts import text_to_speech
from script_stt import speech_to_text

# 1. Генерируем аудио из текста
print("Введите текст: ", end = " ")
audio_file = text_to_speech(input())

# 2. Сразу проверяем и распознаём сгенерированный файл
check = speech_to_text(audio_file)
print("Вердикт:", check["verdict"])
print("Текст:", check["text"])
