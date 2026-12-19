import json
import urllib.request
import re
from script_stt import speech_to_text

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen3:0.6b"



def _normalize_stt_text(text: str) -> str:
    text = re.sub(r"\bi\b", "I", text)
    text = re.sub(r"\bi'm\b", "I'm", text, flags=re.IGNORECASE)
    text = re.sub(r"\bi've\b", "I've", text, flags=re.IGNORECASE)
    text = re.sub(r"\bi'll\b", "I'll", text, flags=re.IGNORECASE)
    text = re.sub(r"\bi'd\b", "I'd", text, flags=re.IGNORECASE)
    return text.strip()


def _ask_ollama_json(system_prompt: str, user_prompt: str) -> dict:
    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.0},
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return json.loads(data["message"]["content"])


def evaluate_speaking(question: str, user_answer: str) -> dict:
    clean_text = _normalize_stt_text(user_answer)

    # Step 1: Relevance check
    rel_system = (
        "You check if an answer matches the given topic.\n"
        "Return JSON with keys:\n"
        "- on_topic: boolean (true if the answer directly addresses the topic, false if it is about something else)\n"
        "- score: integer from 1 to 10 (1-2 if off-topic, 4-6 if too short/partial, 7-10 if detailed and on-topic)\n"
        "No placeholders, only actual values. /no_think"
    )
    rel_res = _ask_ollama_json(
        rel_system, f"Topic: {question}\nAnswer: {clean_text}"
    )

    # Step 2: Grammar and vocabulary check
    lang_system = (
        "Find real English grammar mistakes in the text (wrong verb forms, agreement, articles, double negatives).\n"
        "Ignore capitalization, punctuation, and sentence boundaries.\n"
        "If there are no grammar mistakes, return an empty list.\n"
        "Return JSON with key 'errors' as a list of objects, each having 'bad' (exact phrase from text) and 'fix' (corrected phrase).\n"
        'Example when clean: {"errors": []}\n'
        'Example when broken: {"errors": [{"bad": "she go", "fix": "she goes"}]} /no_think'
    )
    lang_res = _ask_ollama_json(lang_system, f"Text: {clean_text}")

    # Filter out hallucinations and punctuation/case-only edits
    valid_mistakes = []
    lower_source = clean_text.lower()

    for err in lang_res.get("errors", []):
        if not isinstance(err, dict):
            continue
        bad = str(err.get("bad", "")).strip()
        fix = str(err.get("fix", "")).strip()
        if not bad or not fix:
            continue
        clean_bad = re.sub(r"[^\w\s']", "", bad).lower()
        clean_fix = re.sub(r"[^\w\s']", "", fix).lower()
        if clean_bad == clean_fix or clean_bad in ("wrong", "bad"):
            continue
        if clean_bad not in lower_source:
            continue
        valid_mistakes.append(f"{bad} -> {fix}")

    # Compute language_score deterministically
    err_count = len(valid_mistakes)
    if err_count == 0:
        language_score = 10
    elif err_count == 1:
        language_score = 9
    elif err_count == 2:
        language_score = 7
    else:
        language_score = max(2, 9 - err_count)

    on_topic = bool(rel_res.get("on_topic", True))
    relevance_score = int(rel_res.get("score", 5))
    if not on_topic and relevance_score > 2:
        relevance_score = 2

    if not on_topic:
        topic_msg = "The answer is off-topic."
    elif relevance_score >= 8:
        topic_msg = "The answer addresses the topic well with good detail."
    elif relevance_score >= 5:
        topic_msg = "The answer is on-topic, though it could be more detailed."
    else:
        topic_msg = "The answer barely addresses the topic."

    if err_count == 0:
        lang_msg = "No grammar or vocabulary mistakes were found."
    else:
        lang_msg = f"Found {err_count} language mistake(s)."

    return {
        "relevance_score": relevance_score,
        "language_score": language_score,
        "mistakes": valid_mistakes,
        "feedback": f"{topic_msg} {lang_msg}",
    }

def check_audio_answer(audio_path: str, question: str) -> dict:
    # 1. Распознаём речь через ваш скрипт
    stt_result = speech_to_text(audio_path)

    if stt_result["verdict"] != "OK":
        return {
            "status": "STT_ERROR",
            "message": stt_result["message"],
        }

    # 2. Оцениваем ответ через Qwen 3
    evaluation = evaluate_speaking(question, stt_result["text"])

    return {
        "status": "OK",
        "recognized_text": stt_result["text"],
        "evaluation": evaluation,
    }


if __name__ == "__main__":
    print("Question : ", end = " ")
    test_question = input()
    print("Path : " , end = " ")
    test_audio = input()  # Укажите путь к вашему аудиофайлу

    result = check_audio_answer(test_audio, test_question)
    print(json.dumps(result, ensure_ascii=False, indent=2))
