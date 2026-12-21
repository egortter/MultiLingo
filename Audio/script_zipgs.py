import glob
import os
import re
import struct
import sys
import av
import sherpa_onnx
from spellchecker import SpellChecker

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "sherpa-onnx-zipformer-gigaspeech-2023-12-12")
SAMPLE_RATE = 16000

_spell = SpellChecker(language="en")

def _find_file(directory: str, pattern: str) -> str:
    matches = glob.glob(os.path.join(directory, pattern))
    if not matches:
        raise FileNotFoundError(f"Не найден файл '{pattern}' в папке {directory}")
    return matches[0]

def create_recognizer(num_threads: int = 2) -> sherpa_onnx.OfflineRecognizer:
    """Создаёт и возвращает распознаватель (вызывать 1 раз при старте программы)."""
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=_find_file(MODEL_DIR, "encoder-*.int8.onnx"),
        decoder=_find_file(MODEL_DIR, "decoder-*.int8.onnx"),
        joiner=_find_file(MODEL_DIR, "joiner-*.int8.onnx"),
        tokens=os.path.join(MODEL_DIR, "tokens.txt"),
        num_threads=num_threads,
    )

def _load_audio_16k(path: str) -> list[float]:
    pad = [0.0] * int(0.15 * SAMPLE_RATE)
    samples = list(pad)
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            for rf in resampler.resample(frame):
                raw = bytes(rf.planes[0])
                samples.extend(struct.unpack(f"<{len(raw)//4}f", raw))
    samples.extend(pad)
    return samples

def _clean_text(text: str) -> str:
    text = re.sub(r"\b(\w+)(?:[\s-]+\1){2,}\b", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"\b((?:\w+\s+){1,6}\w+)(?:\s+\1){2,}\b", r"\1", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()

def check_english_strict(text: str, min_total_ratio: float = 0.80, window_size: int = 5) -> bool:
    """Проверяет общий процент английских слов и ищет вставки чужой речи скользящим окном."""
    if not text or re.search(r"[а-яА-ЯёЁ]", text):
        return False

    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return False

    unknown = _spell.unknown(words)
    total_ratio = (len(words) - len(unknown)) / len(words)
    if total_ratio < min_total_ratio:
        return False

    # Защита от смешанной речи: если в любых 5 словах подряд >= 3 незнакомых (транслит русской вставки)
    if len(words) >= window_size:
        for i in range(len(words) - window_size + 1):
            window = words[i : i + window_size]
            bad_in_window = sum(1 for w in window if w in unknown)
            if bad_in_window >= 3:
                return False

    return True

def transcribe(audio_path: str, recognizer=None) -> dict:
    """Распознаёт аудиофайл целиком (или блоками по 39 сек) и проверяет язык."""
    if not os.path.isfile(audio_path):
        raise FileNotFoundError(f"Аудиофайл не найден: {audio_path}")

    if recognizer is None:
        recognizer = create_recognizer()

    samples = _load_audio_16k(audio_path)
    max_chunk = int(39.0 * SAMPLE_RATE)
    overlap = int(0.4 * SAMPLE_RATE)
    step = max_chunk - overlap

    parts = []
    for start in range(0, len(samples), step):
        chunk = samples[start : start + max_chunk]
        if len(chunk) < int(0.2 * SAMPLE_RATE):
            continue
        stream = recognizer.create_stream()
        stream.accept_waveform(SAMPLE_RATE, chunk)
        recognizer.decode_stream(stream)
        txt = _clean_text(stream.result.text)
        if txt:
            parts.append(txt)
        if start + max_chunk >= len(samples):
            break

    full_text = _clean_text(" ".join(parts))
    valid_en = check_english_strict(full_text)

    if not full_text:
        status = "Речь не обнаружена."
    elif valid_en:
        status = "OK: чистая английская речь."
    else:
        status = "ВНИМАНИЕ: речь не на английском или обнаружено смешение языков."

    return {
        "is_english_only": valid_en,
        "status": status,
        "text": full_text,
    }

if __name__ == "__main__":
    file_path = sys.argv[1] if len(sys.argv) > 1 else input("Введите путь к аудиофайлу: ")
    file_path = file_path.strip().strip('"').strip("'")
    res = transcribe(file_path)
    print(res["status"])
    print("Текст:", res["text"])
