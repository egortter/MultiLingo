import os, re, struct, sys
import av, sherpa_onnx
from spellchecker import SpellChecker

base_dir = os.path.dirname(os.path.abspath(__file__))
zip_dir = os.path.join(base_dir, "sherpa-onnx-zipformer-en-2023-06-26")
whisp_dir = os.path.join(base_dir, "sherpa-onnx-whisper-tiny")

# 1. Детектор языка (Whisper проверяет первые 30 секунд)
_lang_detector = sherpa_onnx.OfflineRecognizer.from_whisper(
    encoder=os.path.join(whisp_dir, "tiny-encoder.int8.onnx"),
    decoder=os.path.join(whisp_dir, "tiny-decoder.int8.onnx"),
    tokens=os.path.join(whisp_dir, "tiny-tokens.txt"),
    language="", num_threads=4,
)

# 2. Основной распознаватель английского текста (Zipformer)
_recognizer = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=os.path.join(zip_dir, "encoder-epoch-99-avg-1.int8.onnx"),
    decoder=os.path.join(zip_dir, "decoder-epoch-99-avg-1.int8.onnx"),
    joiner=os.path.join(zip_dir, "joiner-epoch-99-avg-1.int8.onnx"),
    tokens=os.path.join(zip_dir, "tokens.txt"),
    num_threads=4,
)

_spell = SpellChecker(language="en")
SAMPLE_RATE = 16000

_ERROR_MSG = (
    "Пожалуйста, запишите аудио заново: невозможно распознать речь "
    "или в файле используется другой язык (требуется чистый английский)."
)

def _load_audio_16k_mono(source, *, max_seconds=None, container_format=None) -> list[float]:
    samples = []
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)

    def append_frames(frames):
        for frame in frames:
            if max_seconds and len(samples) + frame.samples > max_seconds * SAMPLE_RATE:
                raise ValueError("Слишком длинная запись")
            # В конце буфера могут быть байты выравнивания.
            samples.extend(struct.unpack_from(f"<{frame.samples}f", frame.planes[0]))

    with av.open(source, format=container_format) as container:
        if not container.streams.audio:
            raise ValueError("Нет звуковой дорожки")
        for frame in container.decode(audio=0):
            append_frames(resampler.resample(frame))
        append_frames(resampler.resample(None))
    return samples


def _fail() -> dict:
    return {"verdict": "ERROR", "text": "", "message": _ERROR_MSG}

def speech_to_text(audio_path: str) -> dict:
    audio_path = audio_path.strip().strip('"').strip("'")
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Файл не найден: {audio_path}")

    return recognize(audio_path)


def recognize(source, *, max_seconds=None, container_format=None) -> dict:
    """Распознать файл или поток в памяти без сохранения записи ученика."""
    samples = _load_audio_16k_mono(source, max_seconds=max_seconds, container_format=container_format)
    if not samples:
        return _fail()

    # Шаг 1: Whisper проверяет язык на первых 30 секундах
    probe_30s = samples[: SAMPLE_RATE * 30]
    s_lang = _lang_detector.create_stream()
    s_lang.accept_waveform(SAMPLE_RATE, probe_30s)
    _lang_detector.decode_stream(s_lang)

    detected_lang = s_lang.result.lang.strip().lower()
    whisper_text = s_lang.result.text.strip()

    if not whisper_text or detected_lang != "en" or re.search(r"[а-яА-ЯёЁ]", whisper_text):
        return _fail()

    # Шаг 2: Вердикт OK — передаём весь файл в точный Zipformer EN
    padded = [0.0] * int(0.3 * SAMPLE_RATE) + samples
    s_zip = _recognizer.create_stream()
    s_zip.accept_waveform(SAMPLE_RATE, padded)
    _recognizer.decode_stream(s_zip)

    raw_text = s_zip.result.text.strip()
    text = raw_text.capitalize() if raw_text.isupper() else raw_text

    if not text or re.search(r"[а-яА-ЯёЁ]", text):
        return _fail()

    # Шаг 3: Проверка чистоты английского словаря (минимум 80% известных слов)
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words:
        return _fail()

    unknown = _spell.unknown(words)
    if ((len(words) - len(unknown)) / len(words)) < 0.80:
        return _fail()

    return {
        "verdict": "OK",
        "text": text,
        "message": "OK"
    }

if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(speech_to_text(sys.argv[1]))
