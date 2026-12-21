"""Связь учебного сайта с локальными моделями из соседней папки Audio."""
from functools import lru_cache
from itertools import chain
from pathlib import Path
from shutil import copyfileobj
import sys
from tempfile import NamedTemporaryFile, SpooledTemporaryFile, TemporaryDirectory
from threading import Lock
from typing import BinaryIO
import wave

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "Audio"
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))
# В stt_by_path.py соседний модуль импортируется как script_zipgs.
if str(AUDIO) not in sys.path:
    sys.path.append(str(AUDIO))

# Модели создаются при первом обращении. Остальные страницы работают и без них.
_lock = Lock()
# В локальном демо ограничений нет. Сервер может задать предел до первого запроса.
MAX_SECONDS: int | None = None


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


def _check_speech_files():
    model = "sherpa-onnx-zipformer-gigaspeech-2023-12-12"
    _check_models(
        f"{model}/tokens.txt",
        *(f"{model}/{part}-epoch-30-avg-1.int8.onnx" for part in ("encoder", "decoder", "joiner")),
    )


def _write_wav(recording: BinaryIO, fmt: str, output: BinaryIO):
    """Проверяем формат и длительность до передачи локального WAV модели."""
    import av

    rate = 16000
    resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
    try:
        with av.open(recording, format=fmt) as source, wave.open(output, "wb") as target:
            target.setparams((1, 2, rate, 0, "NONE", "NONE"))
            if not source.streams.audio:
                raise ValueError("Нет звуковой дорожки")
            samples = 0
            # Последний вызов с None забирает остаток после смены частоты.
            for frame in chain(source.decode(audio=0), [None]):
                for pcm in resampler.resample(frame):
                    samples += pcm.samples
                    if MAX_SECONDS is not None and samples > rate * MAX_SECONDS:
                        raise ValueError("Слишком длинная запись")
                    data = memoryview(pcm.planes[0])[:pcm.samples * 2]
                    target.writeframesraw(data)
            if not target.tell():
                raise ValueError("Нет звука")
    except av.error.FFmpegError as exc:
        raise ValueError("Повреждённая запись") from exc


def transcribe(recording: BinaryIO) -> str:
    # Не передаём декодеру имена файлов или адреса из запроса.
    content = recording.read(12)
    recording.seek(0)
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
        try:
            from Audio.stt_by_path import stt_by_path

            _check_speech_files()
            # Готовим WAV целиком до передачи, чтобы отклонённые запросы
            # не оставляли файлов. Модуль Audio получает закрытый файл по пути.
            with SpooledTemporaryFile(max_size=1024 * 1024) as wav:
                _write_wav(recording, fmt, wav)
                wav.seek(0)
                with NamedTemporaryFile(suffix=".wav", delete=False) as answer:
                    copyfileobj(wav, answer)
            result = stt_by_path(answer.name)
        except (ImportError, OSError) as exc:
            raise RuntimeError("Не удалось запустить распознавание") from exc

    text = result["text"].strip()
    if not text or not result["is_english_only"]:
        raise ValueError("Не удалось распознать английскую речь")
    return text.capitalize() if text.isupper() else text
