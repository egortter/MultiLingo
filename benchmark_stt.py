import os, re, struct, time
import av, jiwer, sherpa_onnx
from spellchecker import SpellChecker

base_dir = os.path.dirname(os.path.abspath(__file__))
test_dir = os.path.join(base_dir, "benchmark_test")
report_path = os.path.join(base_dir, "benchmark_report.txt")

_spell = SpellChecker(language="en")
AUDIO_EXTS = {".wav", ".mp3", ".ogg", ".opus", ".m4a", ".flac"}
SAMPLE_RATE = 16000

def get_dir_size_mb(path: str) -> float:
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(path) for f in fs) / (1024 * 1024)

def load_audio_16k(path: str) -> list[float]:
    samples = []
    resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
    with av.open(path) as container:
        for frame in container.decode(audio=0):
            for rf in resampler.resample(frame):
                raw = bytes(rf.planes[0])
                samples.extend(struct.unpack(f"<{len(raw)//4}f", raw))
    return samples

def split_smart_silence(samples: list[float], min_sec: float = 14.0, max_sec: float = 24.0) -> list[list[float]]:
    pad = [0.0] * int(0.5 * SAMPLE_RATE)
    audio = pad + samples
    total = len(audio)
    if total <= int(max_sec * SAMPLE_RATE):
        return [audio]

    chunks, start = [], 0
    win_size = int(0.15 * SAMPLE_RATE)
    step = int(0.05 * SAMPLE_RATE)

    while start < total:
        min_end = min(start + int(min_sec * SAMPLE_RATE), total)
        max_end = min(start + int(max_sec * SAMPLE_RATE), total)
        if max_end >= total:
            chunks.append(audio[start:total])
            break

        best_pos, min_energy = max_end, float("inf")
        for pos in range(min_end, max_end - win_size, step):
            w = audio[pos : pos + win_size]
            energy = sum(x * x for x in w) / len(w)
            if energy < min_energy:
                min_energy = energy
                best_pos = pos + win_size // 2

        chunks.append(audio[start:best_pos])
        start = best_pos
    return chunks

def clean_text(text: str) -> str:
    text = re.sub(r"\b(\w+)(?:-\1){2,}\b", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"\b((?:\w+\s+){0,6}\w+)(?:\s+\1){1,}\b", r"\1", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()

def check_english_dict(text: str) -> bool:
    if re.search(r"[а-яА-ЯёЁ]", text): return False
    words = re.findall(r"[a-zA-Z]+", text.lower())
    if not words: return False
    return ((len(words) - len(_spell.unknown(words))) / len(words)) >= 0.75

# Инициализация моделей
w_dir = os.path.join(base_dir, "sherpa-onnx-whisper-tiny")
t0 = time.perf_counter()
rec_whisper = sherpa_onnx.OfflineRecognizer.from_whisper(
    encoder=os.path.join(w_dir, "tiny-encoder.int8.onnx"),
    decoder=os.path.join(w_dir, "tiny-decoder.int8.onnx"),
    tokens=os.path.join(w_dir, "tiny-tokens.txt"),
    language="", num_threads=4,
)
load_w, size_w = time.perf_counter() - t0, get_dir_size_mb(w_dir)

m_dir = os.path.join(base_dir, "sherpa-onnx-moonshine-tiny-en-int8")
t0 = time.perf_counter()
if os.path.exists(os.path.join(m_dir, "encoder_model.int8.onnx")):
    rec_moonshine = sherpa_onnx.OfflineRecognizer.from_moonshine(
        encoder=os.path.join(m_dir, "encoder_model.int8.onnx"),
        merged_decoder=os.path.join(m_dir, "decoder_model_merged.int8.onnx"),
        tokens=os.path.join(m_dir, "tokens.txt"), num_threads=4,
    )
else:
    p = "tiny-" if os.path.exists(os.path.join(m_dir, "tiny-preprocess.onnx")) else ""
    rec_moonshine = sherpa_onnx.OfflineRecognizer.from_moonshine(
        preprocessor=os.path.join(m_dir, f"{p}preprocess.onnx"),
        encoder=os.path.join(m_dir, f"{p}encode.int8.onnx"),
        uncached_decoder=os.path.join(m_dir, f"{p}uncached_decode.int8.onnx"),
        cached_decoder=os.path.join(m_dir, f"{p}cached_decode.int8.onnx"),
        tokens=os.path.join(m_dir, "tokens.txt"), num_threads=4,
    )
load_m, size_m = time.perf_counter() - t0, get_dir_size_mb(m_dir)

z_dir = os.path.join(base_dir, "sherpa-onnx-zipformer-en-2023-06-26")
t0 = time.perf_counter()
rec_zipformer = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=os.path.join(z_dir, "encoder-epoch-99-avg-1.int8.onnx"),
    decoder=os.path.join(z_dir, "decoder-epoch-99-avg-1.int8.onnx"),
    joiner=os.path.join(z_dir, "joiner-epoch-99-avg-1.int8.onnx"),
    tokens=os.path.join(z_dir, "tokens.txt"), num_threads=4,
)
load_z, size_z = time.perf_counter() - t0, get_dir_size_mb(z_dir)

def run_chunked(rec, chunks, check_lang=False):
    parts, all_en = [], True
    for c in chunks:
        if len(c) < int(SAMPLE_RATE * 0.3): continue
        s = rec.create_stream()
        s.accept_waveform(SAMPLE_RATE, c)
        rec.decode_stream(s)
        txt = clean_text(s.result.text)
        if txt:
            parts.append(txt)
            if check_lang and s.result.lang.strip().lower() != "en":
                all_en = False
    full = clean_text(" ".join(parts))
    return full, (bool(full) and all_en and check_english_dict(full))

def run_all_benchmarks():
    if not os.path.exists(test_dir):
        os.makedirs(test_dir)
        print(f"Создана папка {test_dir}. Добавьте пары аудио + .txt.")
        return

    pairs = []
    for f in sorted(os.listdir(test_dir)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in AUDIO_EXTS and os.path.exists(os.path.join(test_dir, f"{stem}.txt")):
            with open(os.path.join(test_dir, f"{stem}.txt"), "r", encoding="utf-8") as tf:
                pairs.append((f, os.path.join(test_dir, f), tf.read().strip()))

    if not pairs:
        print("В benchmark_test не найдено пар (аудио + .txt).")
        return

    lines = []
    def log(msg=""):
        print(msg)
        lines.append(msg)

    log("=" * 70 + "\nОТЧЁТ ПО СРАВНЕНИЮ SPEECH-TO-TEXT МОДЕЛЕЙ (ДО 100 МБ)\n" + "=" * 70)
    log(f"1. Whisper Tiny (INT8)   | Вес: {size_w:.1f} МБ | Загрузка: {load_w:.2f} с")
    log(f"2. Moonshine Tiny (INT8) | Вес: {size_m:.1f} МБ | Загрузка: {load_m:.2f} с")
    log(f"3. Zipformer EN (INT8)   | Вес: {size_z:.1f} МБ | Загрузка: {load_z:.2f} с")
    log(f"Всего тестов: {len(pairs)}\n" + "=" * 70 + "\n")

    stats = {k: {"times": [], "rtfs": [], "wers": [], "cers": [], "ok": 0, "tot": 0}
             for k in ("Whisper Tiny", "Moonshine Tiny", "Zipformer EN")}

    for idx, (fname, apath, ref) in enumerate(pairs, 1):
        samples = load_audio_16k(apath)
        dur = len(samples) / float(SAMPLE_RATE)
        exp_en = bool(ref) and (ref.upper() != "NOT_ENGLISH")
        chunks = split_smart_silence(samples)

        log(f"[{idx}/{len(pairs)}] {fname} ({dur:.2f} с | блоков: {len(chunks)})")
        log(f"   Эталон: {ref if exp_en else '[НЕ АНГЛИЙСКИЙ / СМЕШАННЫЙ]'}")

        outs = []
        t0 = time.perf_counter()
        txt, is_en = run_chunked(rec_whisper, chunks, check_lang=True)
        outs.append(("Whisper Tiny", time.perf_counter() - t0, is_en, txt))

        t0 = time.perf_counter()
        txt, is_en = run_chunked(rec_moonshine, chunks, check_lang=False)
        outs.append(("Moonshine Tiny", time.perf_counter() - t0, is_en, txt))

        t0 = time.perf_counter()
        s = rec_zipformer.create_stream()
        s.accept_waveform(SAMPLE_RATE, samples)
        rec_zipformer.decode_stream(s)
        txt = s.result.text.strip()
        outs.append(("Zipformer EN", time.perf_counter() - t0, check_english_dict(txt), txt))

        for m, dt, is_en, txt in outs:
            rtf = dt / dur
            ok = (is_en == exp_en)
            stats[m]["times"].append(dt)
            stats[m]["rtfs"].append(rtf)
            stats[m]["tot"] += 1
            if ok: stats[m]["ok"] += 1

            w_str = ""
            if exp_en:
                rc = re.sub(r"[^\w\s]", "", ref.lower()).strip()
                hc = re.sub(r"[^\w\s]", "", txt.lower()).strip()
                wer = jiwer.wer(rc, hc) * 100 if hc else 100.0
                cer = jiwer.cer(rc, hc) * 100 if hc else 100.0
                stats[m]["wers"].append(wer)
                stats[m]["cers"].append(cer)
                w_str = f" | WER: {wer:5.1f}% | CER: {cer:5.1f}%"

            log(f"   • {m:<15} | {dt:.3f}с | RTF:{rtf:.3f} | {'ENGLISH' if is_en else 'NOT_EN':<7} ({'OK' if ok else 'ERR'}){w_str}")
            log(f"     Текст: {txt}")
        log("-" * 70)

    log("\n" + "=" * 70 + "\nИТОГОВАЯ СВОДНАЯ СТАТИСТИКА\n" + "=" * 70)
    hdr = f"{'Модель':<16} | {'Вес(МБ)':<7} | {'Ср.Время':<8} | {'Ср.RTF':<6} | {'Ср.WER':<7} | {'Ср.CER':<7} | {'Точн.Языка'}"
    log(hdr + "\n" + "-" * len(hdr))
    sizes = {"Whisper Tiny": size_w, "Moonshine Tiny": size_m, "Zipformer EN": size_z}

    for m, st in stats.items():
        at = sum(st["times"]) / len(st["times"])
        artf = sum(st["rtfs"]) / len(st["rtfs"])
        awer = f"{sum(st['wers'])/len(st['wers']):.1f}%" if st["wers"] else "N/A"
        acer = f"{sum(st['cers'])/len(st['cers']):.1f}%" if st["cers"] else "N/A"
        acc = (st["ok"] / st["tot"]) * 100
        log(f"{m:<16} | {sizes[m]:<7.1f} | {at:<7.3f}с | {artf:<6.3f} | {awer:<7} | {acer:<7} | {acc:.1f}% ({st['ok']}/{st['tot']})")
    log("=" * 70)

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\nОтчёт сохранён в: {report_path}")

if __name__ == "__main__":
    run_all_benchmarks()
