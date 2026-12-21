const byId = id => document.getElementById(id);
const listen = byId("listen");
const examSeconds = 40;
const record = byId("record");
const preview = byId("preview");
const variant = byId("variant");
const player = new Audio();
let clipUrl;
const canRecord = Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
let catalog = [];
let task;
let index = 0;
let answers = [];
let playing = false;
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
  listen.disabled = block || !clipUrl;
  for (const button of byId("steps").children) button.disabled = block;
  for (const field of [variant, byId("next"), byId("summary")]) field.disabled = block;
  byId("shuffle").disabled = byId("another").disabled = block || catalog.length < 2;
}

function stopClip() {
  playing = false;
  player.pause();
  listen.setAttribute("aria-pressed", "false");
  listen.style.removeProperty("--played");
  byId("play-label").textContent = "Слушать вопрос";
}

listen.onclick = () => {
  if (playing) return stopClip();
  preview.pause();
  playing = true;
  listen.setAttribute("aria-pressed", "true");
  byId("play-label").textContent = "Остановить";
  const url = clipUrl;
  player.src = url;
  player.playbackRate = byId("slow").checked ? 0.8 : 1;
  player.play().catch(error => {
    if (!playing || url !== clipUrl || error.name === "AbortError") return;
    stopClip();
    byId("sound").textContent = "Не удалось воспроизвести звук.";
  });
};

player.addEventListener("ended", stopClip);
player.addEventListener("timeupdate", () => {
  if (playing && player.duration) {
    listen.style.setProperty("--played", (100 * player.currentTime / player.duration) + "%");
  }
});
preview.addEventListener("play", stopClip);
byId("slow").onchange = () => { player.playbackRate = byId("slow").checked ? 0.8 : 1; };

function clearClip() {
  loading?.abort();
  stopClip();
  preview.pause();
  if (clipUrl) URL.revokeObjectURL(clipUrl);
  clipUrl = null;
}

async function loadClip() {
  const request = new AbortController();
  loading = request;
  byId("sound").textContent = "Готовим озвучку…";
  controls();
  try {
    const url = "/api/speaking/interviews/" + task.id + "/audio/" + (index + 1);
    const response = await fetch(url, { signal: request.signal });
    if (!response.ok) throw new Error("Нет озвучки");
    const blob = await response.blob();
    if (request.signal.aborted) return;
    clipUrl = URL.createObjectURL(blob);
    byId("sound").textContent = "";
    controls(busy);
  } catch {
    if (request.signal.aborted) return;
    byId("sound").textContent = "Озвучка недоступна. Можно читать текст.";
    showText(true);
  }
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
  byId("caption").textContent = answer?.error || answer?.request ? "Твоя запись" : "Что услышал MultiLingo";
  if (answer) {
    if (preview.src !== answer.url) preview.src = answer.url;
  } else {
    preview.removeAttribute("src");
    preview.load();
  }
  updateClock(answer?.seconds || 0);
  byId("timing").textContent = timingNote(answer?.seconds || 0);
  const last = index === task.questions.length - 1;
  byId("next-label").textContent = last ? "К итогам" : answer ? "Дальше" : "Пропустить";
  byId("summary").textContent = "Мои ответы · " + answers.filter(Boolean).length + " из " + task.questions.length;
  Array.from(byId("steps").children).forEach((button, i) => {
    button.classList.toggle("answered", !!answers[i]);
    button.setAttribute("aria-current", i === index ? "step" : "false");
    button.setAttribute("aria-label", "Вопрос " + (i + 1) + (answers[i] ? ", есть запись" : ""));
  });
  if (answer?.request) message("Распознаём речь…");
  else if (answer?.error) message(answer.error, true);
  else if (answer) message("Сравни текст с записью. Если нужно, запиши ещё раз.");
  else if (!canRecord) message("Микрофон недоступен. Можно слушать вопросы и отвечать вслух без записи.");
  else message("Таймер начнётся вместе с записью. Останови её, когда закончишь.");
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

async function transcribe(blob, seconds) {
  preview.pause();
  const number = index;
  discard(answers[number]);
  const request = new AbortController();
  const answer = { url: URL.createObjectURL(blob), seconds, request };
  answers[number] = answer;
  renderAnswer();
  controls();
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
    byId("record-label").textContent = "Остановить";
    let overTime = false;
    function tick() {
      const seconds = Math.floor((performance.now() - started) / 1000);
      updateClock(seconds);
      if (seconds >= examSeconds && !overTime) {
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
  clearClip();
  index = number;
  byId("review").hidden = true;
  byId("exercise").hidden = false;
  byId("step").textContent = "Вопрос " + (index + 1) + " из " + task.questions.length;
  byId("question").textContent = task.questions[index];
  renderAnswer();
  loadClip();
  if (focus) byId("step").focus();
}

function review() {
  clearClip();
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
  clearClip();
  clearAnswers();
});
window.addEventListener("pageshow", event => { if (event.persisted) location.reload(); });

async function loadSpeaking() {
  try {
    catalog = await api("/api/speaking/interviews");
    if (leftPage) return;
    if (!catalog.length) throw new Error("Нет вариантов");
    for (const item of catalog) variant.add(new Option(item.title + " · № " + item.id, item.id));
    choose(catalog[0]);
    byId("status").hidden = true;
    byId("speaking").hidden = false;
  } catch {
    byId("status").setAttribute("role", "alert");
    byId("status").textContent = "Не удалось загрузить интервью. Обнови страницу или попробуй позже.";
  }
}
loadSpeaking();
