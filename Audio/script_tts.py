import os
import re
import struct
import wave
import sherpa_onnx

base_dir = os.path.dirname(os.path.abspath(__file__))
model_dir = os.path.join(base_dir, "vits-ljs")
audio_dir = os.path.join(base_dir, "audio")
os.makedirs(audio_dir, exist_ok=True)

_tts_config = sherpa_onnx.OfflineTtsConfig(
    model=sherpa_onnx.OfflineTtsModelConfig(
        vits=sherpa_onnx.OfflineTtsVitsModelConfig(
            model=os.path.join(model_dir, "vits-ljs.onnx"),
            lexicon=os.path.join(model_dir, "lexicon.txt"),
            tokens=os.path.join(model_dir, "tokens.txt"),
        ),
        provider="cpu",
        num_threads=4,
    )
)
_tts = sherpa_onnx.OfflineTts(_tts_config)

def text_to_speech(text: str, output_filename: str | None = None, speed: float = 1.0) -> str:
    """
    Принимает текст, сохраняет WAV-файл в папку audio/ и возвращает путь к нему.
    Если output_filename не задан, имя файла формируется из самого текста.
    """
    audio = _tts.generate(text, sid=0, speed=speed)

    if not output_filename:
        # Оставляем только буквы, цифры и пробелы, обрезаем до 30 символов
        clean_name = re.sub(r"[^a-zA-Z0-9\s]", "", text).strip().lower()
        clean_name = re.sub(r"\s+", "_", clean_name)[:30]
        output_filename = f"{clean_name or 'output'}.wav"

    # Добавляем расширение .wav, если забыли указать
    if not output_filename.endswith(".wav"):
        output_filename += ".wav"

    output_path = os.path.join(audio_dir, output_filename)
    samples_int16 = [max(-32768, min(32767, int(s * 32767))) for s in audio.samples]

    with wave.open(output_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(_tts.sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples_int16)}h", *samples_int16))

    return output_path


if __name__ == "__main__":
    print(text_to_speech(input()))
