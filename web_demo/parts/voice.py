"""Связь учебного сайта с локальными моделями из соседней папки Audio."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Lock

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "Audio"
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

# Модели создаются при первом обращении. Остальные страницы работают и без них.
_lock = Lock()


def _check_models(*paths):
    for path in paths:
        model = AUDIO / path
        if not model.is_file() or model.stat().st_size < 1024:
            raise RuntimeError(f"Нужна модель из Git LFS: {path}")


@lru_cache(maxsize=8)
def synthesize(text: str) -> bytes:
    with _lock:
        _check_models("vits-ljs/vits-ljs.onnx", "vits-ljs/lexicon.txt", "vits-ljs/tokens.txt")
        try:
            from Audio.script_tts import text_to_speech

            with TemporaryDirectory() as folder:
                path = text_to_speech(text, output_filename=str(Path(folder) / "clip.wav"))
                return Path(path).read_bytes()
        except (ImportError, OSError, TypeError, ValueError) as exc:
            raise RuntimeError("Не удалось запустить озвучку") from exc


def transcribe(content: bytes) -> str:
    # Не передаём декодеру имена файлов или адреса из запроса.
    if content.startswith(b"\x1aE\xdf\xa3"):
        fmt = "webm"
    elif content[4:8] == b"ftyp":
        fmt = "mp4"
    elif content.startswith(b"OggS"):
        fmt = "ogg"
    elif content.startswith(b"RIFF") and content[8:12] == b"WAVE":
        fmt = "wav"
    else:
        raise ValueError("Неизвестный формат записи")

    with _lock:
        _check_models(
            "sherpa-onnx-whisper-tiny/tiny-encoder.int8.onnx",
            "sherpa-onnx-whisper-tiny/tiny-decoder.int8.onnx",
            "sherpa-onnx-zipformer-en-2023-06-26/encoder-epoch-99-avg-1.int8.onnx",
            "sherpa-onnx-zipformer-en-2023-06-26/decoder-epoch-99-avg-1.int8.onnx",
            "sherpa-onnx-zipformer-en-2023-06-26/joiner-epoch-99-avg-1.int8.onnx",
        )
        try:
            import av
            from Audio.script_stt import recognize
        except (ImportError, OSError) as exc:
            raise RuntimeError("Не удалось запустить распознавание") from exc

        try:
            # Даём небольшой запас на завершение записи по таймеру браузера.
            result = recognize(BytesIO(content), max_seconds=17, container_format=fmt)
        except av.error.FFmpegError as exc:
            raise ValueError("Повреждённая запись") from exc
    if result["verdict"] != "OK":
        raise ValueError("Не удалось распознать английскую речь")
    return result["text"]
