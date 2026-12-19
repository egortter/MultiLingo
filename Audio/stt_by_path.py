from script_stt import speech_to_text

print("Введите путь: " ,end = " ")
res = speech_to_text(input())

if res["verdict"] == "OK":
    print("Текст:", res["text"])
else:
    print(res["message"])  # Выведет просьбу записать аудио заново
