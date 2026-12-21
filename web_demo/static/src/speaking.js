const byId = id => document.getElementById(id);
const london = new URLSearchParams(location.search).get("mode") === "london";
const clips = [...document.querySelectorAll("[data-clip]")].filter(button =>
  london ? button.dataset.clip !== "question" : button.dataset.clip === "question");
const examSeconds = 40;
const record = byId("record");
const preview = byId("preview");
const variant = byId("variant");
const demo = byId("demo");
const player = new Audio();
const audio = new Map();
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
let catalog = [];
let task;
let index = 0;
let answers = [];
let current = null;
let loading;
let recorder = null;
let stoppedAt = null;
let pendingMic = null;
let timer;
let busy = false;
let leftPage = false;

function message(text, error = false) {
  byId("notice").textContent = text;
  byId("notice").classList.toggle("error", error);
}

function controls(locked = false) {
  busy = locked;
  const block = busy || !!recorder;
  record.disabled = !canRecord || busy;
  demo.disabled = block || !audio.has("example");
  for (const button of clips) button.disabled = block || !audio.has(button.dataset.clip);
  for (const button of byId("steps").children) button.disabled = block;
  for (const field of [variant, byId("next"), byId("summary")]) field.disabled = block;
  byId("shuffle").disabled = byId("another").disabled = block || catalog.length < 2;
}

function stopClip() {
  player.pause();
  if (current) {
    current.setAttribute("aria-pressed", "false");
    current.style.removeProperty("--played");
    current = null;
  }
  byId("play-label").textContent = "Слушать вопрос";
}

function playClip(button) {
  const repeat = current === button;
  stopClip();
  if (repeat) return;
  preview.pause();
  current = button;
  current.setAttribute("aria-pressed", "true");
  byId("play-label").textContent = "Остановить";
  player.src = audio.get(button.dataset.clip).url;
  player.playbackRate = byId("slow").checked ? 0.8 : 1;
  player.play().catch(() => {
    if (current !== button) return;
    stopClip();
    byId("sound").textContent = "Не удалось воспроизвести звук.";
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

function clearClips() {
  loading?.abort();
  stopClip();
  preview.pause();
  for (const clip of audio.values()) URL.revokeObjectURL(clip.url);
  audio.clear();
}

async function loadClips() {
  const request = new AbortController();
  loading = request;
  byId("sound").textContent = "Готовим озвучку…";
  controls();
  const results = await Promise.allSettled(clips.map(async button => {
    const id = button.dataset.clip;
    const url = london ? "/api/speaking/audio/" + id
      : "/api/speaking/interviews/" + task.id + "/audio/" + (index + 1);
    const response = await fetch(url, { signal: request.signal });
    if (!response.ok) throw new Error("Нет озвучки");
    const blob = await response.blob();
    if (request.signal.aborted) return;
    audio.set(id, { blob, url: URL.createObjectURL(blob) });
    controls(busy);
  }));
  if (request.signal.aborted) return;
  const failed = results.some(result => result.status === "rejected");
  byId("sound").textContent = failed ? "Озвучка недоступна. Можно читать текст." : "";
  if (failed && !london) showText(true);
}

function showText(visible) {
  byId("question").hidden = !visible;
  byId("listen-hint").hidden = visible;
  byId("show-text").textContent = visible ? "Скрыть текст" : "Показать текст";
  byId("show-text").setAttribute("aria-expanded", String(visible));
}
byId("show-text").onclick = () => showText(byId("question").hidden);

function duration(seconds) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function timingNote(seconds) {
  return seconds > examSeconds
    ? "Не уложился в " + examSeconds + " секунд (+" + duration(seconds - examSeconds) + ")"
    : "";
}

function updateClock(seconds) {
  byId("elapsed").textContent = duration(seconds);
  byId("fill").style.width = Math.min(100, seconds / examSeconds * 100) + "%";
  byId("clock").classList.toggle("overtime", seconds > examSeconds);
}

function renderAnswer() {
  const answer = answers[index];
  byId("record-label").textContent = answer ? "Записать ещё раз" : "Записать ответ";
  byId("result").hidden = !answer;
  byId("heard").textContent = answer?.text || "";
  byId("caption").textContent = answer?.example ? "Что услышал MultiLingo в примере"
    : answer?.error || answer?.request ? "Твоя запись" : "Что услышал MultiLingo";
  if (answer) {
    if (preview.src !== answer.url) preview.src = answer.url;
  } else {
    preview.removeAttribute("src");
    preview.load();
  }
  updateClock(answer?.seconds || 0);
  if (!london) {
    byId("timing").textContent = timingNote(answer?.seconds || 0);
    const last = index === task.questions.length - 1;
    byId("next-label").textContent = last ? "К итогам" : answer ? "Дальше" : "Пропустить";
    byId("summary").textContent = "Мои ответы · " + answers.filter(Boolean).length + " из " + task.questions.length;
    Array.from(byId("steps").children).forEach((button, i) => {
      button.classList.toggle("answered", !!answers[i]);
      button.setAttribute("aria-current", i === index ? "step" : "false");
      button.setAttribute("aria-label", "Вопрос " + (i + 1) + (answers[i] ? ", есть запись" : ""));
    });
  }
  if (answer?.request) message("Распознаём речь…");
  else if (answer?.error) message(answer.error, true);
  else if (answer?.example) message("Это пример. Микрофон не использовался.");
  else if (answer) message("Сравни текст с записью. Если нужно, запиши ещё раз.");
  else if (!canRecord) message(london ? "Микрофон недоступен. Попробуй пример." :
    "Микрофон недоступен. Можно слушать вопросы и отвечать вслух без записи.");
  else message(london ? "Говори по-английски. Закончи запись кнопкой «Остановить»." :
    "Таймер начнётся вместе с записью. Останови её, когда закончишь.");
}

function discard(answer) {
  if (!answer) return;
  answer.request?.abort();
  URL.revokeObjectURL(answer.url);
}

function summaryText(element, answer) {
  element.lang = answer.text ? "en" : "ru";
  element.textContent = answer.request ? "Распознаём речь…" : answer.text || "Без расшифровки";
}

async function transcribe(blob, seconds, example = false) {
  preview.pause();
  const number = index;
  discard(answers[number]);
  const request = new AbortController();
  const answer = { url: URL.createObjectURL(blob), seconds, example, request };
  answers[number] = answer;
  renderAnswer();
  controls();
  if (example) preview.play().catch(() => {});
  try {
    const response = await fetch("/api/speaking/transcribe", {
      method: "POST", body: blob, signal: request.signal,
    });
    const data = await response.json();
    if (response.ok) answer.text = data.text;
    else answer.error = data.detail || "Не удалось разобрать речь.";
  } catch {
    answer.error = "Нет ответа от сервера. Запись можно переслушать.";
  }
  // Пока сервер работал, ученик мог перейти дальше или перезаписать ответ.
  if (request.signal.aborted || answers[number] !== answer) return;
  answer.request = null;
  if (!byId("review").hidden) {
    summaryText(byId("answers").children[number].lastElementChild, answer);
  } else if (number === index && !recorder && !busy) {
    renderAnswer();
  }
}

demo.onclick = () => {
  stopClip();
  transcribe(audio.get("example").blob, 0, true);
};

function releaseMic(device) {
  clearInterval(timer);
  for (const track of device.stream.getTracks()) track.stop();
  recorder = null;
  record.classList.remove("recording");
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
      renderAnswer();
      message("Запись прервалась. Проверь микрофон.", true);
      controls();
    };
    device.onstop = () => {
      if (recorder !== device) return;
      releaseMic(device);
      if (!chunks.length) {
        renderAnswer();
        message("Запись пустая. Попробуй ещё раз.", true);
        controls();
        return;
      }
      const type = chunks[0].type || device.mimeType || "audio/webm";
      // Задержка выдачи файла после нажатия «Остановить» не входит во время ответа.
      const seconds = Math.ceil(((stoppedAt ?? performance.now()) - started) / 1000);
      transcribe(new Blob(chunks, { type }), seconds);
    };
    device.start();
    const started = performance.now();
    stoppedAt = null;
    recorder = device;
    byId("timing").textContent = "";
    byId("result").hidden = true;
    record.classList.add("recording");
    message("Говори по-английски. Когда закончишь, нажми «Остановить».");
    let overTime = false;
    function tick() {
      const seconds = Math.floor((performance.now() - started) / 1000);
      byId("record-label").textContent = london ? "Остановить · " + duration(seconds) : "Остановить";
      updateClock(seconds);
      if (!london && seconds >= examSeconds && !overTime) {
        overTime = true;
        message(examSeconds + " секунд прошли. Запись продолжается.");
      }
    }
    tick();
    timer = setInterval(tick, 200);
  } catch {
    stream?.getTracks().forEach(track => track.stop());
    if (pendingMic !== request) return;
    renderAnswer();
    message("Микрофон недоступен. Разреши доступ и попробуй ещё раз.", true);
  }
  pendingMic = null;
  controls();
}

record.onclick = () => {
  if (!recorder) return startRecording();
  if (recorder.state !== "recording") return;
  stoppedAt = performance.now();
  clearInterval(timer);
  controls(true);
  recorder.stop();
};

function showQuestion(number, focus = true) {
  clearClips();
  index = number;
  byId("review").hidden = true;
  byId("exercise").hidden = false;
  byId("step").textContent = "Вопрос " + (index + 1) + " из " + task.questions.length;
  byId("question").textContent = task.questions[index];
  renderAnswer();
  loadClips();
  if (focus) byId("step").focus();
}

function review() {
  clearClips();
  byId("exercise").hidden = true;
  byId("review").hidden = false;
  byId("total").textContent = "Записано ответов · " + answers.filter(Boolean).length + " из " + task.questions.length;
  const list = byId("answers");
  list.replaceChildren();
  task.questions.forEach((question, i) => {
    const answer = answers[i];
    const button = document.createElement("button");
    const label = document.createElement("small");
    const details = answer
      ? [duration(answer.seconds), timingNote(answer.seconds), "Открыть запись"].filter(Boolean)
      : ["Ответить"];
    label.textContent = ["Вопрос " + (i + 1), ...details].join(" · ");
    const prompt = document.createElement("strong");
    prompt.lang = "en";
    prompt.textContent = question;
    button.append(label, prompt);
    if (answer) {
      const text = document.createElement("span");
      summaryText(text, answer);
      button.append(text);
    }
    button.onclick = () => showQuestion(i);
    list.append(button);
  });
  byId("total").focus();
}

function clearAnswers() {
  answers.forEach(discard);
  byId("answers").replaceChildren();
  answers = [];
}

function choose(item) {
  if (answers.some(Boolean) && !window.confirm("При смене темы записи этого интервью удалятся. Сменить тему?")) {
    variant.value = task.id;
    return;
  }
  clearAnswers();
  task = item;
  variant.value = item.id;
  byId("steps").replaceChildren();
  task.questions.forEach((_, i) => {
    const button = document.createElement("button");
    button.textContent = i + 1;
    button.onclick = () => showQuestion(i);
    byId("steps").append(button);
  });
  showQuestion(0, false);
}

variant.onchange = () => choose(catalog[variant.selectedIndex]);
byId("shuffle").onclick = byId("another").onclick = () => {
  const other = catalog.filter(item => item.title !== task.title);
  const options = other.length ? other : catalog.filter(item => item !== task);
  choose(options[Math.floor(Math.random() * options.length)]);
};
byId("summary").onclick = review;
byId("next").onclick = () => index + 1 < task.questions.length ? showQuestion(index + 1) : review();

window.addEventListener("pagehide", () => {
  leftPage = true;
  pendingMic = null;
  if (recorder) releaseMic(recorder);
  clearClips();
  clearAnswers();
});
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

async function loadSpeaking() {
  byId(london ? "london-link" : "interview-link").setAttribute("aria-current", "page");
  try {
    if (london) {
      task = await api("/api/speaking");
      if (leftPage) return;
      for (const key of ["situation", "instruction", "line", "example"]) byId(key).textContent = task[key];
      byId("speaking").classList.add("narrow");
      byId("london").hidden = byId("london-header").hidden = demo.hidden = false;
      document.querySelector('[data-clip="station"]').hidden = false;
      renderAnswer();
      loadClips();
    } else {
      catalog = await api("/api/speaking/interviews");
      if (leftPage) return;
      if (!catalog.length) throw new Error("Нет вариантов");
      for (const item of catalog) variant.add(new Option(item.title + " · № " + item.id, item.id));
      for (const id of ["interview", "topics", "advance", "clock"]) byId(id).hidden = false;
      choose(catalog[0]);
    }
    byId("status").hidden = true;
    byId("speaking").hidden = false;
  } catch {
    byId("status").setAttribute("role", "alert");
    byId("status").textContent = london ? "Не удалось загрузить диалог. Обнови страницу."
      : "Интервью недоступны. Проверь папку Audio/Speaking/task_41 или открой диалог в Лондоне.";
  }
}
loadSpeaking();
