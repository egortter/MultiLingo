const byId = id => document.getElementById(id);
const clips = [...document.querySelectorAll("[data-clip]")];
const record = byId("record");
const demo = byId("demo");
const preview = byId("preview");
const notice = byId("notice");
const player = new Audio();
const audio = new Map();
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
const hint = "Запись идёт до нажатия «Остановить». Речь распознаётся на этом компьютере.";
let current = null;
let recorder = null;
let pendingMic = null;
let timer;
let busy = false;

function message(text, error = false) {
  notice.textContent = text;
  notice.classList.toggle("error", error);
}

function controls(locked = false) {
  busy = locked;
  record.disabled = !canRecord || busy;
  demo.disabled = busy || !!recorder || !audio.has("example");
  for (const button of clips) {
    button.disabled = busy || !!recorder || !audio.has(button.dataset.clip);
  }
}

function stopClip() {
  player.pause();
  if (current) {
    current.setAttribute("aria-pressed", "false");
    current.style.removeProperty("--played");
    current = null;
  }
}

function playClip(button) {
  const repeat = current === button;
  stopClip();
  if (repeat) return;
  preview.pause();
  current = button;
  current.setAttribute("aria-pressed", "true");
  player.src = audio.get(button.dataset.clip).url;
  player.playbackRate = byId("slow").checked ? 0.8 : 1;
  player.play().catch(() => {
    if (current !== button) return;
    stopClip();
    message("Не удалось воспроизвести звук. Попробуй ещё раз.", true);
  });
}

player.addEventListener("ended", stopClip);
player.addEventListener("timeupdate", () => {
  if (current && player.duration) {
    current.style.setProperty("--played", (100 * player.currentTime / player.duration) + "%");
  }
});
preview.addEventListener("play", stopClip);
byId("slow").onchange = () => { player.playbackRate = byId("slow").checked ? 0.8 : 1; };
for (const button of clips) button.onclick = () => playClip(button);

function clearResult() {
  preview.pause();
  if (preview.hasAttribute("src")) {
    URL.revokeObjectURL(preview.src);
    preview.removeAttribute("src");
    preview.load();
  }
  byId("result").hidden = true;
  byId("heard").textContent = "";
}

async function transcribe(blob, example = false) {
  controls(true);
  message("Распознаём речь…");
  byId("caption").textContent = example ? "Что услышал MultiLingo в примере" : "Что услышал MultiLingo";
  byId("result").hidden = false;
  preview.src = URL.createObjectURL(blob);
  if (example) preview.play().catch(() => {}); // Встроенные кнопки доступны и без автозапуска.
  try {
    const response = await fetch("/api/speaking/transcribe", { method: "POST", body: blob });
    const data = await response.json();
    if (!response.ok) {
      message(data.detail || "Попробуй ещё раз.", true);
      return;
    }
    byId("heard").textContent = data.text;
    message(example ? "Это пример. Микрофон не использовался." : "Сравни текст с записью. Можно записать ещё раз.");
  } catch {
    message("Нет ответа от сервера. Проверь подключение и повтори запись.", true);
  } finally {
    controls();
  }
}

demo.onclick = () => {
  stopClip();
  clearResult();
  transcribe(audio.get("example").blob, true);
};

function releaseMic(device) {
  clearInterval(timer);
  for (const track of device.stream.getTracks()) track.stop();
  recorder = null;
  record.classList.remove("recording");
  record.querySelector("span").textContent = "Записать ещё раз";
}

async function startRecording() {
  stopClip();
  preview.pause();
  controls(true);
  message("Разреши доступ к микрофону для этого ответа.");
  const request = {};
  pendingMic = request;
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    // Ученик мог уйти со страницы, пока браузер ждал разрешения.
    if (pendingMic !== request) {
      for (const track of stream.getTracks()) track.stop();
      return;
    }
    const device = new MediaRecorder(stream);
    const chunks = [];
    device.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
    device.onerror = () => {
      if (recorder !== device) return;
      releaseMic(device);
      message("Запись прервалась. Проверь микрофон.", true);
      controls();
    };
    device.onstop = () => {
      if (recorder !== device) return;
      releaseMic(device);
      if (!chunks.length) {
        message("Запись пустая. Попробуй ещё раз.", true);
        controls();
        return;
      }
      const type = chunks[0].type || device.mimeType || "audio/webm";
      transcribe(new Blob(chunks, { type }));
    };
    device.start();
    recorder = device;
    clearResult();
    record.classList.add("recording");
    message("Говори по-английски. Когда закончишь, нажми «Остановить».");
    const started = performance.now();
    function tick() {
      const elapsed = Math.floor((performance.now() - started) / 1000);
      const minutes = Math.floor(elapsed / 60);
      const seconds = String(elapsed % 60).padStart(2, "0");
      record.querySelector("span").textContent = `Остановить · ${minutes}:${seconds}`;
    }
    tick();
    timer = setInterval(tick, 200);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    if (pendingMic !== request) return;
    message("Микрофон недоступен. Разреши доступ или попробуй пример без микрофона.", true);
  }
  pendingMic = null;
  controls();
}

function stopRecording() {
  if (recorder?.state !== "recording") return;
  clearInterval(timer);
  controls(true);
  recorder.stop();
}

record.onclick = () => recorder ? stopRecording() : startRecording();
window.addEventListener("pagehide", () => {
  stopClip();
  clearResult();
  if (recorder || pendingMic) {
    pendingMic = null;
    if (recorder) releaseMic(recorder);
    controls();
    message(hint);
  }
});

async function loadSpeaking() {
  const status = byId("status");
  try {
    const task = await api("/api/speaking");
    for (const key of ["situation", "instruction", "line", "example"]) {
      byId(key).textContent = task[key];
    }
    status.hidden = true;
    byId("speaking").hidden = false;
  } catch {
    status.setAttribute("role", "alert");
    status.textContent = "Не удалось загрузить задание. Обнови страницу.";
    return;
  }
  if (!canRecord) {
    byId("support").hidden = false;
    byId("support").textContent = "Микрофон недоступен. Попробуй пример без микрофона.";
  }
  controls();
  const results = await Promise.allSettled(clips.map(async button => {
    const id = button.dataset.clip;
    const response = await fetch("/api/speaking/audio/" + id);
    if (!response.ok) throw new Error("Нет озвучки");
    const blob = await response.blob();
    audio.set(id, { blob, url: URL.createObjectURL(blob) });
    controls(busy);
  }));
  if (!busy && !recorder && byId("result").hidden) {
    const failed = results.some(result => result.status === "rejected");
    message(failed ? "Не все реплики загрузились. Проверь установку аудиомоделей." : hint, failed);
  }
}

loadSpeaking();
